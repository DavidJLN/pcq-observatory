"""Les chiffres d'un rapport publié (phase 5) : un JSON par requête de `report_queries/`.

Même exigence que pour le tableau de bord : tout chiffre publié remonte à une requête du dépôt.
Deux différences :

- le rapport s'appuie sur des crates **vérifiées à la main**, pas sur les détections brutes. Les
  requêtes croisent donc l'entrepôt avec les fiches de `detector/tests/corpus/` ;
- une édition est **figée** : son dump et ses détecteurs sont écrits dans `EDITIONS`. Un rescan
  ou un nouveau dump ne change pas un rapport déjà publié.

Les JSON sont commités dans `reports/data/<édition>/`. À lancer à la main, depuis la racine du
dépôt (venv activé) ; pas d'asset Dagster, puisque rien ne doit changer tout seul :

    python -m pqcobs_pipeline.report_export 2026-12
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import yaml

from pqcobs_pipeline.dashboard_export import DEFAULT_WAREHOUSE, write_results

QUERIES_DIR = Path(__file__).parent / "report_queries"

_ROOT = Path(__file__).resolve().parents[3]
CORPUS_DIR = _ROOT / "detector" / "tests" / "corpus"
DEFAULT_OUT_DIR = _ROOT / "reports" / "data"


@dataclass(frozen=True)
class Edition:
    """Ce sur quoi porte un rapport, une fois pour toutes."""

    name: str
    dump_date: date
    # Le détecteur dont on a vérifié toutes les détections à la main, avant toute correction.
    census_detector: str
    # Celui d'après les corrections, dont vient aussi la classification des algorithmes.
    detector: str
    # Fichiers de `corpus/samples/` : l'échantillon tiré parmi les crates sans détection, et la
    # recherche ciblée sur ces mêmes crates.
    sample: str
    sweep: str


EDITIONS = {
    edition.name: edition
    for edition in [
        Edition(
            name="2026-12",
            dump_date=date(2026, 12, 22),
            census_detector="0.2.0-248757165fa4",
            detector="0.3.0-bbc5355608b7",
            sample="undetected-2026-12-22-verified.txt",
            sweep="undetected-sweep-2026-12-22.txt",
        )
    ]
}


class ReportError(ValueError):
    """Les données ne permettent pas d'affirmer ce que le rapport affirme."""


@dataclass(frozen=True)
class ReportLabel:
    """Ce que le rapport retient d'une fiche."""

    crate: str
    version: str
    category: str
    missed: date | None
    used: tuple[str, ...]
    uncertain: tuple[str, ...]


def read_labels(corpus: Path) -> list[ReportLabel]:
    """Lit les fiches de `corpus`.

    Sans les revalider : c'est le rôle de `detector/tests/support/corpus_labels.py`, que les
    tests du détecteur appliquent à chaque fiche (et qui n'est pas livré avec `pqcobs`).
    """
    labels = []
    for path in sorted(corpus.glob("*.yaml")):
        entry = yaml.safe_load(path.read_text(encoding="utf-8"))
        labels.append(
            ReportLabel(
                crate=entry["crate"],
                version=entry["version"],
                category=entry["category"],
                missed=entry.get("missed"),
                used=tuple(item["algorithm"] for item in entry["used"] or []),
                uncertain=tuple(item["algorithm"] for item in entry.get("uncertain") or []),
            )
        )
    return labels


def export_report(
    edition: Edition,
    warehouse: Path,
    corpus: Path,
    out_dir: Path,
    queries: Path = QUERIES_DIR,
) -> list[Path]:
    """Écrit les chiffres de `edition` dans `out_dir`, et renvoie les fichiers écrits.

    Lève `ReportError`, sans rien écrire, si l'édition manque dans l'entrepôt ou si une crate
    détectée n'a pas de fiche.
    """
    # Base en mémoire : les fiches y deviennent des tables, à côté de l'entrepôt attaché en
    # lecture seule. `search_path` permet aux requêtes de nommer les deux sans préfixe.
    with duckdb.connect() as db:
        # ATTACH n'accepte pas de paramètre `?` : on double les apostrophes du chemin.
        location = str(warehouse).replace("'", "''")
        db.execute(f"attach '{location}' as warehouse (read_only)")
        db.execute("set search_path = 'memory.main,warehouse.main'")
        _load_edition(db, edition)
        _load_labels(db, read_labels(corpus))
        _load_samples(db, corpus / "samples", edition)
        # Les fichiers `_*.sql` créent des vues communes à plusieurs requêtes.
        for view in sorted(queries.glob("_*.sql")):
            db.execute(view.read_text(encoding="utf-8"))
        _check(db, edition)
        out_dir.mkdir(parents=True, exist_ok=True)
        return write_results(db, sorted(queries.glob("[!_]*.sql")), out_dir)


def _load_edition(db: duckdb.DuckDBPyConnection, edition: Edition) -> None:
    # Une table d'une ligne plutôt que des paramètres : les requêtes restent du SQL ordinaire.
    db.execute("create table edition (dump_date date, census_detector text, detector_version text)")
    db.execute(
        "insert into edition values (?, ?, ?)",
        [edition.dump_date, edition.census_detector, edition.detector],
    )


def _load_labels(db: duckdb.DuckDBPyConnection, labels: Sequence[ReportLabel]) -> None:
    db.execute("create table labels (crate text, version text, category text, missed date)")
    db.execute(
        "create table label_algorithms (crate text, version text, algorithm_id text,"
        " is_uncertain boolean)"
    )
    for label in labels:
        db.execute(
            "insert into labels values (?, ?, ?, ?)",
            [label.crate, label.version, label.category, label.missed],
        )
        for algorithms, is_uncertain in ((label.used, False), (label.uncertain, True)):
            for algorithm in algorithms:
                db.execute(
                    "insert into label_algorithms values (?, ?, ?, ?)",
                    [label.crate, label.version, algorithm, is_uncertain],
                )


def _load_samples(db: duckdb.DuckDBPyConnection, folder: Path, edition: Edition) -> None:
    """Les deux relevés texte, au format `crate-version | constat | …`."""
    db.execute("create table undetected_sample (release text, has_crypto boolean)")
    for release, finding in _rows(folder / edition.sample):
        db.execute(
            "insert into undetected_sample values (?, ?)", [release, finding.startswith("oui")]
        )
    # Seule la seconde partie de la recherche ciblée sert ici (code C ou assembleur embarqué) :
    # les crates de la première ont chacune leur fiche, marquée `missed`.
    db.execute("create table embedded_c (release text, content text)")
    for release, content in _rows(folder / edition.sweep, after="# 2."):
        db.execute("insert into embedded_c values (?, ?)", [release, content])


def _rows(path: Path, after: str | None = None) -> list[tuple[str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if after is not None:
        start = next((i for i, line in enumerate(lines) if line.startswith(after)), None)
        if start is None:
            raise ReportError(f"{path.name} : pas de partie « {after} »")
        lines = lines[start:]
    rows = [line.split(" | ") for line in lines if line.strip() and not line.startswith("#")]
    return [(row[0], row[1]) for row in rows]


def _check(db: duckdb.DuckDBPyConnection, edition: Edition) -> None:
    """Refuse de publier un chiffre faux plutôt que de le publier en silence."""
    found = db.execute("select count(distinct detector_version) from passes").fetchone()
    if found != (2,):
        raise ReportError(
            f"l'entrepôt n'a pas le dump du {edition.dump_date} pour les deux détecteurs"
        )
    unscanned = db.execute("select count(*) from passes where not is_scanned").fetchone()
    if unscanned != (0,):
        raise ReportError(f"{unscanned[0]} crates du dump n'ont pas été scannées")
    unlabelled = db.execute(
        "select distinct crate from passes anti join labels using (crate, version)"
        " where detection_count > 0 order by crate"
    ).fetchall()
    if unlabelled:
        names = ", ".join(name for (name,) in unlabelled)
        raise ReportError(f"crates détectées sans fiche vérifiée : {names}")
    unknown = db.execute(
        "select distinct algorithm_id from verified_algorithms where classification is null"
    ).fetchall()
    if unknown:
        names = ", ".join(name for (name,) in unknown)
        raise ReportError(f"algorithmes absents de la base du détecteur : {names}")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("edition", choices=sorted(EDITIONS), help="édition du rapport")
    parser.add_argument(
        "--warehouse", type=Path, default=DEFAULT_WAREHOUSE, help="base DuckDB de l'entrepôt"
    )
    arguments = parser.parse_args(argv)
    edition = EDITIONS[arguments.edition]
    out_dir = DEFAULT_OUT_DIR / edition.name
    for path in export_report(edition, arguments.warehouse, CORPUS_DIR, out_dir):
        print(f"Écrit : {path}")


if __name__ == "__main__":
    main()
