"""Tests du téléchargement des sources d'une crate depuis crates.io (`pqcobs.fetch`).

Écrit en phase 1 pour le corpus, déplacé dans le paquet en phase 2 pour servir aussi au
pipeline. On télécharge l'archive `.crate` d'une version, on vérifie son SHA-256 contre le
checksum attendu (celui de l'étiquette, ou de l'index de crates.io), puis on l'extrait dans un
cache local. Ces tests n'utilisent pas le réseau : ils fabriquent une archive dans un dossier
temporaire et la servent par une URL `file://`, que `urllib` sait lire comme une URL `https://`.
"""

import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from pqcobs.fetch import SourceError, fetch_crate, verified_checksum


def make_crate(directory: Path, members: dict[str, bytes]) -> tuple[str, str]:
    """Écrit `demo/1.0.0/download` (une archive .crate) ; renvoie (URL de base, SHA-256)."""
    buffer = io.BytesIO()
    # Une archive .crate est un tar compressé en gzip, avec un dossier racine `nom-version/`.
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    data = buffer.getvalue()

    path = directory / "server" / "demo" / "1.0.0" / "download"
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    return (directory / "server").as_uri(), hashlib.sha256(data).hexdigest()


VALID_MEMBERS = {
    "demo-1.0.0/Cargo.toml": b'[package]\nname = "demo"\nversion = "1.0.0"\n',
    "demo-1.0.0/src/lib.rs": b"",
}


def test_downloads_verifies_and_extracts(tmp_path: Path) -> None:
    base_url, checksum = make_crate(tmp_path, VALID_MEMBERS)

    root = fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    assert root == tmp_path / "cache" / "demo-1.0.0"
    assert (root / "Cargo.toml").is_file()
    assert (root / "src" / "lib.rs").is_file()


def test_uses_cache_on_second_call(tmp_path: Path) -> None:
    base_url, checksum = make_crate(tmp_path, VALID_MEMBERS)
    fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    # Le « serveur » disparaît : le second appel doit se contenter du cache.
    (tmp_path / "server" / "demo" / "1.0.0" / "download").unlink()
    root = fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    assert (root / "Cargo.toml").is_file()


def test_records_the_checksum_it_verified(tmp_path: Path) -> None:
    # Le SHA-256 calculé au téléchargement est noté à côté des sources : c'est lui, et non le
    # checksum attendu recopié, que le scan publie (constat F2 de l'audit).
    base_url, checksum = make_crate(tmp_path, VALID_MEMBERS)

    root = fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    assert verified_checksum(root) == checksum


def test_cache_of_another_archive_is_downloaded_again(tmp_path: Path) -> None:
    # Même nom et même version, autres octets (autre registre, archive refaite) : le cache ne
    # correspond plus au checksum attendu, il est remplacé au lieu d'être analysé tel quel.
    base_url, old_checksum = make_crate(tmp_path / "old", VALID_MEMBERS)
    fetch_crate("demo", "1.0.0", old_checksum, tmp_path / "cache", base_url=base_url)

    members = {**VALID_MEMBERS, "demo-1.0.0/src/lib.rs": b"// nouvelle archive\n"}
    base_url, checksum = make_crate(tmp_path / "new", members)
    root = fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    assert (root / "src" / "lib.rs").read_bytes() == b"// nouvelle archive\n"
    assert verified_checksum(root) == checksum


def test_cache_without_recorded_checksum_is_downloaded_again(tmp_path: Path) -> None:
    # Un dossier de sources sans checksum noté (cache d'avant cette règle, ou écrit à la main)
    # n'a rien de vérifiable : on le retélécharge.
    base_url, checksum = make_crate(tmp_path, VALID_MEMBERS)
    stale = tmp_path / "cache" / "demo-1.0.0"
    (stale / "src").mkdir(parents=True)
    (stale / "src" / "lib.rs").write_bytes(b"// modifie a la main\n")

    root = fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    assert (root / "src" / "lib.rs").read_bytes() == b""
    assert (root / "Cargo.toml").is_file()


def test_rejects_archive_with_wrong_checksum(tmp_path: Path) -> None:
    # Les octets reçus ne sont pas ceux qu'on a étiquetés : on refuse d'analyser autre chose.
    base_url, _ = make_crate(tmp_path, VALID_MEMBERS)

    with pytest.raises(SourceError, match="checksum"):
        fetch_crate("demo", "1.0.0", "0" * 64, tmp_path / "cache", base_url=base_url)

    assert not (tmp_path / "cache" / "demo-1.0.0").exists()


def test_rejects_archive_escaping_its_folder(tmp_path: Path) -> None:
    # Une archive est une donnée non fiable : un chemin `../` pourrait écrire hors du cache.
    members = {**VALID_MEMBERS, "demo-1.0.0/../../evil.txt": b"pwned"}
    base_url, checksum = make_crate(tmp_path, members)

    with pytest.raises(SourceError):
        fetch_crate("demo", "1.0.0", checksum, tmp_path / "cache", base_url=base_url)

    assert not (tmp_path / "evil.txt").exists()
    assert not (tmp_path / "cache" / "demo-1.0.0").exists()


def test_reports_download_failure(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="demo"):
        fetch_crate("demo", "1.0.0", "0" * 64, tmp_path / "cache", base_url=tmp_path.as_uri())
