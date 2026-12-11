"""Lecture du dump de crates.io : extraction des tables utiles, puis calcul de la population.

Le vrai dump (https://static.crates.io/db-dump.tar.gz, ~2,5 Go) est une archive tar.gz de
fichiers CSV, un par table de la base PostgreSQL de crates.io. Les tests fabriquent un
mini-dump avec les mêmes en-têtes (relevés sur le dump du 2026-12-11) et quelques lignes.
"""

import csv
import io
import json
import tarfile
from pathlib import Path

from dagster import materialize

from pqcobs_pipeline.crates_io import (
    POPULATION_COLUMNS,
    CrateRelease,
    extract_tables,
    read_population,
)
from pqcobs_pipeline.definitions import CratesIo, DataDirectory, crates_io_dump, population

DUMP_DIR = "2026-12-11-020012"  # nom du dossier racine de l'archive : date et heure du dump
TIMESTAMP = "2026-12-11T02:00:12.683133801Z"

# Colonnes réelles, dans l'ordre du dump.
CRATES = [
    "created_at",
    "description",
    "documentation",
    "homepage",
    "id",
    "max_features",
    "max_upload_size",
    "name",
    "readme",
    "repository",
    "trustpub_only",
    "updated_at",
]
VERSIONS = [
    "bin_names",
    "categories",
    "crate_id",
    "crate_size",
    "created_at",
    "description",
    "documentation",
    "downloads",
    "edition",
    "features",
    "has_lib",
    "homepage",
    "id",
    "keywords",
    "license",
    "links",
    "num",
    "num_no_build",
    "published_by",
    "repository",
    "rust_version",
    "tar_sha256",
    "updated_at",
    "yanked",
    "zip_json_sha256",
    "zip_sha256",
]
DEFAULT_VERSIONS = ["crate_id", "num_versions", "version_id"]
VERSION_DOWNLOADS = ["date", "downloads", "version_id"]
DEPENDENCIES = [
    "crate_id",
    "default_features",
    "explicit_name",
    "features",
    "id",
    "kind",
    "optional",
    "req",
    "target",
    "version_id",
]


def sha(char: str) -> str:
    """Une empreinte SHA-256 factice (64 caractères hexadécimaux)."""
    return char * 64


def table(header: list[str], rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=header, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def crate(id_: str, name: str) -> dict[str, str]:
    # Un `readme` sur plusieurs lignes, avec virgules et guillemets, comme dans le vrai dump.
    return {"id": id_, "name": name, "readme": f'# {name}\n\nUne crate, "vraiment".\n'}


def version(id_: str, crate_id: str, num: str, checksum: str, yanked: str = "f") -> dict[str, str]:
    # PostgreSQL exporte le type `bytea` (octets bruts) en hexadécimal précédé de `\x`.
    return {
        "id": id_,
        "crate_id": crate_id,
        "num": num,
        "tar_sha256": f"\\x{checksum}",
        "yanked": yanked,
    }


def write_dump(path: Path) -> Path:
    """Un mini-dump : 4 crates, dont une seule version par défaut retirée (`yanked`)."""
    tables = {
        "crates.csv": table(
            CRATES,
            [crate("1", "alpha"), crate("2", "beta"), crate("3", "gamma"), crate("4", "delta")],
        ),
        "versions.csv": table(
            VERSIONS,
            [
                version("10", "1", "1.0.0", sha("a")),
                version("11", "1", "1.1.0", sha("b")),  # version par défaut d'alpha
                version("20", "2", "0.3.0", sha("c")),
                version("30", "3", "2.0.0", sha("d")),
                version("40", "4", "0.1.0", sha("e"), yanked="t"),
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
        # Téléchargements par version et par jour. alpha : 30 + 5 + 10 = 45, toutes versions
        # confondues ; beta et gamma : 40 chacune ; delta : 100, mais retirée.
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
    }
    with tarfile.open(path, "w:gz") as archive:
        _add(archive, f"{DUMP_DIR}/metadata.json", json.dumps({"timestamp": TIMESTAMP}))
        for name, content in tables.items():
            _add(archive, f"{DUMP_DIR}/data/{name}", content)
    return path


def _add(archive: tarfile.TarFile, name: str, content: str) -> None:
    data = content.encode()
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# --- Extraction ------------------------------------------------------------------------------


def test_extract_keeps_only_requested_tables_and_columns(tmp_path: Path) -> None:
    # Le vrai dump décompressé pèse ~10 Go, surtout à cause des `readme` : on n'écrit que les
    # colonnes utiles, en lisant l'archive au fil de l'eau (sans la décompresser entière).
    archive = write_dump(tmp_path / "db-dump.tar.gz")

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
    extract_tables(write_dump(tmp_path / "db-dump.tar.gz"), destination, POPULATION_COLUMNS)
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


# --- Assets Dagster --------------------------------------------------------------------------


def test_assets_build_the_population_from_the_dump(tmp_path: Path) -> None:
    # Bout à bout : téléchargement (une URL `file://` remplace crates.io), extraction, calcul.
    # Les ressources Dagster portent ce qui change entre les tests et la production : l'URL du
    # dump et le dossier de données.
    archive = write_dump(tmp_path / "db-dump.tar.gz")

    result = materialize(
        [crates_io_dump, population],
        resources={
            "crates_io": CratesIo(dump_url=archive.as_uri()),
            "data_directory": DataDirectory(path=str(tmp_path / "data")),
        },
    )

    assert result.success
    assert [r.name for r in result.output_for_node("population")] == ["alpha", "beta", "gamma"]
