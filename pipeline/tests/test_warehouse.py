"""L'entrepôt dbt, branché au pipeline Dagster (`dagster-dbt`).

`dagster-dbt` lit le *manifeste* du projet dbt (`target/manifest.json`, la description de
ses modèles, sources et tests, produite par `dbt parse`) et en fait des assets Dagster : un
par modèle, et un *asset check* (contrôle de qualité attaché à un asset) par test dbt. Les
sources dbt, elles, sont reliées aux assets du pipeline qui écrivent les fichiers lus : le
graphe Dagster va ainsi, sans trou, du dump de crates.io à l'indicateur.
"""

import json
import os
import re
from pathlib import Path

import duckdb
import pytest
from dagster import AssetKey, DagsterInstance, FilesystemIOManager, materialize

import pqcobs_pipeline.definitions as definitions
from fakes import serve_crate, single_crate_dump
from pqcobs_pipeline.dashboard_export import QUERIES_DIR
from pqcobs_pipeline.definitions import (
    CratesIo,
    DashboardDirectory,
    DataDirectory,
    crate_scan,
    crates_io_dump,
    dashboard_data,
    defs,
    knowledge_base,
    population,
    warehouse_job,
    warehouse_models,
    warehouse_resource,
)
from pqcobs_pipeline.warehouse import latest_input_time, manifest_is_stale

PIPELINE = [crates_io_dump, population, crate_scan, knowledge_base]


# --- Fraîcheur du manifeste -------------------------------------------------------------------
# Un manifeste plus ancien qu'un modèle ou qu'un test ferait exécuter à Dagster une autre
# version du projet que celle du dépôt (test renommé introuvable, modèle absent du graphe).


@pytest.mark.parametrize(
    "newest",
    [
        "populations/2026-12-11.jsonl",
        "scans/0.0.1-abc/demo@1.0.0/scan.json",
        "knowledge/0.0.1-abc/algorithms.jsonl",
    ],
)
def test_latest_input_is_the_newest_file_the_warehouse_reads(tmp_path: Path, newest: str) -> None:
    # Ce que lit le sensor de l'entrepôt pour savoir si les données ont changé.
    for name in [
        "populations/2026-12-11.jsonl",
        "scans/0.0.1-abc/demo@1.0.0/scan.json",
        "scans/0.0.1-abc/other@1.0.0/scan.json",
        "knowledge/0.0.1-abc/algorithms.jsonl",
        "warehouse.duckdb",  # une sortie, pas une entrée
    ]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
        seconds = {newest: 2_000, "warehouse.duckdb": 9_000}.get(name, 1_000)
        os.utime(path, (seconds, seconds))

    assert latest_input_time(tmp_path) == 2_000


def test_no_input_before_the_first_dump(tmp_path: Path) -> None:
    assert latest_input_time(tmp_path) is None


def dbt_project(root: Path) -> Path:
    """Un mini-projet dbt et son manifeste, écrit après les fichiers du projet."""
    for name in ["dbt_project.yml", "models/fct.sql", "models/_fct.yml", "tests/assert.sql"]:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("", encoding="utf-8")
        os.utime(root / name, (1_000, 1_000))
    manifest = root / "target" / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text("{}", encoding="utf-8")
    os.utime(manifest, (2_000, 2_000))
    return manifest


def test_a_missing_manifest_is_stale(tmp_path: Path) -> None:
    manifest = dbt_project(tmp_path)
    manifest.unlink()
    assert manifest_is_stale(tmp_path, manifest)


def test_a_manifest_newer_than_the_project_is_fresh(tmp_path: Path) -> None:
    assert not manifest_is_stale(tmp_path, dbt_project(tmp_path))


@pytest.mark.parametrize("edited", ["dbt_project.yml", "models/_fct.yml", "tests/assert.sql"])
def test_editing_the_project_makes_the_manifest_stale(tmp_path: Path, edited: str) -> None:
    manifest = dbt_project(tmp_path)
    os.utime(tmp_path / edited, (3_000, 3_000))
    assert manifest_is_stale(tmp_path, manifest)


def test_dbt_outputs_do_not_make_the_manifest_stale(tmp_path: Path) -> None:
    # target/ (artefacts de dbt, dont le manifeste) et logs/ changent à chaque exécution.
    manifest = dbt_project(tmp_path)
    for name in ["target/run_results.json", "logs/dbt.log"]:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("", encoding="utf-8")
        os.utime(tmp_path / name, (3_000, 3_000))
    assert not manifest_is_stale(tmp_path, manifest)


# --- Le graphe --------------------------------------------------------------------------------


def test_every_dbt_model_is_an_asset() -> None:
    keys = defs.resolve_asset_graph().get_all_asset_keys()
    for model in ["stg_populations", "fct_crate_status", "fct_status_transitions"]:
        assert AssetKey(model) in keys


def test_dbt_sources_are_the_pipeline_assets() -> None:
    # Sans ce lien, Dagster verrait les sources dbt comme des assets externes, sans
    # producteur : on ne saurait pas quel scan ou quel dump est derrière un indicateur.
    graph = defs.resolve_asset_graph()

    def parents(model: str) -> set[AssetKey]:
        return set(graph.get(AssetKey(model)).parent_keys)

    assert parents("stg_populations") == {population.key}
    assert parents("stg_scans") == {crate_scan.key}
    assert parents("stg_detections") == {crate_scan.key}
    assert parents("stg_algorithms") == {knowledge_base.key}


def test_dbt_tests_are_asset_checks() -> None:
    # Les tests de données de dbt apparaissent dans l'interface, attachés à leur modèle :
    # un indicateur dont un contrôle échoue se voit à côté de lui.
    checked = {check.asset_key for check in warehouse_models.check_specs}
    assert AssetKey("fct_status_transitions") in checked
    assert AssetKey("fct_crate_status") in checked


def test_singular_dbt_tests_are_checks_of_the_model_they_protect() -> None:
    # Un test singulier qui lit plusieurs modèles n'est rattaché à aucun par défaut : Dagster
    # n'en garderait qu'une observation, et son échec ne se verrait pas à côté du modèle.
    # Chacun désigne donc le sien (`meta.dagster.ref` dans le fichier du test).
    checks = {(check.name, check.asset_key) for check in warehouse_models.check_specs}
    expected = {
        "assert_crate_status_keeps_every_detection": "fct_crate_status",
        "assert_detections_match_knowledge_base": "stg_detections",
        "assert_every_scan_detector_has_its_knowledge_base": "stg_algorithms",
        "assert_scan_detection_counts_match": "stg_detections",
        "assert_scans_match_population_checksums": "stg_scans",
        "assert_status_transitions_cover_both_dumps": "fct_status_transitions",
    }
    for test, model in expected.items():
        assert (test, AssetKey(model)) in checks


def test_warehouse_job_also_exports_the_dashboard_data() -> None:
    selected = warehouse_job.selection.resolve(defs.resolve_asset_graph())
    # Après chaque reconstruction, il n'y a plus qu'à relire et commiter ces données.
    assert selected == set(warehouse_models.keys) | {dashboard_data.key}


def test_the_dashboard_export_follows_the_models_it_reads() -> None:
    # Ses parents sont les tables que lisent les requêtes (dashboard_queries/) : un échec de
    # leurs tests dbt arrête le build avant l'export, et Dagster sait de quoi dépend chaque
    # fichier publié.
    #
    # Les tables sont relues dans les requêtes elles-mêmes : une requête qui se met à lire une
    # nouvelle table sans que l'asset la déclare fait échouer ce test.
    tables: set[str] = set()
    for query in QUERIES_DIR.glob("*.sql"):
        sql = re.sub(r"--[^\n]*", "", query.read_text(encoding="utf-8"))  # sans commentaires
        ctes = set(re.findall(r"(\w+)\s+as\s*\(", sql, flags=re.IGNORECASE))
        read = set(re.findall(r"\b(?:from|join)\s+(\w+)", sql, flags=re.IGNORECASE))
        tables |= read - ctes
    assert "fct_crate_status" in tables  # garde-fou : l'analyse des requêtes marche

    graph = defs.resolve_asset_graph()
    parents = set(graph.get(dashboard_data.key).parent_keys)
    assert parents == {AssetKey(table) for table in tables}


def build_from_a_fake_dump(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> bool:
    """De bout en bout, dans un dossier de données temporaire : faux dump d'une crate,
    population, scan, base de connaissances, puis `dbt build` (modèles et tests) et l'export
    du tableau de bord (dans `tmp_path / "dashboard"`). La base DuckDB est écrite dans ce
    dossier : l'entrepôt suit la ressource `data_directory`, comme le pipeline. Renvoie le
    succès du build.
    """
    # Les artefacts de chaque exécution de dbt (journal, résultats) vont, eux aussi, dans le
    # dossier temporaire plutôt que dans warehouse/target/.
    monkeypatch.setenv("DBT_TARGET_PATH", str(tmp_path / "dbt-target"))
    release = serve_crate(tmp_path / "server")
    single_crate_dump(tmp_path / "db-dump.tar.gz", release)
    instance = DagsterInstance.ephemeral()
    resources = {
        "crates_io": CratesIo(
            dump_url=(tmp_path / "db-dump.tar.gz").as_uri(),
            crates_url=(tmp_path / "server").as_uri(),
        ),
        "data_directory": DataDirectory(path=str(tmp_path / "data")),
        "io_manager": FilesystemIOManager(base_dir=str(tmp_path / "storage")),
        "dbt": warehouse_resource,
        "dashboard_directory": DashboardDirectory(path=str(tmp_path / "dashboard")),
    }
    assets = [*PIPELINE, warehouse_models, dashboard_data]
    for selection, partition in [
        ([crates_io_dump, population, knowledge_base], None),
        ([crate_scan], "demo@1.0.0"),
    ]:
        result = materialize(
            assets,
            selection=selection,
            partition_key=partition,
            instance=instance,
            resources=resources,
        )
        assert result.success

    built = materialize(
        assets,
        selection=[warehouse_models, dashboard_data],
        instance=instance,
        resources=resources,
        raise_on_error=False,
    )
    return built.success


def test_from_the_dump_to_the_indicator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Une population d'une crate, annoncée comme telle à l'entrepôt.
    monkeypatch.setattr(definitions, "POPULATION_SIZE", 1)

    assert build_from_a_fake_dump(tmp_path, monkeypatch)
    with duckdb.connect(str(tmp_path / "data" / "warehouse.duckdb"), read_only=True) as db:
        statuses = db.sql(
            "select level, status from fct_crate_status where crate_name = 'demo' order by level"
        ).fetchall()
    # N1 : sha2 implémente aussi SHA-224 (affaibli par Grover) ; N2 : le code n'utilise que
    # SHA-256. Les deux niveaux restent séparés jusqu'à l'indicateur.
    assert statuses == [("N1", "weakened-symmetric"), ("N2", "safe-symmetric-only")]

    # Jusqu'au tableau de bord : les mêmes statuts, comptés sur une population d'une crate,
    # et la précision du corpus à côté.
    exported = tmp_path / "dashboard"
    counts = json.loads((exported / "status_counts.json").read_text(encoding="utf-8"))
    observed = {(r["level"], r["status"]) for r in counts if r["crate_count"] == 1}
    assert observed == {("N1", "weakened-symmetric"), ("N2", "safe-symmetric-only")}
    assert {r["population_count"] for r in counts} == {1}
    assert (exported / "corpus_measures.json").is_file()


def test_the_warehouse_refuses_a_truncated_population(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Le pipeline annonce sa taille de population (2 000) à l'entrepôt, qui la vérifie :
    # un dump d'une seule crate fait échouer `dbt build`, au lieu de produire des parts
    # calculées sur un dénominateur faux.
    assert not build_from_a_fake_dump(tmp_path, monkeypatch)
    # Et rien n'est exporté : un entrepôt dont les tests échouent n'atteint pas le tableau
    # de bord.
    assert not (tmp_path / "dashboard").exists()
