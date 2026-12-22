"""Les décisions des sensors : quoi lancer à chaque passage, ou pourquoi ne rien lancer.

Un *sensor* Dagster est une fonction appelée à intervalle régulier (ici chaque minute) par le
démon de `dagster dev` : elle regarde l'état du monde et demande des exécutions. Chaque décision
est une fonction pure, testée ici sans Dagster ; le sensor ne fait que lui fournir l'état.
"""

import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from dagster import (
    AssetKey,
    DagsterInstance,
    DagsterRun,
    DagsterRunStatus,
    DefaultSensorStatus,
    SensorResult,
    SkipReason,
    build_sensor_context,
    job,
    op,
)

import pqcobs_pipeline.definitions as definitions
from fakes import TIMESTAMP
from pqcobs_pipeline.automation import (
    BREAKER_FAILURES,
    MAX_QUEUED,
    REFRESH_AFTER,
    plan_scans,
    refresh_skip_reason,
    warehouse_skip_reason,
)
from pqcobs_pipeline.crates_io import CrateRelease, write_population
from pqcobs_pipeline.definitions import (
    DETECTOR,
    DETECTOR_TAG,
    DataDirectory,
    crate_scan_job,
    defs,
    knowledge_job,
    refresh_population_job,
    refresh_sensor,
    scan_sensor,
    warehouse_job,
    warehouse_sensor,
)

PENDING = [f"crate{i}@1.0.0" for i in range(500)]


def test_pending_partitions_are_requested_up_to_the_queue_limit() -> None:
    # File d'attente bornée : on ne verse pas 2 000 exécutions d'un coup.
    plan = plan_scans(PENDING, requested=set(), in_flight=0, recent_outcomes=[])

    assert plan.keys == PENDING[:MAX_QUEUED]
    assert plan.skip_reason is None


def test_partitions_in_flight_take_room_in_the_queue() -> None:
    plan = plan_scans(PENDING, requested=set(), in_flight=MAX_QUEUED - 3, recent_outcomes=[])

    assert plan.keys == PENDING[:3]


def test_full_queue_requests_nothing() -> None:
    plan = plan_scans(PENDING, requested=set(), in_flight=MAX_QUEUED, recent_outcomes=[])

    assert plan.keys == []
    assert plan.skip_reason is not None


def test_already_requested_partitions_are_not_requested_again() -> None:
    # Une partition déjà demandée pour ce détecteur (en cours, réussie, ou en échec après ses
    # relances) n'est pas redemandée : sinon une partition qui échoue toujours resterait en
    # tête de liste et bloquerait les suivantes. On relance un échec à la main.
    requested = {PENDING[0], PENDING[2]}

    plan = plan_scans(PENDING[:4], requested=requested, in_flight=0, recent_outcomes=[])

    assert plan.keys == [PENDING[1], PENDING[3]]


def test_nothing_pending_requests_nothing() -> None:
    plan = plan_scans([], requested=set(), in_flight=0, recent_outcomes=[True] * 20)

    assert plan.keys == []
    assert plan.skip_reason is not None


def test_too_many_recent_failures_pause_the_scans() -> None:
    # Disjoncteur : crates.io en panne ou détecteur cassé. Plutôt que d'insister, le sensor
    # s'arrête et dit pourquoi ; il repart quand de nouveaux scans réussissent (relancés à la
    # main après examen).
    outcomes = [False] * BREAKER_FAILURES + [True] * (20 - BREAKER_FAILURES)

    plan = plan_scans(PENDING, requested=set(), in_flight=0, recent_outcomes=outcomes)

    assert plan.keys == []
    assert plan.skip_reason is not None
    assert "échec" in plan.skip_reason


def test_a_few_failures_do_not_pause_the_scans() -> None:
    outcomes = [False] * (BREAKER_FAILURES - 1) + [True] * 20

    plan = plan_scans(PENDING, requested=set(), in_flight=0, recent_outcomes=outcomes)

    assert plan.keys == PENDING[:MAX_QUEUED]


# --- Rafraîchir la population quand le dernier dump a vieilli --------------------------------

TODAY = date(2026, 12, 22)


def test_old_dump_is_refreshed() -> None:
    # Le seuil est atteint dès le 7ᵉ jour : rafraîchi un mardi, on recommence le mardi suivant.
    assert REFRESH_AFTER == timedelta(days=7)
    latest = TODAY - REFRESH_AFTER

    assert refresh_skip_reason(latest, today=TODAY, in_flight=False, attempted=False) is None


def test_recent_dump_is_kept() -> None:
    latest = TODAY - REFRESH_AFTER + timedelta(days=1)

    reason = refresh_skip_reason(latest, today=TODAY, in_flight=False, attempted=False)

    # La raison s'affiche dans l'interface : elle dit quand aura lieu le prochain.
    assert reason is not None
    assert "2026-12-23" in reason


def test_first_download_is_left_to_the_user() -> None:
    # Un dépôt fraîchement cloné ne télécharge pas ~2,5 Go sans qu'on l'ait demandé.
    assert refresh_skip_reason(None, today=TODAY, in_flight=False, attempted=False) is not None


def test_running_refresh_is_not_doubled() -> None:
    old = TODAY - timedelta(days=30)

    assert refresh_skip_reason(old, today=TODAY, in_flight=True, attempted=False) is not None


def test_failed_refresh_waits_for_the_next_day() -> None:
    # crates.io en panne : une tentative par jour, pas une à chaque passage du sensor.
    old = TODAY - timedelta(days=30)

    assert refresh_skip_reason(old, today=TODAY, in_flight=False, attempted=True) is not None


# --- Reconstruire l'entrepôt quand ses données ont changé -------------------------------------


def warehouse_decision(**changes: object) -> str | None:
    """La décision, à partir d'un cas où il faut construire (données plus récentes, tout est
    calme) dont `changes` modifie un ou plusieurs éléments."""
    state: dict = {
        "inputs_at": 200.0,
        "built_at": 100.0,
        "building": False,
        "producing": False,
        "to_request": 0,
        "attempted": False,
    }
    return warehouse_skip_reason(**(state | changes))


def test_warehouse_older_than_its_data_is_rebuilt() -> None:
    assert warehouse_decision() is None


def test_warehouse_never_built_is_built() -> None:
    assert warehouse_decision(built_at=None) is None


def test_up_to_date_warehouse_is_kept() -> None:
    assert warehouse_decision(built_at=300.0) is not None


def test_warehouse_waits_for_data() -> None:
    assert warehouse_decision(inputs_at=None, built_at=None) is not None


def test_warehouse_waits_for_running_work() -> None:
    # Construire pendant les scans donnerait un passage à moitié fait, à refaire ensuite.
    assert warehouse_decision(building=True) is not None
    assert warehouse_decision(producing=True) is not None


def test_warehouse_waits_for_scans_not_requested_yet() -> None:
    # Juste après un nouveau dump, le sensor de scan n'a encore rien demandé : aucun scan en
    # cours, et pourtant tout reste à faire. Même chose quand le disjoncteur est ouvert.
    reason = warehouse_decision(to_request=42)

    assert reason is not None
    assert "42" in reason


def test_failed_build_is_not_repeated_on_the_same_data() -> None:
    # Un test dbt rouge le resterait : on attend que les données changent.
    assert warehouse_decision(attempted=True) is not None


# --- Les sensors, branchés dans Dagster ------------------------------------------------------


def scan_sensor_on(
    tmp_path: Path,
    scanned: list[str],
    runs: list[tuple[str, DagsterRunStatus]],
    *,
    exported: bool = True,
    populated: bool = True,
) -> SensorResult | SkipReason:
    """Évalue le sensor : population de 3 crates (aucune si `populated` est faux), `scanned`
    déjà faites sur disque, et `runs` = exécutions déjà lancées par le sensor (partition,
    statut). `exported` : le catalogue du détecteur courant est déjà sur disque."""
    data = tmp_path / "data"
    if populated:
        write_population(RELEASES, data / "populations" / "2026-12-11.jsonl", TIMESTAMP)
    if exported:
        catalogue = data / "knowledge" / DETECTOR / "algorithms.jsonl"
        catalogue.parent.mkdir(parents=True)
        catalogue.write_text("{}\n")
    for key in scanned:
        output = data / "scans" / DETECTOR / key
        output.mkdir(parents=True)
        (output / "scan.json").write_text("{}")
    instance = DagsterInstance.ephemeral()
    for key, status in runs:
        instance.add_run(
            DagsterRun(
                job_name=crate_scan_job.name,
                status=status,
                tags={DETECTOR_TAG: DETECTOR, "dagster/partition": key},
            )
        )
    context = build_sensor_context(
        instance=instance, resources={"data_directory": DataDirectory(path=str(data))}
    )
    return scan_sensor(context)


RELEASES = [
    CrateRelease("alpha", "1.0.0", "a" * 64, 30),
    CrateRelease("beta", "2.0.0", "b" * 64, 20),
    CrateRelease("gamma", "3.0.0", "c" * 64, 10),
]


def test_sensor_requests_a_tagged_run_per_partition_to_scan(tmp_path: Path) -> None:
    result = scan_sensor_on(tmp_path, scanned=["alpha@1.0.0"], runs=[])

    assert isinstance(result, SensorResult)
    assert [r.partition_key for r in result.run_requests] == ["beta@2.0.0", "gamma@3.0.0"]
    request = result.run_requests[0]
    # `run_key` : Dagster ne lance qu'une fois une demande de clé donnée. L'étiquette du
    # détecteur permet au sensor de retrouver ce qu'il a déjà demandé pour ce détecteur.
    assert request.run_key == f"{DETECTOR}/beta@2.0.0"
    assert request.tags[DETECTOR_TAG] == DETECTOR


def test_sensor_skips_partitions_already_requested(tmp_path: Path) -> None:
    runs = [("beta@2.0.0", DagsterRunStatus.STARTED), ("gamma@3.0.0", DagsterRunStatus.FAILURE)]

    result = scan_sensor_on(tmp_path, scanned=["alpha@1.0.0"], runs=runs)

    assert isinstance(result, SkipReason)


def test_failures_fixed_since_do_not_trip_the_breaker(tmp_path: Path) -> None:
    # Les échecs de alpha et beta ont été relancés à la main avec succès (leurs résultats
    # sont sur disque) : ils ne comptent plus, le sensor reprend avec gamma.
    runs = [("alpha@1.0.0", DagsterRunStatus.FAILURE)] * 6 + [
        ("beta@2.0.0", DagsterRunStatus.FAILURE)
    ] * 6

    result = scan_sensor_on(tmp_path, scanned=["alpha@1.0.0", "beta@2.0.0"], runs=runs)

    assert isinstance(result, SensorResult)
    assert [r.partition_key for r in result.run_requests] == ["gamma@3.0.0"]


def test_unfixed_failures_trip_the_breaker(tmp_path: Path) -> None:
    runs = [("beta@2.0.0", DagsterRunStatus.FAILURE)] * BREAKER_FAILURES

    result = scan_sensor_on(tmp_path, scanned=[], runs=runs)

    assert isinstance(result, SkipReason)
    assert "échec" in (result.skip_message or "")


def test_new_detector_exports_its_knowledge_base_before_the_scans(tmp_path: Path) -> None:
    # Un nouveau détecteur arrive entre deux dumps : sans son catalogue d'algorithmes,
    # l'entrepôt refuserait ses scans. Demandé en premier, il passe en tête de la file.
    result = scan_sensor_on(tmp_path, scanned=[], runs=[], exported=False)

    assert isinstance(result, SensorResult)
    first, *others = result.run_requests
    assert first.job_name == knowledge_job.name
    assert first.partition_key is None
    # Une demande au plus par détecteur : un export en échec se relance à la main.
    assert first.run_key == f"knowledge/{DETECTOR}"
    assert [r.job_name for r in others] == [crate_scan_job.name] * 3


def test_missing_knowledge_base_is_exported_even_with_nothing_to_scan(tmp_path: Path) -> None:
    result = scan_sensor_on(tmp_path, scanned=ALL_SCANNED, runs=[], exported=False)

    assert isinstance(result, SensorResult)
    assert [r.job_name for r in result.run_requests] == [knowledge_job.name]


def test_knowledge_base_waits_for_a_first_population(tmp_path: Path) -> None:
    # Dépôt fraîchement cloné : un catalogue seul ferait construire un entrepôt sans données.
    result = scan_sensor_on(tmp_path, scanned=[], runs=[], exported=False, populated=False)

    assert isinstance(result, SkipReason)


def test_knowledge_job_exports_only_the_knowledge_base() -> None:
    # Surtout pas le dump, dont le téléchargement pèse ~2,5 Go.
    selected = knowledge_job.selection.resolve(defs.resolve_asset_graph())
    assert selected == {AssetKey("knowledge_base")}


def refresh_sensor_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, today: date, runs: list[DagsterRun]
) -> SensorResult | SkipReason:
    """Évalue le sensor de rafraîchissement, un jour donné : dernier dump le 2026-12-11."""
    data = tmp_path / "data"
    write_population(RELEASES, data / "populations" / "2026-12-11.jsonl", TIMESTAMP)
    monkeypatch.setattr(definitions, "_today", lambda: today)
    instance = DagsterInstance.ephemeral()
    for run in runs:
        instance.add_run(run)
    context = build_sensor_context(
        instance=instance, resources={"data_directory": DataDirectory(path=str(data))}
    )
    return refresh_sensor(context)


def test_refresh_sensor_requests_one_run_per_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = refresh_sensor_on(tmp_path, monkeypatch, TODAY, runs=[])

    assert isinstance(result, SensorResult)
    (request,) = result.run_requests
    assert request.run_key == "refresh/2026-12-22"
    assert refresh_sensor.job_name == refresh_population_job.name

    # Dagster range la `run_key` d'une exécution dans ses étiquettes : c'est ainsi que le
    # sensor reconnaît sa tentative du jour, ici en échec.
    failed = DagsterRun(
        job_name=refresh_population_job.name,
        status=DagsterRunStatus.FAILURE,
        tags={"dagster/run_key": "refresh/2026-12-22"},
    )
    assert isinstance(refresh_sensor_on(tmp_path, monkeypatch, TODAY, [failed]), SkipReason)

    tomorrow = TODAY + timedelta(days=1)
    assert isinstance(refresh_sensor_on(tmp_path, monkeypatch, tomorrow, [failed]), SensorResult)


def test_refresh_sensor_waits_for_a_refresh_launched_by_hand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Par le job (console) ou en matérialisant `population` dans l'interface : dans ce cas,
    # Dagster nomme le job `__ASSET_JOB` et note les assets choisis.
    by_job = DagsterRun(job_name=refresh_population_job.name, status=DagsterRunStatus.STARTING)
    by_asset = DagsterRun(
        job_name="__ASSET_JOB",
        status=DagsterRunStatus.STARTED,
        asset_selection=frozenset({AssetKey("crates_io_dump"), AssetKey("population")}),
    )
    unrelated = DagsterRun(job_name=crate_scan_job.name, status=DagsterRunStatus.STARTED)

    assert isinstance(refresh_sensor_on(tmp_path, monkeypatch, TODAY, [by_job]), SkipReason)
    assert isinstance(refresh_sensor_on(tmp_path, monkeypatch, TODAY, [by_asset]), SkipReason)
    assert isinstance(refresh_sensor_on(tmp_path, monkeypatch, TODAY, [unrelated]), SensorResult)


def warehouse_sensor_on(
    tmp_path: Path, scanned: list[str], runs: list[DagsterRun], scanned_at: float = 2000
) -> SensorResult | SkipReason:
    """Évalue le sensor de l'entrepôt : population de 3 crates, `scanned` faites sur disque à
    l'instant `scanned_at` (en secondes Unix), et `runs` = exécutions déjà lancées."""
    data = tmp_path / "data"
    snapshot = data / "populations" / "2026-12-11.jsonl"
    write_population(RELEASES, snapshot, TIMESTAMP)
    os.utime(snapshot, (1000, 1000))
    for key in scanned:
        summary = data / "scans" / DETECTOR / key / "scan.json"
        summary.parent.mkdir(parents=True, exist_ok=True)
        summary.write_text("{}")
        os.utime(summary, (scanned_at, scanned_at))
    instance = DagsterInstance.ephemeral()
    for run in runs:
        instance.add_run(run)
    context = build_sensor_context(
        instance=instance, resources={"data_directory": DataDirectory(path=str(data))}
    )
    return warehouse_sensor(context)


ALL_SCANNED = ["alpha@1.0.0", "beta@2.0.0", "gamma@3.0.0"]


def test_warehouse_sensor_builds_once_per_state_of_the_data(tmp_path: Path) -> None:
    result = warehouse_sensor_on(tmp_path, ALL_SCANNED, runs=[])

    assert isinstance(result, SensorResult)
    (request,) = result.run_requests
    assert request.run_key is not None
    assert warehouse_sensor.job_name == warehouse_job.name

    failed = DagsterRun(
        job_name=warehouse_job.name,
        status=DagsterRunStatus.FAILURE,
        tags={"dagster/run_key": request.run_key},
    )
    assert isinstance(warehouse_sensor_on(tmp_path, ALL_SCANNED, [failed]), SkipReason)

    # Des crates rescannées depuis : les données ont changé, nouvel essai.
    retried = warehouse_sensor_on(tmp_path, ALL_SCANNED, [failed], scanned_at=3000)
    assert isinstance(retried, SensorResult)


def test_warehouse_sensor_waits_for_the_scans(tmp_path: Path) -> None:
    def scan_of(key: str, status: DagsterRunStatus) -> DagsterRun:
        tags = {DETECTOR_TAG: DETECTOR, "dagster/partition": key}
        return DagsterRun(job_name=crate_scan_job.name, status=status, tags=tags)

    two = ALL_SCANNED[:2]
    running = scan_of("gamma@3.0.0", DagsterRunStatus.STARTED)
    failed = scan_of("gamma@3.0.0", DagsterRunStatus.FAILURE)

    # Pas encore demandé, puis en cours : on attend. En échec définitif : on construit sans,
    # la crate aura le statut not-scanned.
    assert isinstance(warehouse_sensor_on(tmp_path, two, []), SkipReason)
    assert isinstance(warehouse_sensor_on(tmp_path, two, [running]), SkipReason)
    assert isinstance(warehouse_sensor_on(tmp_path, two, [failed]), SensorResult)


def test_warehouse_sensor_waits_for_a_refresh_an_export_or_a_build(tmp_path: Path) -> None:
    refresh = DagsterRun(job_name=refresh_population_job.name, status=DagsterRunStatus.STARTED)
    build = DagsterRun(job_name=warehouse_job.name, status=DagsterRunStatus.STARTED)
    knowledge = DagsterRun(job_name=knowledge_job.name, status=DagsterRunStatus.STARTED)

    assert isinstance(warehouse_sensor_on(tmp_path, ALL_SCANNED, [knowledge]), SkipReason)
    assert isinstance(warehouse_sensor_on(tmp_path, ALL_SCANNED, [refresh]), SkipReason)
    assert isinstance(warehouse_sensor_on(tmp_path, ALL_SCANNED, [build]), SkipReason)


def test_warehouse_sensor_knows_builds_launched_by_hand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Construit depuis la console, après le dernier scan : rien à refaire.
    monkeypatch.setattr(definitions, "_last_build_start", lambda instance: 2500.0)
    assert isinstance(warehouse_sensor_on(tmp_path, ALL_SCANNED, []), SkipReason)

    # Construit pendant que des scans finissaient : à refaire.
    monkeypatch.setattr(definitions, "_last_build_start", lambda instance: 1500.0)
    assert isinstance(warehouse_sensor_on(tmp_path, ALL_SCANNED, []), SensorResult)


def test_last_build_is_the_last_successful_one() -> None:
    # Une construction en échec ne met pas l'entrepôt à jour : elle ne compte pas.
    def build(instance: DagsterInstance, fails: bool) -> None:
        @op
        def dbt_build() -> None:
            if fails:
                raise RuntimeError("test dbt rouge")

        @job(name=warehouse_job.name)
        def fake_build() -> None:
            dbt_build()

        fake_build.execute_in_process(instance=instance, raise_on_error=False)

    instance = DagsterInstance.ephemeral()
    build(instance, fails=True)
    assert definitions._last_build_start(instance) is None

    build(instance, fails=False)
    succeeded = definitions._last_build_start(instance)
    assert succeeded is not None

    build(instance, fails=True)
    assert definitions._last_build_start(instance) == succeeded


def test_automation_is_on_by_default() -> None:
    # Actifs dès le lancement de `dagster dev`.
    assert scan_sensor.default_status == DefaultSensorStatus.RUNNING
    assert refresh_sensor.default_status == DefaultSensorStatus.RUNNING
    assert {s.name for s in defs.sensors} == {
        refresh_sensor.name,
        scan_sensor.name,
        warehouse_sensor.name,
    }
    assert warehouse_sensor.default_status == DefaultSensorStatus.RUNNING
    # Plus rien à heure fixe : le pipeline rattrape son retard dès que `dagster dev` tourne.
    assert not defs.schedules
