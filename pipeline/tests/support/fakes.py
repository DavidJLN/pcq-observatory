"""Faux crates.io pour les tests : mini-dump et archives `.crate`, servis par URL `file://`.

`urllib` lit une URL `file://` comme une URL `https://` : les tests passent par le même code
que la production, sans réseau.
"""

import csv
import hashlib
import io
import json
import tarfile
from pathlib import Path
from typing import NoReturn

from pqcobs_pipeline.crates_io import CrateRelease

DUMP_DIR = "2026-12-11-020012"  # nom du dossier racine de l'archive : date et heure du dump
TIMESTAMP = "2026-12-11T02:00:12.683133801Z"

# Colonnes réelles des tables, dans l'ordre du dump (relevées sur le dump du 2026-12-11).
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
    """Le texte d'un CSV du dump ; les colonnes absentes de `rows` restent vides."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=header, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def crate_row(id_: str, name: str) -> dict[str, str]:
    # Un `readme` sur plusieurs lignes, avec virgules et guillemets, comme dans le vrai dump.
    return {"id": id_, "name": name, "readme": f'# {name}\n\nUne crate, "vraiment".\n'}


def version_row(
    id_: str, crate_id: str, num: str, checksum: str, yanked: str = "f"
) -> dict[str, str]:
    # PostgreSQL exporte le type `bytea` (octets bruts) en hexadécimal précédé de `\x`.
    return {
        "id": id_,
        "crate_id": crate_id,
        "num": num,
        "tar_sha256": f"\\x{checksum}",
        "yanked": yanked,
    }


def write_dump(path: Path, tables: dict[str, str]) -> Path:
    """Écrit une archive au format du dump : `metadata.json` et `data/<table>.csv`."""
    with tarfile.open(path, "w:gz") as archive:
        _add(archive, f"{DUMP_DIR}/metadata.json", json.dumps({"timestamp": TIMESTAMP}).encode())
        for name, content in tables.items():
            _add(archive, f"{DUMP_DIR}/data/{name}", content.encode())
    return path


def single_crate_dump(path: Path, release: CrateRelease) -> Path:
    """Un dump qui ne contient qu'une crate, à une version, avec son vrai checksum."""
    return write_dump(
        path,
        {
            "crates.csv": table(CRATES, [crate_row("1", release.name)]),
            "versions.csv": table(
                VERSIONS, [version_row("10", "1", release.version, release.checksum)]
            ),
            "default_versions.csv": table(
                DEFAULT_VERSIONS, [{"crate_id": "1", "num_versions": "1", "version_id": "10"}]
            ),
            "version_downloads.csv": table(
                VERSION_DOWNLOADS,
                [{"date": "2026-12-11", "downloads": "7", "version_id": "10"}],
            ),
        },
    )


LIB_RS = b"use sha2::Sha256;\n\npub fn digest() -> Sha256 {\n    Sha256::default()\n}\n"
CARGO_TOML = b'[package]\nname = "demo"\nversion = "1.0.0"\n\n[dependencies]\nsha2 = "0.11"\n'


def serve_crate(server: Path, name: str = "demo", version: str = "1.0.0") -> CrateRelease:
    """Publie sous `server/` l'archive `.crate` d'une crate qui utilise SHA-256.

    Renvoie la release qui la désigne, avec le vrai checksum de l'archive.
    """
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for member, content in {"Cargo.toml": CARGO_TOML, "src/lib.rs": LIB_RS}.items():
            _add(archive, f"{name}-{version}/{member}", content)
    data = buffer.getvalue()
    path = server / name / version / "download"
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    return CrateRelease(name, version, hashlib.sha256(data).hexdigest(), recent_downloads=7)


def _add(archive: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def slow_analysis(root: Path, kb: object) -> NoReturn:
    """Une analyse qui ne finit pas à temps, comme N2 sur les réexports en cycle (cexpr…).

    Au niveau du module, pas dans un test : le processus enfant l'importe par son nom.
    `NoReturn` : elle ne rend jamais de résultat, elle est tuée avant ou lève une erreur.
    """
    import time

    time.sleep(60)
    raise AssertionError("l'analyse aurait dû être tuée avant la fin de l'attente")
