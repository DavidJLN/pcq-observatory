"""Les décisions des sensors : quoi lancer à chaque passage, ou pourquoi ne rien lancer.

Un *sensor* Dagster est une fonction appelée à intervalle régulier (ici chaque minute) par le
démon de `dagster dev` : elle regarde l'état du monde et demande des exécutions. Chaque décision
est une fonction pure, testée ici sans Dagster ; le sensor ne fait que lui fournir l'état.
"""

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
)

import pqcobs_pipeline.definitions as definitions
from fakes import TIMESTAMP
from pqcobs_pipeline.automation import (
    BREAKER_FAILURES,
    MAX_QUEUED,
    REFRESH_AFTER,
    plan_scans,
    refresh_skip_reason,
)
from pqcobs_pipeline.crates_io import CrateRelease, write_population
from pqcobs_pipeline.definitions import (
    DETECTOR,
    DETECTOR_TAG,
    DataDirectory,
    crate_scan_job,
    defs,
    refresh_population_job,
    refresh_sensor,
    scan_sensor,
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


# --- Les sensors, branchés dans Dagster ------------------------------------------------------


def scan_sensor_on(
    tmp_path: Path, scanned: list[str], runs: list[tuple[str, DagsterRunStatus]]
) -> SensorResult | SkipReason:
    """Évalue le sensor : population de 3 crates, `scanned` déjà faites sur disque, et
    `runs` = exécutions déjà lancées par le sensor (partition, statut)."""
    data = tmp_path / "data"
    write_population(RELEASES, data / "populations" / "2026-12-11.jsonl", TIMESTAMP)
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


def test_automation_is_on_by_default() -> None:
    # Actifs dès le lancement de `dagster dev`.
    assert scan_sensor.default_status == DefaultSensorStatus.RUNNING
    assert refresh_sensor.default_status == DefaultSensorStatus.RUNNING
    assert {s.name for s in defs.sensors} == {scan_sensor.name, refresh_sensor.name}
    # weekly_warehouse : l'entrepôt, reconstruit ensuite (voir test_warehouse).
    assert {s.name for s in defs.schedules} == {"weekly_warehouse"}
