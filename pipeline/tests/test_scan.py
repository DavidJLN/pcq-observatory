"""Scan d'une crate de la population : sources, analyse, fichiers de sortie.

Chaque crate est scannée une fois par version et par détecteur : le résultat est rangé sous
l'empreinte du détecteur, et n'est jamais réécrit. Les tests servent les archives `.crate`
par des URL `file://`, sans réseau.
"""

import json
import multiprocessing
import signal
import threading
import time
from importlib.metadata import version
from pathlib import Path

import pytest
from pqcobs.fetch import SourceError
from pqcobs.knowledge import load_knowledge

from fakes import serve_crate, slow_analysis
from pqcobs_pipeline import scan
from pqcobs_pipeline.crates_io import CrateRelease
from pqcobs_pipeline.scan import (
    ScanTimeoutError,
    detector_fingerprint,
    fingerprint,
    partition_key,
    pending_releases,
    runtime_dependencies,
    scan_release,
)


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


def test_summary_records_the_checksum_verified_at_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `scan.json` publie le SHA-256 noté au téléchargement, pas celui de la population recopié :
    # sinon le test dbt qui les compare (assert_scans_match_population_checksums) comparerait
    # la population à elle-même et ne pourrait jamais échouer (constat F2 de l'audit).
    release = serve_crate(tmp_path / "server")
    monkeypatch.setattr(scan, "verified_checksum", lambda root: "f" * 64)

    scan_release(
        release,
        sources_dir=tmp_path / "sources",
        output_dir=tmp_path / "out",
        kb=load_knowledge(),
        detector="0.0.1-abc",
        crates_url=(tmp_path / "server").as_uri(),
    )

    summary = json.loads((tmp_path / "out" / "scan.json").read_text(encoding="utf-8"))
    assert summary["checksum"] == "f" * 64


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


def test_scan_is_stopped_even_when_the_parent_ignores_sigterm(tmp_path: Path) -> None:
    # SIGTERM demande à un processus de s'arrêter, et peut être ignoré ; un enfant hérite de ce
    # réglage. Or Dagster traite SIGTERM comme SIGINT, que le shell fait ignorer aux commandes
    # lancées en arrière-plan dans un script (`dagster dev &`) : l'analyse trop longue ne
    # s'arrêtait alors plus, et le scan l'attendait sans fin.
    release = serve_crate(tmp_path / "server")
    errors: list[Exception] = []

    def run_scan() -> None:
        try:
            scan_release(
                release,
                sources_dir=tmp_path / "sources",
                output_dir=tmp_path / "scans" / "demo@1.0.0",
                kb=load_knowledge(),
                detector="0.0.1-abc",
                crates_url=(tmp_path / "server").as_uri(),
                timeout=2,
                analyzer=slow_analysis,
            )
        except Exception as error:
            errors.append(error)

    # Dans un thread, pour qu'une régression fasse échouer le test au lieu de le figer.
    thread = threading.Thread(target=run_scan, daemon=True)
    previous = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    try:
        thread.start()
        thread.join(timeout=10)
        stopped = not thread.is_alive()
    finally:
        signal.signal(signal.SIGTERM, previous)
        for child in multiprocessing.active_children():
            child.kill()  # SIGKILL, impossible à ignorer : aucun enfant ne survit au test

    assert stopped, "l'analyse trop longue n'a pas été tuée"
    assert [type(error) for error in errors] == [ScanTimeoutError]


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


def test_runtime_dependencies_are_the_installed_versions_of_the_detector_dependencies() -> None:
    # Le résultat de N2 dépend aussi de tree-sitter et de la grammaire Rust (constats J11/F3 de
    # l'audit) : une nouvelle grammaire peut analyser autrement le même code. Leurs versions
    # *installées* font donc partie de l'identité du détecteur. Les outils de développement
    # (extra `dev` : pytest, ruff) n'analysent rien et n'en font pas partie.
    dependencies = runtime_dependencies()

    assert f"tree-sitter=={version('tree-sitter')}" in dependencies
    assert f"tree-sitter-rust=={version('tree-sitter-rust')}" in dependencies
    assert not any(dependency.startswith("pytest==") for dependency in dependencies)
    assert dependencies == sorted(dependencies)


def test_detector_fingerprint_follows_dependency_versions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Mettre à jour le venv change l'empreinte, donc fait rescanner : l'historique ne mêle
    # jamais deux grammaires sous la même identité de détecteur.
    before = detector_fingerprint()
    monkeypatch.setattr(
        scan, "runtime_dependencies", lambda: ["pyyaml==6.0.2", "tree-sitter-rust==9.9.9"]
    )

    after = detector_fingerprint()

    assert after != before
    assert after.split("-")[0] == before.split("-")[0]  # même version publiée du détecteur


# --- Incrémental : ce qui reste à scanner -----------------------------------------------------
# Les fichiers de résultats font foi : le dossier d'une crate n'existe qu'une fois son scan
# complet réussi (renommage final). Ce qui reste à faire ne dépend donc pas de l'historique de
# Dagster, et se recalcule à l'identique sur une autre machine.


def done(scans_dir: Path, detector: str, release: CrateRelease) -> None:
    """Simule le résultat d'un scan réussi de `release` par `detector`."""
    output = scans_dir / detector / partition_key(release)
    output.mkdir(parents=True)
    (output / "scan.json").write_text("{}")


RING = CrateRelease("ring", "0.17.14", "a" * 64, 10)
RING_NEXT = CrateRelease("ring", "0.17.15", "b" * 64, 10)
SHA2 = CrateRelease("sha2", "0.11.3", "c" * 64, 9)


def test_new_version_of_a_crate_is_pending(tmp_path: Path) -> None:
    # Nouveau dump : ring est passé de 0.17.14 à 0.17.15, sha2 n'a pas bougé. Seule la
    # nouvelle version reste à scanner.
    done(tmp_path, "0.0.1-abc", RING)
    done(tmp_path, "0.0.1-abc", SHA2)

    assert pending_releases([RING_NEXT, SHA2], tmp_path, "0.0.1-abc") == [RING_NEXT]


def test_new_detector_rescans_the_whole_population(tmp_path: Path) -> None:
    # Un détecteur modifié (autre empreinte) écrit dans un autre dossier : tout est à refaire.
    done(tmp_path, "0.0.1-abc", RING)
    done(tmp_path, "0.0.1-abc", SHA2)

    assert pending_releases([RING, SHA2], tmp_path, "0.0.1-def") == [RING, SHA2]


def test_crate_out_of_the_population_is_not_pending(tmp_path: Path) -> None:
    # Seule la population du dump compte : une crate sortie du top 2 000 n'est plus scannée,
    # même par un nouveau détecteur. Ses anciens résultats restent sur le disque.
    done(tmp_path, "0.0.1-abc", RING)

    assert pending_releases([SHA2], tmp_path, "0.0.1-def") == [SHA2]


def test_unfinished_output_is_pending(tmp_path: Path) -> None:
    # Un dossier sans `scan.json` (écrit en dernier) n'est pas un scan réussi.
    (tmp_path / "0.0.1-abc" / partition_key(RING)).mkdir(parents=True)

    assert pending_releases([RING], tmp_path, "0.0.1-abc") == [RING]
