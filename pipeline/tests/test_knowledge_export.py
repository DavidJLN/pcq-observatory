"""Export de la base de connaissances pour l'entrepôt.

La base vit en YAML dans le détecteur ; DuckDB ne lit pas le YAML. Le pipeline l'exporte donc
en JSON Lines, rangée sous l'empreinte du détecteur comme les scans : chaque version de la base
reste consultable, et un scan se relie à la classification qui avait cours quand il a tourné.
"""

import json
from pathlib import Path

from pqcobs.knowledge import load_knowledge

from pqcobs_pipeline.knowledge_export import write_algorithms


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_one_line_per_algorithm_of_the_catalogue(tmp_path: Path) -> None:
    kb = load_knowledge()
    path = tmp_path / "algorithms.jsonl"

    write_algorithms(kb, path, detector="0.0.1-abc")

    rows = read_jsonl(path)
    assert [row["id"] for row in rows] == sorted(kb.algorithms)


def test_each_line_carries_the_classification_and_the_detector(tmp_path: Path) -> None:
    path = tmp_path / "algorithms.jsonl"

    write_algorithms(load_knowledge(), path, detector="0.0.1-abc")

    rows = {row["id"]: row for row in read_jsonl(path)}
    assert rows["rsa-signature"] == {
        "detector": "0.0.1-abc",
        "id": "rsa-signature",
        "name": "RSA (signature)",
        "family": "RSA",
        "primitive": "signature",
        "classification": "quantum-vulnerable",
        "standard": "FIPS 186-5",
        "components": [],
    }


def test_hybrids_keep_their_components(tmp_path: Path) -> None:
    # Les composantes d'un hybride (x25519 + ml-kem) permettront de regrouper des hybrides de
    # constructions différentes (TLS, SSH) : elles sont exportées telles quelles.
    path = tmp_path / "algorithms.jsonl"

    write_algorithms(load_knowledge(), path, detector="0.0.1-abc")

    hybrids = [row for row in read_jsonl(path) if row["classification"] == "hybrid"]
    assert hybrids
    assert all(row["components"] for row in hybrids)


def test_export_is_reproducible(tmp_path: Path) -> None:
    # Même base, mêmes octets : réécrire l'export ne change rien, et git ou une comparaison de
    # fichiers ne voient aucune différence parasite.
    kb = load_knowledge()
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"

    write_algorithms(kb, first, detector="0.0.1-abc")
    write_algorithms(kb, second, detector="0.0.1-abc")

    assert first.read_bytes() == second.read_bytes()


def test_parent_folders_are_created(tmp_path: Path) -> None:
    path = tmp_path / "knowledge" / "0.0.1-abc" / "algorithms.jsonl"

    write_algorithms(load_knowledge(), path, detector="0.0.1-abc")

    assert path.is_file()
