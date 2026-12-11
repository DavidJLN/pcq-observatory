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
"""

import hashlib
import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pqcobs
from pqcobs.cbom import analyze, render_cbom
from pqcobs.detection import Detection
from pqcobs.fetch import CRATES_IO, fetch_crate
from pqcobs.knowledge import KnowledgeBase

from pqcobs_pipeline.crates_io import CrateRelease

# Fichiers du détecteur qui comptent pour l'empreinte : son code et sa base de connaissances.
_FINGERPRINTED = {".py", ".yaml"}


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


def detector_fingerprint() -> str:
    """Identité du détecteur installé : sa version et l'empreinte de ses fichiers.

    La version seule ne suffit pas : elle ne change qu'à la publication, alors que le code et
    la base de connaissances évoluent entre deux publications.
    """
    return f"{pqcobs.__version__}-{fingerprint(Path(pqcobs.__file__).parent)[:12]}"


def scan_release(
    release: CrateRelease,
    *,
    sources_dir: Path,
    output_dir: Path,
    kb: KnowledgeBase,
    detector: str,
    crates_url: str = CRATES_IO,
) -> ScanSummary:
    """Scanne `release` et écrit ses fichiers dans `output_dir` (remplacé s'il existe).

    Lève `pqcobs.fetch.SourceError` si les sources ne peuvent être obtenues ou vérifiées.
    """
    root = fetch_crate(
        release.name, release.version, release.checksum, sources_dir, base_url=crates_url
    )
    analysis = analyze(root, kb)
    cbom = render_cbom(analysis.package, analysis.libraries, analysis.detections, kb)
    rows = [_row(release, detection, kb) for detection in analysis.detections]
    summary = {
        "crate": release.name,
        "version": release.version,
        "checksum": release.checksum,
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
