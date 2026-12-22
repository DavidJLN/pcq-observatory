"""L'export de l'entrepôt vers le tableau de bord (phase 4).

Le tableau de bord public est un site statique : il ne lit pas la base DuckDB, seulement des
fichiers JSON produits par des requêtes SQL versionnées (`dashboard_queries/`). Ces fichiers
sont commités : la CI, où `data/` est vide, construit le site avec eux, et chaque mise à jour
des chiffres publiés se lit comme un diff.
"""

import json
from pathlib import Path

import duckdb
import pytest

from pqcobs_pipeline.dashboard_export import (
    COPIES,
    CORPUS_RESULTS,
    DEFAULT_OUT_DIR,
    DEFAULT_WAREHOUSE,
    export,
    main,
)


def read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


# --- Le mécanisme : une requête, un fichier --------------------------------------------------


@pytest.fixture
def empty_warehouse(tmp_path: Path) -> Path:
    path = tmp_path / "warehouse.duckdb"
    duckdb.connect(str(path)).close()
    return path


def write_query(queries: Path, name: str, sql: str) -> None:
    queries.mkdir(exist_ok=True)
    (queries / f"{name}.sql").write_text(sql, encoding="utf-8")


def test_each_query_becomes_a_json_array_of_records(empty_warehouse: Path, tmp_path: Path) -> None:
    # Un tableau d'objets : la forme qu'Observable Plot attend pour ses données.
    queries = tmp_path / "queries"
    write_query(
        queries, "levels", "select * from (values (2, 'N2'), (1, 'N1')) t(n, level) order by n"
    )

    written = export(empty_warehouse, tmp_path / "out", queries=queries, copies={})

    assert written == [tmp_path / "out" / "levels.json"]
    assert read(written[0]) == [{"n": 1, "level": "N1"}, {"n": 2, "level": "N2"}]


def test_dates_are_written_as_iso_strings(empty_warehouse: Path, tmp_path: Path) -> None:
    # JSON n'a pas de type date : la forme ISO 8601 (AAAA-MM-JJ) se trie comme du texte et se
    # relit sans ambiguïté côté navigateur.
    queries = tmp_path / "queries"
    write_query(queries, "dumps", "select date '2026-12-11' as dump_date")

    [path] = export(empty_warehouse, tmp_path / "out", queries=queries, copies={})

    assert read(path) == [{"dump_date": "2026-12-11"}]


def test_the_files_are_readable_diffs(empty_warehouse: Path, tmp_path: Path) -> None:
    # Commités, les fichiers doivent donner des diffs lisibles : une valeur par ligne,
    # accents tels quels (pas de é), fin de ligne finale.
    queries = tmp_path / "queries"
    write_query(queries, "labels", "select 'Aucune cryptographie détectée' as label")

    [path] = export(empty_warehouse, tmp_path / "out", queries=queries, copies={})

    text = path.read_text(encoding="utf-8")
    assert "détectée" in text
    assert text.endswith("]\n")
    assert len(text.splitlines()) > 1


def test_an_export_left_by_a_removed_query_is_deleted(
    empty_warehouse: Path, tmp_path: Path
) -> None:
    # Le dossier de sortie appartient à l'export : un fichier dont la requête a disparu
    # serait sinon publié indéfiniment, figé à sa dernière valeur.
    queries = tmp_path / "queries"
    write_query(queries, "kept", "select 1 as n")
    out = tmp_path / "out"
    out.mkdir()
    (out / "removed.json").write_text("[]\n", encoding="utf-8")

    export(empty_warehouse, out, queries=queries, copies={})

    assert sorted(p.name for p in out.iterdir()) == ["kept.json"]


# --- Les fichiers recopiés tels quels ----------------------------------------------------------
# Certains chiffres ne sont pas dans l'entrepôt : la précision et le rappel mesurés sur le
# corpus étiqueté (detector/tests/corpus/RESULTS.json). L'export les recopie à côté des
# requêtes, pour que le tableau de bord n'ait qu'un dossier de données.


def test_a_copied_file_is_published_and_kept(empty_warehouse: Path, tmp_path: Path) -> None:
    source = tmp_path / "RESULTS.json"
    source.write_text('{"first_contact": []}\n', encoding="utf-8")
    queries = tmp_path / "queries"
    write_query(queries, "kept", "select 1 as n")

    written = export(
        empty_warehouse,
        tmp_path / "out",
        queries=queries,
        copies={"corpus_measures.json": source},
    )

    copied = tmp_path / "out" / "corpus_measures.json"
    assert written == [tmp_path / "out" / "kept.json", copied]
    # Recopié octet pour octet : les chiffres publiés sont ceux de la mesure.
    assert copied.read_bytes() == source.read_bytes()


def test_a_missing_copied_file_fails_the_export(empty_warehouse: Path, tmp_path: Path) -> None:
    # Un tableau de bord sans précision ne doit pas être publié en silence.
    with pytest.raises(FileNotFoundError):
        export(
            empty_warehouse,
            tmp_path / "out",
            queries=tmp_path,
            copies={"corpus_measures.json": tmp_path / "absent.json"},
        )


def test_the_corpus_measures_are_published_by_default() -> None:
    assert COPIES == {"corpus_measures.json": CORPUS_RESULTS}
    assert CORPUS_RESULTS.name == "RESULTS.json"
    assert CORPUS_RESULTS.is_file(), "lancer python detector/tests/support/measure.py"


def test_the_warehouse_is_left_untouched(empty_warehouse: Path, tmp_path: Path) -> None:
    # L'export ouvre la base en lecture seule : une requête qui écrirait échoue au lieu de
    # modifier l'entrepôt que dbt a construit et testé.
    queries = tmp_path / "queries"
    write_query(queries, "evil", "create table t as select 1 as n")

    with pytest.raises(duckdb.Error):
        export(empty_warehouse, tmp_path / "out", queries=queries)


# --- Les requêtes du tableau de bord ----------------------------------------------------------
# Elles tournent ici sur une petite base qui reprend les colonnes utiles des modèles dbt
# (fct_crate_status, seed crate_statuses).

DETECTOR = "0.0.1-abc"


@pytest.fixture
def warehouse(tmp_path: Path) -> Path:
    path = tmp_path / "warehouse.duckdb"
    with duckdb.connect(str(path)) as db:
        db.sql(
            """
            create table crate_statuses as
            select * from (values
                ('classically-broken', 1, 'Algorithme déjà cassé détecté'),
                ('vulnerable-without-pq', 2, 'Vulnérable sans PQ'),
                ('no-crypto-detected', 7, 'Aucune cryptographie détectée'),
                ('not-scanned', null, 'Pas de scan')
            ) t(status, urgency_rank, label)
            """
        )
        db.sql(
            """
            create table fct_crate_status (
                dump_date date, detector_version varchar, crate_name varchar,
                crate_version varchar, level varchar, status varchar
            )
            """
        )
        rows = [
            # N1 : deux crates vulnérables, une sans crypto ; N2 : une cassée, deux sans.
            ("a", "N1", "vulnerable-without-pq"),
            ("b", "N1", "vulnerable-without-pq"),
            ("c", "N1", "no-crypto-detected"),
            ("a", "N2", "classically-broken"),
            ("b", "N2", "no-crypto-detected"),
            ("c", "N2", "no-crypto-detected"),
        ]
        db.executemany(
            "insert into fct_crate_status values (date '2026-12-11', ?, ?, '1.0.0', ?, ?)",
            [(DETECTOR, crate, level, status) for crate, level, status in rows],
        )
        # Pour algorithm_counts : la population (a, b, c en 1.0.0), la base de connaissances
        # et les détections.
        db.sql(
            f"""
            create table fct_population as
            select date '2026-12-11' as dump_date, '{DETECTOR}' as detector_version,
                crate_name, '1.0.0' as crate_version, true as is_scanned
            from (values ('a'), ('b'), ('c')) t(crate_name)
            """
        )
        db.sql(
            f"""
            create table dim_algorithm as
            select '{DETECTOR}' as detector_version, * from (values
                ('sha-1', 'SHA-1', 'SHA-1', 'hash', 'classically-broken'),
                ('rsa-signature', 'RSA (signature)', 'RSA', 'signature', 'quantum-vulnerable'),
                ('ml-kem', 'ML-KEM', 'ML-KEM', 'kem', 'quantum-resistant')
            ) t(algorithm_id, algorithm_name, family, primitive, classification)
            """
        )
        db.sql(
            """
            create table fct_detections (
                detector_version varchar, crate_name varchar, crate_version varchar,
                algorithm_id varchar, classification varchar, level varchar,
                location varchar
            )
            """
        )
        detections = [
            # RSA en N1 dans a et b ; en N2 dans a seulement, mais à deux endroits.
            ("a", "1.0.0", "rsa-signature", "quantum-vulnerable", "N1", "Cargo.toml"),
            ("b", "1.0.0", "rsa-signature", "quantum-vulnerable", "N1", "Cargo.toml"),
            ("a", "1.0.0", "rsa-signature", "quantum-vulnerable", "N2", "src/lib.rs"),
            ("a", "1.0.0", "rsa-signature", "quantum-vulnerable", "N2", "src/sign.rs"),
            ("a", "1.0.0", "sha-1", "classically-broken", "N2", "src/lib.rs"),
            # Une ancienne version de c, scannée mais sortie de la population du dump.
            ("c", "0.9.0", "sha-1", "classically-broken", "N1", "Cargo.toml"),
        ]
        db.executemany(
            "insert into fct_detections values (?, ?, ?, ?, ?, ?, ?)",
            [(DETECTOR, *detection) for detection in detections],
        )
    return path


def test_status_counts_cover_every_status_of_each_level(warehouse: Path, tmp_path: Path) -> None:
    # Un statut absent d'un niveau y figure avec 0 crate : les graphiques gardent les mêmes
    # catégories d'un niveau et d'un dump à l'autre, et un « 0 » se lit, un trou non.
    export(warehouse, tmp_path / "out")
    counts = read(tmp_path / "out" / "status_counts.json")

    n1 = {r["status"]: r for r in counts if r["level"] == "N1"}
    assert set(n1) == {
        "classically-broken",
        "vulnerable-without-pq",
        "no-crypto-detected",
        "not-scanned",
    }
    assert n1["vulnerable-without-pq"] == {
        "dump_date": "2026-12-11",
        "detector_version": DETECTOR,
        "level": "N1",
        "status": "vulnerable-without-pq",
        "urgency_rank": 2,
        "label": "Vulnérable sans PQ",
        "crate_count": 2,
        "population_count": 3,
    }
    assert n1["classically-broken"]["crate_count"] == 0
    assert n1["classically-broken"]["population_count"] == 3


def test_status_counts_keep_levels_apart(warehouse: Path, tmp_path: Path) -> None:
    # N1 et N2 ne sont jamais additionnés (cadrage de l'entrepôt).
    export(warehouse, tmp_path / "out")
    counts = read(tmp_path / "out" / "status_counts.json")

    by_level = {(r["level"], r["status"]): r["crate_count"] for r in counts if r["crate_count"] > 0}
    assert by_level == {
        ("N1", "vulnerable-without-pq"): 2,
        ("N1", "no-crypto-detected"): 1,
        ("N2", "classically-broken"): 1,
        ("N2", "no-crypto-detected"): 2,
    }


def test_status_counts_are_ordered_by_urgency(warehouse: Path, tmp_path: Path) -> None:
    # Ordre stable (dump, détecteur, niveau, urgence, « not-scanned » en dernier) : deux
    # exports des mêmes données donnent le même fichier, octet pour octet.
    export(warehouse, tmp_path / "out")
    counts = read(tmp_path / "out" / "status_counts.json")

    n1 = [r["status"] for r in counts if r["level"] == "N1"]
    assert n1 == [
        "classically-broken",
        "vulnerable-without-pq",
        "no-crypto-detected",
        "not-scanned",
    ]


def algorithm_counts(warehouse: Path, out: Path) -> dict[tuple[str, str], dict]:
    export(warehouse, out)
    rows = read(out / "algorithm_counts.json")
    return {(r["level"], r["algorithm_id"]): r for r in rows}


def test_algorithm_counts_count_crates_not_detections(warehouse: Path, tmp_path: Path) -> None:
    # Une crate qui désigne RSA à deux endroits de son code compte pour une crate : la page
    # dit « dans combien de crates », pas « combien de fois ».
    counts = algorithm_counts(warehouse, tmp_path / "out")

    assert counts[("N2", "rsa-signature")] == {
        "dump_date": "2026-12-11",
        "detector_version": DETECTOR,
        "level": "N2",
        "algorithm_id": "rsa-signature",
        "algorithm_name": "RSA (signature)",
        "family": "RSA",
        "primitive": "signature",
        "classification": "quantum-vulnerable",
        "crate_count": 1,
        "population_count": 3,
    }
    assert counts[("N1", "rsa-signature")]["crate_count"] == 2


def test_algorithm_counts_cover_the_whole_knowledge_base(warehouse: Path, tmp_path: Path) -> None:
    # Un algorithme de la base jamais détecté figure avec 0, à chaque niveau : qu'aucune
    # crate n'utilise ML-KEM est un constat, qu'un trou dans le fichier ne dirait pas.
    counts = algorithm_counts(warehouse, tmp_path / "out")

    assert set(counts) == {
        (level, algorithm)
        for level in ("N1", "N2")
        for algorithm in ("sha-1", "rsa-signature", "ml-kem")
    }
    assert counts[("N1", "ml-kem")]["crate_count"] == 0
    assert counts[("N2", "ml-kem")]["crate_count"] == 0


def test_algorithm_counts_only_count_the_version_of_the_dump(
    warehouse: Path, tmp_path: Path
) -> None:
    # SHA-1 détecté dans c 0.9.0, mais le dump retient c 1.0.0 : même règle que les
    # statuts, une version n'hérite pas du scan d'une autre.
    counts = algorithm_counts(warehouse, tmp_path / "out")

    assert counts[("N1", "sha-1")]["crate_count"] == 0
    assert counts[("N2", "sha-1")]["crate_count"] == 1


def add_pass(warehouse: Path, dump: str, detector: str, scanned: str) -> None:
    """Ajoute un passage sur a, b et c : `detector` n'y a scanné que les crates de `scanned`."""
    with duckdb.connect(str(warehouse)) as db:
        db.execute(
            f"""
            insert into fct_population
            select date '{dump}', '{detector}', crate_name, '1.0.0',
                contains('{scanned}', crate_name)
            from (values ('a'), ('b'), ('c')) t(crate_name)
            """
        )
        db.execute(
            f"""
            insert into fct_crate_status
            select date '{dump}', '{detector}', crate_name, '1.0.0', level,
                if(contains('{scanned}', crate_name), 'no-crypto-detected', 'not-scanned')
            from (values ('a'), ('b'), ('c')) t(crate_name), (values ('N1'), ('N2')) l(level)
            """
        )
        if detector != DETECTOR:
            db.execute(
                f"insert into dim_algorithm select '{detector}', * exclude (detector_version) "
                f"from dim_algorithm where detector_version = '{DETECTOR}'"
            )


@pytest.mark.parametrize(
    ("dump", "detector", "scanned", "expected"),
    [
        # Un dump plus ancien : la page n'affiche que le dernier, le fichier aussi.
        ("2026-12-04", DETECTOR, "abc", ("2026-12-11", DETECTOR)),
        # Un dump plus récent, même à moitié scanné, l'emporte.
        ("2026-12-18", DETECTOR, "a", ("2026-12-18", DETECTOR)),
        # Sur un même dump, un nouveau détecteur ne l'emporte qu'une fois aussi complet.
        ("2026-12-11", "0.0.2-new", "ab", ("2026-12-11", DETECTOR)),
        ("2026-12-11", "0.0.2-new", "abc", ("2026-12-11", "0.0.2-new")),
    ],
)
def test_algorithm_counts_only_keep_the_latest_pass(
    warehouse: Path,
    tmp_path: Path,
    dump: str,
    detector: str,
    scanned: str,
    expected: tuple[str, str],
) -> None:
    # Le fichier garderait sinon tous les algorithmes de chaque passage (~90 ko par dump et
    # par semaine), alors que la page n'en lit qu'un. Le choix est celui de la page
    # (dashboard/src/data/latestPass.ts) : s'ils divergeaient, elle serait vide.
    add_pass(warehouse, dump, detector, scanned)

    # Les lignes brutes, pas `algorithm_counts` : son dictionnaire masquerait un passage en trop.
    export(warehouse, tmp_path / "out")
    rows = read(tmp_path / "out" / "algorithm_counts.json")

    assert {(r["dump_date"], r["detector_version"]) for r in rows} == {expected}
    assert len(rows) == 6  # 3 algorithmes, 2 niveaux


def test_algorithm_counts_are_ordered_by_frequency(warehouse: Path, tmp_path: Path) -> None:
    # Ordre stable : niveau, puis du plus fréquent au plus rare, puis l'identifiant.
    export(warehouse, tmp_path / "out")
    rows = read(tmp_path / "out" / "algorithm_counts.json")

    assert [(r["level"], r["algorithm_id"]) for r in rows] == [
        ("N1", "rsa-signature"),
        ("N1", "ml-kem"),
        ("N1", "sha-1"),
        ("N2", "rsa-signature"),
        ("N2", "sha-1"),
        ("N2", "ml-kem"),
    ]


# --- En ligne de commande ----------------------------------------------------------------------
# Sans Dagster : après un `dbt build` lancé à la main, par exemple.


def test_the_command_line_exports_a_warehouse(warehouse: Path, tmp_path: Path) -> None:
    main(["--warehouse", str(warehouse), "--out", str(tmp_path / "out")])

    assert (tmp_path / "out" / "status_counts.json").is_file()
    assert (tmp_path / "out" / "corpus_measures.json").is_file()


def test_the_command_line_defaults_to_the_repository_folders() -> None:
    # La base construite par dbt (data/, ignoré par git) et le dossier publié du tableau de
    # bord (commité).
    root = CORPUS_RESULTS.parents[3]
    assert DEFAULT_WAREHOUSE == root / "data" / "warehouse.duckdb"
    assert DEFAULT_OUT_DIR == root / "dashboard" / "public" / "data"
