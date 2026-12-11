"""Sources d'une crate publiée sur crates.io : téléchargement, vérification, extraction.

Sert à la mesure sur le corpus (phase 1) et au scan de crates.io par le pipeline (phase 2).

On télécharge l'archive `.crate` d'une version exacte et on vérifie que son SHA-256 est celui
attendu (le `checksum` d'une étiquette du corpus, ou celui de l'index de crates.io) : on
analyse ainsi exactement les octets voulus. Les sources sont extraites dans un cache
(`cache_dir/nom-version/`) : le réseau n'est nécessaire qu'au premier appel.

Une archive téléchargée est une donnée non fiable : on vérifie avant d'ouvrir, et on extrait
avec le filtre de sécurité de `tarfile`. On ne fait que *lire* ces sources : rien n'y est
jamais compilé ni exécuté (pas de `build.rs`).
"""

import hashlib
import io
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

# URL des archives : {base}/{crate}/{version}/download (API publique de crates.io).
CRATES_IO = "https://static.crates.io/crates"
# crates.io demande aux clients automatiques un User-Agent qui les identifie.
_USER_AGENT = "pqcobs"


class SourceError(RuntimeError):
    """Téléchargement, vérification ou extraction impossible. Le message nomme la crate."""


def fetch_crate(
    crate: str,
    version: str,
    checksum: str,
    cache_dir: Path,
    *,
    base_url: str = CRATES_IO,
) -> Path:
    """Renvoie le dossier des sources de `crate` `version`, en le téléchargeant au besoin."""
    root = cache_dir / f"{crate}-{version}"
    if root.is_dir():
        return root

    data = _download(f"{base_url}/{crate}/{version}/download", crate, version)

    # Vérifier *avant* d'ouvrir l'archive : on ne décompresse pas des octets inattendus.
    actual = hashlib.sha256(data).hexdigest()
    if actual != checksum:
        raise SourceError(f"{crate} {version} : checksum inattendu ({actual}, attendu {checksum})")

    cache_dir.mkdir(parents=True, exist_ok=True)
    # Extraction dans un dossier temporaire du cache, puis renommage : si l'extraction échoue
    # à mi-chemin, le cache ne garde pas un dossier incomplet qu'on prendrait pour bon.
    staging = Path(tempfile.mkdtemp(dir=cache_dir, prefix=".extract-"))
    try:
        _extract(data, staging, crate, version)
        extracted = staging / root.name
        if not extracted.is_dir():
            raise SourceError(f"{crate} {version} : l'archive ne contient pas {root.name}/")
        extracted.rename(root)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return root


def _download(url: str, crate: str, version: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except (urllib.error.URLError, OSError) as error:
        raise SourceError(f"{crate} {version} : téléchargement impossible ({error})") from None


def _extract(data: bytes, destination: Path, crate: str, version: str) -> None:
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            # `filter="data"` (Python ≥ 3.12) : refuse chemins absolus, `../`, liens qui
            # sortent du dossier, fichiers spéciaux. Sans lui, une archive malveillante pourrait
            # écrire n'importe où sur le disque.
            archive.extractall(destination, filter="data")
    except (tarfile.TarError, OSError) as error:
        raise SourceError(f"{crate} {version} : archive refusée ({error})") from None
