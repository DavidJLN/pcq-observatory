"""Sources des crates du corpus : téléchargement, vérification, extraction dans un cache.

Les sources ne sont pas commitées (poids, licences) : on les télécharge depuis crates.io, à la
version exacte de l'étiquette, et on vérifie que leur SHA-256 est celui de l'étiquette. On
analyse ainsi exactement les octets qui ont été lus pour étiqueter.

Le cache vit dans `data/corpus/` à la racine du dépôt (ignoré par git) : le réseau n'est
nécessaire qu'au premier passage.
"""

import hashlib
import io
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

# tests/support/ → tests/ → detector/ → racine du dépôt.
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "corpus"
# URL des archives : {base}/{crate}/{version}/download (API publique de crates.io).
CRATES_IO = "https://static.crates.io/crates"
# crates.io demande aux clients automatiques un User-Agent qui les identifie.
_USER_AGENT = "pqcobs-corpus"


class SourceError(RuntimeError):
    """Téléchargement, vérification ou extraction impossible. Le message nomme la crate."""


def fetch_crate(
    crate: str,
    version: str,
    checksum: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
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
        raise SourceError(
            f"{crate} {version} : checksum inattendu ({actual}, l'étiquette dit {checksum})"
        )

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
