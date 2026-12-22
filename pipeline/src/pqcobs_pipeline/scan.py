"""Scan d'une crate de la population : sources vérifiées, analyse N1 + N2, fichiers de sortie.

Pour chaque crate, trois fichiers dans `output_dir` :
- `cbom.json` : le CBOM CycloneDX, le livrable standard du projet ;
- `detections.jsonl` : les mêmes détections à plat, une par ligne (JSON Lines), avec la crate
  et la classification. C'est la donnée brute que l'entrepôt (phase 3) chargera, sans avoir à
  déplier le CBOM ;
- `scan.json` : le résumé du scan (quelle crate, quels octets, quel détecteur).

Pourquoi JSON Lines plutôt que Parquet : c'est la zone *brute* de l'entrepôt, qui garde un
format simple, lisible et sans dépendance ; DuckDB le lit directement, et la phase 3 le typera
et le convertira. Parquet (colonnes typées, compressées) aura sa place là, pas ici.

Les sorties sont reproductibles (ni horodatage ni ordre aléatoire) et ne sont écrites qu'une
fois le scan complet réussi : pas de résultat partiel pris pour bon.

L'analyse tourne dans un processus enfant, tué au-delà de `SCAN_TIMEOUT` : le premier passage
sur crates.io a montré qu'un cas imprévu du détecteur peut tourner sans fin en dévorant la
mémoire. Un processus à part est la seule façon sûre de l'arrêter : un délai dans le même
processus (`signal.alarm`) n'interrompt pas une boucle dans du code C (tree-sitter), et la
mémoire d'un processus tué revient entièrement au système.
"""

import hashlib
import json
import multiprocessing
import re
import shutil
import signal
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

import pqcobs
from pqcobs.cbom import Analysis, analyze, render_cbom
from pqcobs.detection import Detection
from pqcobs.fetch import CRATES_IO, fetch_crate, verified_checksum
from pqcobs.knowledge import KnowledgeBase

from pqcobs_pipeline.crates_io import CrateRelease

# Fichiers du détecteur qui comptent pour l'empreinte : son code et sa base de connaissances.
_FINGERPRINTED = {".py", ".yaml"}

# Délai maximal de l'analyse d'une crate, en secondes. La plus lente du premier passage
# (aws-sdk-s3, une crate géante) prend ~6 s : 60 s laissent une large marge, tout en coupant
# un emballement avant qu'il n'ait pris trop de mémoire.
SCAN_TIMEOUT = 60.0


class ScanTimeoutError(Exception):
    """L'analyse d'une crate a dépassé le délai : sans doute un cas que le détecteur gère mal."""


@dataclass(frozen=True)
class ScanSummary:
    """Ce que le scan d'une crate a produit, pour les métadonnées de Dagster."""

    detections: int
    algorithms: tuple[str, ...]


def partition_key(release: CrateRelease) -> str:
    """La clé de partition Dagster d'une crate : `nom@version` (ex. `ring@0.17.14`)."""
    return f"{release.name}@{release.version}"


def fingerprint(package: Path) -> str:
    """Empreinte SHA-256 des fichiers de code et de données d'un paquet Python.

    Le chemin relatif de chaque fichier entre dans le calcul, pas seulement son contenu : un
    fichier renommé change l'empreinte. Les fichiers compilés (`__pycache__`) sont ignorés.
    """
    digest = hashlib.sha256()
    for path in sorted(package.rglob("*")):
        if path.suffix in _FINGERPRINTED and "__pycache__" not in path.parts:
            digest.update(path.relative_to(package).as_posix().encode() + b"\0")
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def runtime_dependencies() -> list[str]:
    """Dépendances d'exécution du détecteur, avec leur version installée (`nom==version`), triées.

    La liste vient des métadonnées du paquet installé (ses `dependencies` du pyproject) : une
    dépendance ajoutée plus tard y entre d'elle-même. Les extras (`dev` : pytest, ruff) en sont
    exclus, car ils n'analysent rien.
    """
    dependencies = []
    for requirement in metadata.requires("pqcobs") or []:
        if "extra ==" in requirement:  # marqueur d'environnement d'un extra : `; extra == "dev"`
            continue
        # Une exigence s'écrit « nom[extras] contraintes ; marqueurs » (PEP 508) : le nom est
        # le premier mot. On le normalise (PEP 503) pour un ordre stable : `PyYAML` → `pyyaml`.
        name = re.split(r"[\s\[<>=!~;]", requirement, maxsplit=1)[0]
        normalized = re.sub(r"[-_.]+", "-", name).lower()
        dependencies.append(f"{normalized}=={metadata.version(name)}")
    return sorted(dependencies)


def detector_fingerprint() -> str:
    """Identité du détecteur installé : sa version, l'empreinte de ses fichiers et de ses
    dépendances d'exécution.

    La version seule ne suffit pas : elle ne change qu'à la publication, alors que le code et
    la base de connaissances évoluent entre deux publications. Les fichiers seuls non plus : N2
    délègue l'analyse syntaxique à tree-sitter et à la grammaire Rust, dont une nouvelle
    version peut lire autrement le même code. Leurs versions installées entrent donc dans
    l'empreinte : mettre à jour le venv fait rescanner, au lieu de mêler deux grammaires dans
    l'historique sous une même identité.
    """
    digest = hashlib.sha256()
    digest.update(fingerprint(Path(pqcobs.__file__).parent).encode() + b"\0")
    digest.update("\n".join(runtime_dependencies()).encode())
    return f"{pqcobs.__version__}-{digest.hexdigest()[:12]}"


def pending_releases(
    population: list[CrateRelease], scans_dir: Path, detector: str
) -> list[CrateRelease]:
    """Les crates de `population` sans scan réussi par `detector`, dans l'ordre de la population.

    C'est la définition de l'incrémental : un nouveau dump ne fait scanner que les nouvelles
    versions (et les nouvelles venues du top 2 000), un nouveau détecteur toute la population,
    et une crate sortie de la population n'est plus scannée.

    Les fichiers font foi, pas l'historique de Dagster : ni l'option « missing » de
    l'interface (qui ignore le changement de détecteur), ni « stale » (qui marque tout comme
    périmé dès que `population` est recalculée) ne donnent ce comportement.
    `scan.json` est écrit avec les autres fichiers, dans un dossier renommé une fois le scan
    réussi : sa présence suffit.
    """
    return [
        release
        for release in population
        if not (scans_dir / detector / partition_key(release) / "scan.json").is_file()
    ]


def scan_release(
    release: CrateRelease,
    *,
    sources_dir: Path,
    output_dir: Path,
    kb: KnowledgeBase,
    detector: str,
    crates_url: str = CRATES_IO,
    timeout: float = SCAN_TIMEOUT,
    analyzer: Callable[[Path, KnowledgeBase], Analysis] = analyze,
) -> ScanSummary:
    """Scanne `release` et écrit ses fichiers dans `output_dir` (remplacé s'il existe).

    Lève `pqcobs.fetch.SourceError` si les sources ne peuvent être obtenues ou vérifiées, et
    `ScanTimeoutError` si l'analyse dépasse `timeout` secondes. `analyzer` ne sert qu'aux
    tests, pour simuler une analyse trop lente.
    """
    root = fetch_crate(
        release.name, release.version, release.checksum, sources_dir, base_url=crates_url
    )
    analysis = _analyze_with_timeout(release, root, kb, timeout, analyzer)
    cbom = render_cbom(analysis.package, analysis.libraries, analysis.detections, kb)
    rows = [_row(release, detection, kb) for detection in analysis.detections]
    summary = {
        "crate": release.name,
        "version": release.version,
        # Le SHA-256 calculé au téléchargement des sources analysées, pas `release.checksum`
        # recopié : l'entrepôt les compare (assert_scans_match_population_checksums).
        "checksum": verified_checksum(root),
        "detector": detector,
        "detections": len(rows),
    }

    # Écriture dans un dossier voisin, renommé à la fin : `output_dir` n'existe jamais à moitié.
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=output_dir.parent, prefix=".scan-"))
    try:
        _write_json(staging / "cbom.json", cbom)
        (staging / "detections.jsonl").write_text(
            "".join(_json_line(row) for row in rows), encoding="utf-8"
        )
        _write_json(staging / "scan.json", summary)
        if output_dir.exists():
            shutil.rmtree(output_dir)
        staging.rename(output_dir)
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    return ScanSummary(
        detections=len(rows),
        algorithms=tuple(sorted({d.algorithm for d in analysis.detections})),
    )


def _analyze_with_timeout(
    release: CrateRelease,
    root: Path,
    kb: KnowledgeBase,
    timeout: float,
    analyzer: Callable[[Path, KnowledgeBase], Analysis],
) -> Analysis:
    """`analyzer(root, kb)` dans un processus enfant, tué s'il dépasse `timeout` secondes.

    Contexte `spawn` : l'enfant démarre un interpréteur neuf (~0,2 s), au lieu de copier le
    processus parent (`fork`), ce qui est risqué quand le parent a des threads, comme Dagster.
    Arguments et résultat traversent la frontière par `pickle` ; une exception levée dans
    l'enfant est relevée ici, telle quelle.

    `initializer` rend à SIGTERM son effet par défaut (arrêt immédiat) dans l'enfant. C'est le
    signal qu'envoie `pool.terminate()`, et l'enfant hérite du parent le réglage « ignoré » :
    il survivrait alors au délai, et `terminate()` l'attendrait sans fin.
    """
    with multiprocessing.get_context("spawn").Pool(
        processes=1, initializer=signal.signal, initargs=(signal.SIGTERM, signal.SIG_DFL)
    ) as pool:
        pending = pool.apply_async(analyzer, (root, kb))
        try:
            return pending.get(timeout)
        except multiprocessing.TimeoutError:
            # La sortie du bloc `with` appelle `pool.terminate()` : l'enfant est tué.
            raise ScanTimeoutError(
                f"{release.name} {release.version} : analyse interrompue après {timeout:g} s"
            ) from None


def _row(release: CrateRelease, detection: Detection, kb: KnowledgeBase) -> dict[str, Any]:
    return {
        "crate": release.name,
        "version": release.version,
        "algorithm": detection.algorithm,
        "classification": kb.algorithms[detection.algorithm].classification.value,
        "level": detection.level.value,
        "confidence": detection.confidence,
        "source": detection.source,
        "location": detection.location,
        "line": detection.line,
    }


def _json_line(row: dict[str, Any]) -> str:
    # `ensure_ascii=False` : les caractères non ASCII sont écrits tels quels (UTF-8).
    return json.dumps(row, ensure_ascii=False) + "\n"


def _write_json(path: Path, document: dict[str, Any]) -> None:
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
