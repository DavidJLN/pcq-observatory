"""La décision du sensor de scan : quelles partitions lancer à chaque passage, ou pourquoi aucune.

Un *sensor* Dagster est une fonction appelée à intervalle régulier (ici chaque minute) par le
démon de `dagster dev` : elle regarde l'état du monde et demande des exécutions. La décision
est une fonction pure, testée ici sans Dagster ; le sensor ne fait que lui fournir l'état.
"""

from pqcobs_pipeline.automation import BREAKER_FAILURES, MAX_QUEUED, plan_scans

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
