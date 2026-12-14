"""Chiffres d'un passage que l'entrepôt ne contient pas (constats S4 et S5 de l'audit).

Les chiffres publiés d'un passage doivent pouvoir être refaits par une commande versionnée.
La plupart viennent de l'entrepôt (`warehouse/analyses/`). Deux n'y sont pas :
- les **durées** des scans, que seul l'historique de Dagster connaît ;
- les **dépendances absentes de la base de connaissances**, que les scans ne gardent pas
  (N1 ne note que les dépendances connues de la base).
Ce module les recalcule ; ses parties pures sont testées ici, sans Dagster ni réseau.
"""

from collections import Counter
from pathlib import Path

import pytest
from pqcobs.knowledge import load_knowledge

from pqcobs_pipeline.pass_report import ScanRun, summarize_durations, unknown_dependencies


def run(partition: str, start: float, seconds: float) -> ScanRun:
    return ScanRun(partition, start, start + seconds)


def test_summarizes_scan_durations() -> None:
    # 20 scans d'une seconde et un très lent : la médiane et le 95ᵉ centile n'en sont pas
    # déplacés, le pire cas le nomme. Le centile est celui du « rang le plus proche » : la
    # valeur de rang ⌊0,95 × n⌋ dans la liste triée, une durée réellement observée.
    runs = [run(f"c{i}@1.0.0", start=10.0 * i, seconds=1.0) for i in range(20)]
    runs.append(run("k8s-openapi@0.29.0", start=5.0, seconds=19.5))

    summary = summarize_durations(runs)

    assert summary.scans == 21
    assert summary.median_seconds == 1.0
    assert summary.p95_seconds == 1.0
    assert (summary.slowest, summary.slowest_seconds) == ("k8s-openapi@0.29.0", 19.5)
    # Durée totale, du premier départ à la dernière fin : les scans se chevauchent (plusieurs
    # en parallèle), la somme des durées ne dirait pas combien de temps le passage a pris.
    assert summary.wall_minutes == pytest.approx((190.0 + 1.0) / 60)


def test_summary_of_no_scan_is_refused() -> None:
    with pytest.raises(ValueError, match="aucun scan"):
        summarize_durations([])


def write_manifest(directory: Path, body: str) -> Path:
    directory.mkdir(parents=True)
    path = directory / "Cargo.toml"
    path.write_text(f'[package]\nname = "{directory.name}"\nversion = "1.0.0"\n\n{body}')
    return path


def test_counts_dependencies_absent_from_the_knowledge_base(tmp_path: Path) -> None:
    # Pour repérer les candidates à ajouter à la base : les dépendances compilées par défaut
    # (mêmes règles que N1) qu'elle ne connaît pas, en nombre de crates qui en dépendent.
    manifests = [
        write_manifest(tmp_path / "a", '[dependencies]\nkeccak = "0.1"\nsha2 = "0.11"\n'),
        write_manifest(tmp_path / "b", '[dependencies]\nkeccak = "0.1"\nserde = "1"\n'),
        write_manifest(
            tmp_path / "c",
            '[dependencies]\nsha1-smol = { version = "1", optional = true }\n'
            '[dev-dependencies]\nkeccak = "0.1"\n',
        ),
    ]

    counts = unknown_dependencies(manifests, load_knowledge())

    # `sha2` est dans la base ; `sha1-smol` est optionnelle et non activée ; la dépendance de
    # développement ne compte pas.
    assert counts == Counter({"keccak": 2, "serde": 1})
