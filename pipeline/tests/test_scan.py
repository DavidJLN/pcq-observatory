"""Scan d'une crate de la population : sources, analyse, fichiers de sortie.

Chaque crate est scannée une fois par version et par détecteur : le résultat est rangé sous
l'empreinte du détecteur, et n'est jamais réécrit. Les tests servent les archives `.crate`
par des URL `file://`, sans réseau.
"""

import json
import time
from pathlib import Path

import pytest
from pqcobs.fetch import SourceError
from pqcobs.knowledge import load_knowledge

from fakes import serve_crate, slow_analysis
from pqcobs_pipeline.crates_io import CrateRelease
from pqcobs_pipeline.scan import ScanTimeoutError, fingerprint, partition_key, scan_release


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_partition_key_names_the_crate_and_its_version() -> None:
    assert partition_key(CrateRelease("ring", "0.17.14", "0" * 64, 1)) == "ring@0.17.14"


def test_scan_writes_cbom_flat_detections_and_summary(tmp_path: Path) -> None:
    release = serve_crate(tmp_path / "server")
    output = tmp_path / "scans" / "demo@1.0.0"

    summary = scan_release(
        release,
        sources_dir=tmp_path / "sources",
        output_dir=output,
        kb=load_knowledge(),
        detector="0.0.1-abc",
        crates_url=(tmp_path / "server").as_uri(),
    )

    cbom = json.loads((output / "cbom.json").read_text(encoding="utf-8"))
    assert cbom["metadata"]["component"]["name"] == "demo"

    # Une ligne par détection, avec la crate et la classification : une table prête à charger
    # (DuckDB lit ce format directement), sans avoir à déplier le CBOM.
    rows = read_jsonl(output / "detections.jsonl")
    assert {
        "crate": "demo",
        "version": "1.0.0",
        "algorithm": "sha-256",
        "classification": "quantum-safe-symmetric",
        "level": "N2",
        "confidence": 1.0,
        "source": "sha2::Sha256",
        "location": "src/lib.rs",
        "line": 1,
    } in rows
    assert {row["level"] for row in rows} == {"N1", "N2"}

    assert json.loads((output / "scan.json").read_text(encoding="utf-8")) == {
        "crate": "demo",
        "version": "1.0.0",
        "checksum": release.checksum,
        "detector": "0.0.1-abc",
        "detections": len(rows),
    }
    assert summary.detections == len(rows)


def test_scan_output_is_reproducible(tmp_path: Path) -> None:
    # Ni horodatage ni ordre aléatoire : deux scans du même code donnent les mêmes octets.
    # La date d'un scan est connue par ailleurs (Dagster la retient pour chaque exécution).
    release = serve_crate(tmp_path / "server")
    outputs = [tmp_path / "first", tmp_path / "second"]
    for output in outputs:
        scan_release(
            release,
            sources_dir=tmp_path / "sources",
            output_dir=output,
            kb=load_knowledge(),
            detector="0.0.1-abc",
            crates_url=(tmp_path / "server").as_uri(),
        )

    for name in ("cbom.json", "detections.jsonl", "scan.json"):
        assert (outputs[0] / name).read_bytes() == (outputs[1] / name).read_bytes()


def test_failed_download_writes_nothing(tmp_path: Path) -> None:
    # Pas de résultat partiel qu'on prendrait pour un scan réussi : l'échec reste visible
    # (la partition échoue dans Dagster) et le scan pourra être relancé.
    release = CrateRelease("demo", "1.0.0", "0" * 64, 1)

    with pytest.raises(SourceError):
        scan_release(
            release,
            sources_dir=tmp_path / "sources",
            output_dir=tmp_path / "scans" / "demo@1.0.0",
            kb=load_knowledge(),
            detector="0.0.1-abc",
            crates_url=(tmp_path / "server").as_uri(),
        )

    assert not (tmp_path / "scans").exists()


def test_scan_that_runs_too_long_is_stopped_and_writes_nothing(tmp_path: Path) -> None:
    # Le premier passage sur crates.io a bloqué sur quelques crates (N2 en boucle, des Go de
    # mémoire) jusqu'à faire tomber la machine. Passé le délai, l'analyse est tuée et la
    # partition échoue, visible et relançable, au lieu d'occuper une place indéfiniment.
    release = serve_crate(tmp_path / "server")

    start = time.perf_counter()
    with pytest.raises(ScanTimeoutError, match="demo 1.0.0"):
        scan_release(
            release,
            sources_dir=tmp_path / "sources",
            output_dir=tmp_path / "scans" / "demo@1.0.0",
            kb=load_knowledge(),
            detector="0.0.1-abc",
            crates_url=(tmp_path / "server").as_uri(),
            timeout=1,
            analyzer=slow_analysis,
        )

    assert time.perf_counter() - start < 10
    assert not (tmp_path / "scans").exists()


def test_fingerprint_follows_code_and_knowledge_files(tmp_path: Path) -> None:
    # L'empreinte du détecteur change dès qu'un fichier de code ou de la base change, même
    # sans nouvelle version publiée : c'est ce qui décide de rescanner.
    package = tmp_path / "pqcobs"
    (package / "knowledge").mkdir(parents=True)
    (package / "source.py").write_text("x = 1\n")
    (package / "knowledge" / "crates.yaml").write_text("- name: rsa\n")
    (package / "__pycache__").mkdir()
    (package / "__pycache__" / "source.cpython-312.pyc").write_bytes(b"compiled")
    before = fingerprint(package)

    # Les fichiers compilés par Python ne comptent pas : ils varient d'une machine à l'autre.
    (package / "__pycache__" / "source.cpython-312.pyc").write_bytes(b"recompiled")
    assert fingerprint(package) == before

    (package / "knowledge" / "crates.yaml").write_text("- name: rsa\n- name: p256\n")
    assert fingerprint(package) != before
