"""Les chiffres d'un rapport : entrepôt + fiches vérifiées à la main → JSON commités.

Un petit entrepôt et quelques fiches écrits ici suffisent : les règles testées sont celles des
requêtes (qui compte, et dans quel rôle), pas le contenu du vrai recensement.
"""

import json
from datetime import date
from pathlib import Path

import duckdb
import pytest

from pqcobs_pipeline.report_export import (
    CORPUS_DIR,
    DEFAULT_OUT_DIR,
    EDITIONS,
    Edition,
    ReportError,
    export_report,
    read_labels,
)

EDITION = Edition(
    "2026-12", date(2026, 12, 22), "0.2.0-old", "0.3.0-new", "sample.txt", "sweep.txt"
)

# Nom → détections de l'ancien détecteur, puis du nouveau, dans l'ordre des téléchargements.
POPULATION = {"lib": (3, 3), "app": (1, 2), "trap": (1, 1), "hidden": (0, 1), "plain": (0, 0)}


def write_label(corpus: Path, crate: str, category: str, used: list[str], extra: str = "") -> None:
    items = "".join(f"\n  - {{algorithm: {a}, evidence: 'src/lib.rs:1'}}" for a in used) or " []"
    (corpus / f"{crate}-1.0.0.yaml").write_text(
        f"crate: {crate}\nversion: 1.0.0\ncategory: {category}\nused:{items}\n{extra}"
    )


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    folder = tmp_path / "corpus"
    (folder / "samples").mkdir(parents=True)
    write_label(folder, "lib", "crypto-library", ["rsa", "ml-kem", "sha-1"])
    uncertain = "uncertain:\n  - {algorithm: ml-kem, reason: doute}\n"
    write_label(folder, "app", "crypto-user", ["rsa"], uncertain)
    write_label(folder, "trap", "false-positive-trap", [])
    write_label(folder, "hidden", "crypto-user", ["sha-1"], "missed: 2026-12-22\n")
    # Étiquetée, mais ni détectée ni ratée : hors du recensement.
    write_label(folder, "plain", "no-crypto", [])
    (folder / "samples" / "sample.txt").write_text(
        "# commentaire\nplain-1.0.0 | aucun\nblob-1.0.0+2.0 | oui, code C\n"
    )
    (folder / "samples" / "sweep.txt").write_text(
        "# 1. Code Rust\nhidden-1.0.0 | sha-1 | utilise | code propre\n"
        "\n# 2. Code C embarqué\nblob-1.0.0+2.0 | bibliothèque C\n"
    )
    return folder


@pytest.fixture
def warehouse(tmp_path: Path) -> Path:
    path = tmp_path / "warehouse.duckdb"
    with duckdb.connect(str(path)) as db:
        db.execute(
            "create table fct_population (dump_date date, detector_version text, crate_name text,"
            " crate_version text, rank integer, recent_downloads bigint, is_scanned boolean,"
            " detection_count integer)"
        )
        db.execute(
            "create table dim_algorithm (detector_version text, algorithm_id text,"
            " algorithm_name text, family text, classification text)"
        )
        for rank, (crate, counts) in enumerate(POPULATION.items(), start=1):
            for detector, count in zip(("0.2.0-old", "0.3.0-new"), counts, strict=True):
                # Un dump plus récent, où rien n'est détecté : l'édition ne doit pas le voir.
                for day, detections in (("2026-12-22", count), ("2026-12-29", 0)):
                    db.execute(
                        "insert into fct_population values (?, ?, ?, '1.0.0', ?, ?, true, ?)",
                        [day, detector, crate, rank, 1000 - rank, detections],
                    )
        for algorithm, classification in {
            "rsa": "quantum-vulnerable",
            "ml-kem": "quantum-resistant",
            "sha-1": "classically-broken",
            "sha-256": "quantum-safe-symmetric",
        }.items():
            db.execute(
                "insert into dim_algorithm values ('0.3.0-new', ?, ?, 'F', ?)",
                [algorithm, algorithm.upper(), classification],
            )
    return path


def exported(warehouse: Path, corpus: Path, out: Path) -> dict[str, list[dict]]:
    paths = export_report(EDITION, warehouse, corpus, out)
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in paths}


def test_overview_counts_the_verified_crates(warehouse: Path, corpus: Path, tmp_path: Path) -> None:
    (overview,) = exported(warehouse, corpus, tmp_path / "out")["overview"]

    assert overview == {
        "dump_date": "2026-12-22",
        "census_detector": "0.2.0-old",
        "detector_version": "0.3.0-new",
        "population_count": 5,
        "detected_by_census": 3,
        "detected_now": 4,
        "verified": 4,  # 3 détectées + 1 ratée
        "missed": 1,
        "provides": 1,
        "uses": 2,
        "no_crypto": 1,
        "embedded_c": 1,
        "sample_size": 2,
        "sample_with_crypto": 1,
    }


def test_roles_count_crates_by_class(warehouse: Path, corpus: Path, tmp_path: Path) -> None:
    roles = {row["role"]: row for row in exported(warehouse, corpus, tmp_path / "out")["roles"]}

    # Une crate compte dans chaque classe qu'elle touche.
    provides = roles["provides"]
    assert (provides["crates"], provides["quantum_vulnerable"], provides["post_quantum"]) == (
        1,
        1,
        1,
    )
    assert provides["vulnerable_without_post_quantum"] == 0
    uses = roles["uses"]
    assert (uses["crates"], uses["quantum_vulnerable"], uses["classically_broken"]) == (2, 1, 1)
    # `app` a un ML-KEM incertain : il ne compte pas comme une protection.
    assert (uses["post_quantum"], uses["vulnerable_without_post_quantum"]) == (0, 1)


def test_crates_are_listed_with_their_role(warehouse: Path, corpus: Path, tmp_path: Path) -> None:
    crates = exported(warehouse, corpus, tmp_path / "out")["crates"]

    assert [(c["crate"], c["role"], c["missed"]) for c in crates] == [
        ("lib", "provides", False),
        ("app", "uses", False),
        ("trap", "none", False),
        ("hidden", "uses", True),
    ]
    assert crates[0]["algorithms"] == ["ml-kem", "rsa", "sha-1"]
    assert crates[1]["uncertain"] == ["ml-kem"]
    assert crates[2]["algorithms"] == []


def test_algorithms_keep_those_never_found(warehouse: Path, corpus: Path, tmp_path: Path) -> None:
    rows = exported(warehouse, corpus, tmp_path / "out")["algorithms"]

    counts = {r["algorithm_id"]: (r["provided_by"], r["used_by"]) for r in rows}
    assert counts == {"rsa": (1, 1), "sha-1": (1, 1), "ml-kem": (1, 0), "sha-256": (0, 0)}


@pytest.mark.parametrize("unlabelled", ["lib", "hidden"])
def test_a_detected_crate_without_label_stops_the_export(
    warehouse: Path, corpus: Path, tmp_path: Path, unlabelled: str
) -> None:
    # Le rapport annonce que toutes les crates détectées ont été vérifiées : ce doit être vrai,
    # pour le détecteur du recensement comme pour le détecteur actuel.
    (corpus / f"{unlabelled}-1.0.0.yaml").unlink()

    with pytest.raises(ReportError, match=unlabelled):
        export_report(EDITION, warehouse, corpus, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_an_edition_absent_from_the_warehouse_is_refused(
    warehouse: Path, corpus: Path, tmp_path: Path
) -> None:
    gone = Edition("x", date(2020, 1, 1), "0.2.0-old", "0.3.0-new", "sample.txt", "sweep.txt")

    with pytest.raises(ReportError, match="2020-01-01"):
        export_report(gone, warehouse, corpus, tmp_path / "out")


@pytest.mark.parametrize("edition", EDITIONS.values(), ids=lambda e: e.name)
def test_published_crates_match_their_labels(edition: Edition) -> None:
    # Sans entrepôt (en CI) : corriger une fiche sans réexporter rendrait le rapport faux.
    published = json.loads((DEFAULT_OUT_DIR / edition.name / "crates.json").read_text("utf-8"))
    labels = {(label.crate, label.version): label for label in read_labels(CORPUS_DIR)}

    assert published
    for row in published:
        label = labels[row["crate"], row["version"]]
        assert (row["algorithms"], row["uncertain"]) == (
            sorted(label.used),
            sorted(label.uncertain),
        ), row["crate"]
