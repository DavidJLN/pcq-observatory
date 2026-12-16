"""Le pipeline Dagster, de bout en bout : dump → population → scan d'une partition.

Un *asset* Dagster est une donnée produite par une fonction Python (un fichier, une table, une
valeur). `materialize` produit des assets sans serveur : c'est la façon de les tester.

Le scan est *partitionné* : une partition par crate, de clé `nom@version`. Dagster suit l'état
de chaque partition séparément (produite, manquante, en échec, périmée), ce qui permet de ne
scanner que ce qui manque, et de relancer une crate seule. Ces partitions sont *dynamiques* :
leur liste n'est pas connue à l'avance, c'est l'asset `population` qui l'alimente.
"""

import json
from pathlib import Path

import pytest
from dagster import DagsterInstance, FilesystemIOManager, materialize
from pqcobs.fetch import SourceError

import pqcobs_pipeline.definitions as definitions
from fakes import TIMESTAMP, serve_crate, single_crate_dump
from pqcobs_pipeline.definitions import (
    DETECTOR,
    SCAN_RETRIES,
    CratesIo,
    DataDirectory,
    crate_releases,
    crate_scan,
    crates_io_dump,
    dashboard_data,
    defs,
    knowledge_base,
    population,
    refresh_population_job,
    warehouse_models,
)
from pqcobs_pipeline.scan import ScanTimeoutError

ASSETS = [crates_io_dump, population, crate_scan, knowledge_base]


def resources(tmp_path: Path) -> dict:
    # Les ressources portent ce qui change entre les tests et la production : les URL de
    # crates.io (ici des `file://`) et les dossiers de données. Le gestionnaire d'E/S
    # (`io_manager`) range sur disque la valeur de chaque asset, pour qu'une exécution
    # suivante la retrouve : c'est ainsi que la partition lit la population.
    return {
        "crates_io": CratesIo(
            dump_url=(tmp_path / "db-dump.tar.gz").as_uri(),
            crates_url=(tmp_path / "server").as_uri(),
        ),
        "data_directory": DataDirectory(path=str(tmp_path / "data")),
        "io_manager": FilesystemIOManager(base_dir=str(tmp_path / "storage")),
    }


def test_definitions_expose_the_assets() -> None:
    # `defs` est l'objet que lit `dagster dev` (voir `[tool.dagster]` dans pyproject.toml).
    # Si un asset n'y est pas déclaré, il n'apparaît pas dans l'interface et ne s'exécute pas.
    # Les modèles de l'entrepôt s'y ajoutent, un asset par modèle dbt (voir test_warehouse).
    # L'export du tableau de bord suit l'entrepôt (voir test_warehouse).
    expected = {a.key for a in ASSETS} | set(warehouse_models.keys) | {dashboard_data.key}
    assert defs.resolve_asset_graph().get_all_asset_keys() == expected


def test_scan_is_versioned_by_the_detector_fingerprint() -> None:
    # `code_version` : Dagster compare la version du code qui a produit chaque partition à
    # la version actuelle, et signale comme périmées celles d'un autre détecteur.
    assert crate_scan.code_versions_by_key[crate_scan.key] == DETECTOR


def test_population_then_scan_of_one_partition(tmp_path: Path) -> None:
    release = serve_crate(tmp_path / "server")
    single_crate_dump(tmp_path / "db-dump.tar.gz", release)
    instance = DagsterInstance.ephemeral()  # instance Dagster en mémoire, le temps du test

    # 1. La population : un instantané daté, et une partition par crate.
    first = materialize(
        ASSETS,
        selection=[crates_io_dump, population],
        instance=instance,
        resources=resources(tmp_path),
    )
    assert first.success
    snapshot = tmp_path / "data" / "populations" / "2026-12-11.jsonl"
    assert json.loads(snapshot.read_text(encoding="utf-8"))["dump"] == TIMESTAMP
    assert instance.get_dynamic_partitions(crate_releases.name) == ["demo@1.0.0"]

    # 2. Le scan d'une partition, dans une autre exécution : la population est relue depuis
    # le stockage, les sources téléchargées et vérifiées, les fichiers écrits sous
    # l'empreinte du détecteur.
    second = materialize(
        ASSETS,
        selection=[crate_scan],
        partition_key="demo@1.0.0",
        instance=instance,
        resources=resources(tmp_path),
    )
    assert second.success
    output = tmp_path / "data" / "scans" / DETECTOR / "demo@1.0.0"
    assert sorted(p.name for p in output.iterdir()) == [
        "cbom.json",
        "detections.jsonl",
        "scan.json",
    ]
    (materialization,) = second.asset_materializations_for_node("crate_scan")
    assert "sha-256" in materialization.metadata["algorithms"].value


# --- Relance des échecs de téléchargement ----------------------------------------------------
# Le premier passage a perdu une partition sur un délai réseau (bytecount). Une erreur de
# sources (`SourceError`) peut venir d'un transfert raté : la partition est relancée. Une
# analyse trop longue ou une erreur du détecteur se reproduiraient à l'identique : pas de
# relance.


def scan_partition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attempts: list[str],
    fails_with: list[Exception],
) -> bool:
    """Scanne `demo@1.0.0` ; les `len(fails_with)` premiers essais lèvent ces erreurs."""
    release = serve_crate(tmp_path / "server")
    single_crate_dump(tmp_path / "db-dump.tar.gz", release)
    instance = DagsterInstance.ephemeral()
    materialize(
        ASSETS,
        selection=[crates_io_dump, population],
        instance=instance,
        resources=resources(tmp_path),
    )

    real_scan = definitions.scan_release

    def flaky_scan(*args, **kwargs):
        attempts.append("essai")
        if len(attempts) <= len(fails_with):
            raise fails_with[len(attempts) - 1]
        return real_scan(*args, **kwargs)

    monkeypatch.setattr(definitions, "scan_release", flaky_scan)
    monkeypatch.setattr(definitions, "RETRY_DELAY", 0)  # pas d'attente dans les tests
    result = materialize(
        ASSETS,
        selection=[crate_scan],
        partition_key="demo@1.0.0",
        instance=instance,
        resources=resources(tmp_path),
        raise_on_error=False,
    )
    return result.success


def test_failed_download_is_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[str] = []
    timeout = SourceError("demo 1.0.0 : téléchargement impossible (timed out)")

    assert scan_partition(tmp_path, monkeypatch, attempts, [timeout])
    assert len(attempts) == 2


def test_download_retries_are_limited(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[str] = []
    down = SourceError("demo 1.0.0 : téléchargement impossible (503)")

    assert not scan_partition(tmp_path, monkeypatch, attempts, [down] * 10)
    assert len(attempts) == 1 + SCAN_RETRIES


def test_analysis_timeout_is_not_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[str] = []
    too_long = ScanTimeoutError("demo 1.0.0 : analyse interrompue après 60 s")

    assert not scan_partition(tmp_path, monkeypatch, attempts, [too_long])
    assert len(attempts) == 1


# --- Incrémental, visible dans l'interface ----------------------------------------------------


def test_population_reports_what_remains_to_scan(tmp_path: Path) -> None:
    # Chaque calcul de la population annonce combien de crates restent à scanner avec le
    # détecteur courant : c'est le chiffre à regarder après un nouveau dump.
    release = serve_crate(tmp_path / "server")
    single_crate_dump(tmp_path / "db-dump.tar.gz", release)
    instance = DagsterInstance.ephemeral()

    def pending_after_population() -> int:
        result = materialize(
            ASSETS,
            selection=[crates_io_dump, population],
            instance=instance,
            resources=resources(tmp_path),
        )
        (materialization,) = result.asset_materializations_for_node("population")
        return materialization.metadata["pending"].value

    assert pending_after_population() == 1

    materialize(
        ASSETS,
        selection=[crate_scan],
        partition_key="demo@1.0.0",
        instance=instance,
        resources=resources(tmp_path),
    )
    assert pending_after_population() == 0


# --- Base de connaissances, exportée pour l'entrepôt ------------------------------------------


def test_knowledge_base_is_exported_under_the_detector_fingerprint(tmp_path: Path) -> None:
    result = materialize(ASSETS, selection=[knowledge_base], resources=resources(tmp_path))

    assert result.success
    export = tmp_path / "data" / "knowledge" / DETECTOR / "algorithms.jsonl"
    rows = [json.loads(line) for line in export.read_text(encoding="utf-8").splitlines()]
    assert {row["detector"] for row in rows} == {DETECTOR}
    (materialization,) = result.asset_materializations_for_node("knowledge_base")
    assert materialization.metadata["algorithms"].value == len(rows)


def test_knowledge_base_is_versioned_by_the_detector_fingerprint() -> None:
    # Comme le scan : un nouveau détecteur (code ou base modifiés) rend l'export périmé.
    assert knowledge_base.code_versions_by_key[knowledge_base.key] == DETECTOR


def test_weekly_refresh_also_exports_the_knowledge_base() -> None:
    # Le rafraîchissement hebdomadaire tient l'export à jour : après un changement de
    # détecteur, l'entrepôt trouve la base qui va avec les nouveaux scans.
    selected = refresh_population_job.selection.resolve(defs.resolve_asset_graph())
    assert knowledge_base.key in selected
