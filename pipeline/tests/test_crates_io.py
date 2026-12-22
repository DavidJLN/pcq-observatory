"""Lecture du dump de crates.io : extraction des tables utiles, puis calcul de la population.

Le vrai dump (https://static.crates.io/db-dump.tar.gz, ~2,5 Go) est une archive tar.gz de
fichiers CSV, un par table de la base PostgreSQL de crates.io. Les tests fabriquent un
mini-dump avec les mêmes en-têtes (voir `support/fakes.py`) et quelques lignes.
"""

import csv
import json
from datetime import date
from pathlib import Path

from fakes import (
    CRATES,
    DEFAULT_VERSIONS,
    DEPENDENCIES,
    TIMESTAMP,
    VERSION_DOWNLOADS,
    VERSIONS,
    crate_row,
    sha,
    table,
    version_row,
    write_dump,
)
from pqcobs_pipeline.crates_io import (
    POPULATION_COLUMNS,
    CrateRelease,
    extract_tables,
    latest_dump_date,
    latest_population,
    read_population,
    write_population,
)


def scenario_dump(path: Path) -> Path:
    """Un mini-dump : 4 crates, dont une seule version par défaut retirée (`yanked`)."""
    return write_dump(
        path,
        {
            "crates.csv": table(
                CRATES,
                [
                    crate_row("1", "alpha"),
                    crate_row("2", "beta"),
                    crate_row("3", "gamma"),
                    crate_row("4", "delta"),
                ],
            ),
            "versions.csv": table(
                VERSIONS,
                [
                    version_row("10", "1", "1.0.0", sha("a")),
                    version_row("11", "1", "1.1.0", sha("b")),  # version par défaut d'alpha
                    version_row("20", "2", "0.3.0", sha("c")),
                    version_row("30", "3", "2.0.0", sha("d")),
                    version_row("40", "4", "0.1.0", sha("e"), yanked="t"),
                ],
            ),
            "default_versions.csv": table(
                DEFAULT_VERSIONS,
                [
                    {"crate_id": "1", "num_versions": "2", "version_id": "11"},
                    {"crate_id": "2", "num_versions": "1", "version_id": "20"},
                    {"crate_id": "3", "num_versions": "1", "version_id": "30"},
                    {"crate_id": "4", "num_versions": "1", "version_id": "40"},
                ],
            ),
            # Téléchargements par version et par jour. alpha : 30 + 5 + 10 = 45, toutes
            # versions confondues ; beta et gamma : 40 chacune ; delta : 100, mais retirée.
            "version_downloads.csv": table(
                VERSION_DOWNLOADS,
                [
                    {"date": "2026-12-10", "downloads": "30", "version_id": "10"},
                    {"date": "2026-12-11", "downloads": "5", "version_id": "10"},
                    {"date": "2026-12-11", "downloads": "10", "version_id": "11"},
                    {"date": "2026-12-11", "downloads": "40", "version_id": "20"},
                    {"date": "2026-12-11", "downloads": "40", "version_id": "30"},
                    {"date": "2026-12-11", "downloads": "100", "version_id": "40"},
                ],
            ),
            "dependencies.csv": table(DEPENDENCIES, []),
        },
    )


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# --- Extraction ------------------------------------------------------------------------------


def test_extract_keeps_only_requested_tables_and_columns(tmp_path: Path) -> None:
    # Le vrai dump décompressé pèse ~10 Go, surtout à cause des `readme` : on n'écrit que les
    # colonnes utiles, en lisant l'archive au fil de l'eau (sans la décompresser entière).
    archive = scenario_dump(tmp_path / "db-dump.tar.gz")

    timestamp = extract_tables(archive, tmp_path / "tables", {"crates": ["id", "name"]})

    assert timestamp == TIMESTAMP
    assert sorted(p.name for p in (tmp_path / "tables").iterdir()) == ["crates.csv"]
    assert read_csv(tmp_path / "tables" / "crates.csv") == [
        {"id": "1", "name": "alpha"},
        {"id": "2", "name": "beta"},
        {"id": "3", "name": "gamma"},
        {"id": "4", "name": "delta"},
    ]


# --- Population ------------------------------------------------------------------------------


def extracted(tmp_path: Path) -> Path:
    destination = tmp_path / "tables"
    archive = scenario_dump(tmp_path / "db-dump.tar.gz")
    extract_tables(archive, destination, POPULATION_COLUMNS)
    return destination


def test_population_is_ranked_by_recent_downloads_of_all_versions(tmp_path: Path) -> None:
    # Critère de la liste « recent downloads » de crates.io : téléchargements des 90 derniers
    # jours (la fenêtre de `version_downloads`), toutes versions de la crate confondues. La
    # version retenue est la version par défaut de crates.io. Égalité : ordre alphabétique,
    # pour que la population ne dépende pas de l'ordre des lignes du dump.
    population = read_population(extracted(tmp_path), size=3)

    assert population == [
        CrateRelease(name="alpha", version="1.1.0", checksum=sha("b"), recent_downloads=45),
        CrateRelease(name="beta", version="0.3.0", checksum=sha("c"), recent_downloads=40),
        CrateRelease(name="gamma", version="2.0.0", checksum=sha("d"), recent_downloads=40),
    ]


def test_crate_whose_default_version_is_yanked_is_left_out(tmp_path: Path) -> None:
    # crates.io ne retient une version retirée (`yanked`) comme version par défaut que si
    # toutes le sont : la crate n'est alors plus installable par un nouveau projet.
    population = read_population(extracted(tmp_path), size=10)

    assert "delta" not in {release.name for release in population}


def test_size_limits_the_population(tmp_path: Path) -> None:
    assert [r.name for r in read_population(extracted(tmp_path), size=1)] == ["alpha"]


def test_population_snapshot_is_one_line_per_crate_with_its_rank(tmp_path: Path) -> None:
    # L'instantané daté de la population : l'entrepôt (phase 3) saura ainsi, pour chaque dump,
    # quelles crates étaient les plus téléchargées et à quelle version. Joint aux scans, il
    # donne l'évolution de l'écosystème dans le temps.
    releases = [
        CrateRelease("alpha", "1.1.0", sha("b"), 45),
        CrateRelease("beta", "0.3.0", sha("c"), 40),
    ]
    path = tmp_path / "populations" / "2026-12-11.jsonl"

    write_population(releases, path, TIMESTAMP)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [
        {
            "dump": TIMESTAMP,
            "rank": 1,
            "crate": "alpha",
            "version": "1.1.0",
            "checksum": sha("b"),
            "recent_downloads": 45,
        },
        {
            "dump": TIMESTAMP,
            "rank": 2,
            "crate": "beta",
            "version": "0.3.0",
            "checksum": sha("c"),
            "recent_downloads": 40,
        },
    ]


def test_latest_population_reads_back_the_most_recent_snapshot(tmp_path: Path) -> None:
    # Ce que lit le sensor de scan : la population du dernier dump, relue depuis son
    # instantané (les noms de fichier AAAA-MM-JJ se trient dans l'ordre chronologique).
    old = [CrateRelease("alpha", "1.0.0", sha("a"), 50)]
    new = [
        CrateRelease("alpha", "1.1.0", sha("b"), 45),
        CrateRelease("beta", "0.3.0", sha("c"), 40),
    ]
    write_population(old, tmp_path / "2026-12-04.jsonl", TIMESTAMP)
    write_population(new, tmp_path / "2026-12-11.jsonl", TIMESTAMP)

    assert latest_population(tmp_path) == new


def test_latest_population_is_empty_before_the_first_dump(tmp_path: Path) -> None:
    assert latest_population(tmp_path / "populations") == []


def test_latest_dump_date_is_the_date_of_the_most_recent_snapshot(tmp_path: Path) -> None:
    # Ce que lit le sensor de rafraîchissement pour connaître l'âge des données. La date est
    # celle du dump (le nom du fichier), pas celle du téléchargement.
    write_population([], tmp_path / "2026-12-11.jsonl", TIMESTAMP)
    write_population([], tmp_path / "2026-12-04.jsonl", TIMESTAMP)

    assert latest_dump_date(tmp_path) == date(2026, 12, 11)
    assert latest_dump_date(tmp_path / "missing") is None
