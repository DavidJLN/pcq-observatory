"""Automatisation du pipeline : quand rafraîchir la population, quelles crates scanner.

La décision du sensor de scan est une fonction pure (`plan_scans`), testée sans Dagster ; le
sensor de `definitions.py` lui fournit l'état de l'instance. Trois garde-fous :

- **pas de doublon** : une partition déjà demandée pour le détecteur courant n'est pas
  redemandée (et chaque demande porte une `run_key`, que Dagster ne lance qu'une fois) ;
- **file bornée** : au plus `MAX_QUEUED` exécutions en attente ou en cours, plutôt que
  2 000 d'un coup ; le pipeline reste lisible et interruptible ;
- **disjoncteur** : si `BREAKER_FAILURES` des `BREAKER_WINDOW` derniers scans ont échoué
  (crates.io en panne, détecteur cassé), le sensor s'arrête et dit pourquoi, au lieu
  d'insister.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

MAX_QUEUED = 100
BREAKER_WINDOW = 20
BREAKER_FAILURES = 10


@dataclass(frozen=True)
class ScanPlan:
    """Les partitions à lancer, ou la raison de n'en lancer aucune (affichée par Dagster)."""

    keys: list[str]
    skip_reason: str | None = None


def plan_scans(
    pending: Sequence[str],
    *,
    requested: Collection[str],
    in_flight: int,
    recent_outcomes: Sequence[bool],
) -> ScanPlan:
    """Décide quelles partitions lancer.

    - `pending` : les partitions sans scan réussi par le détecteur courant, dans l'ordre de
      la population (les plus téléchargées d'abord) ;
    - `requested` : celles déjà demandées pour ce détecteur, quel que soit leur sort ;
    - `in_flight` : le nombre d'exécutions de scan en attente ou en cours ;
    - `recent_outcomes` : le résultat des derniers scans terminés, du plus récent au plus
      ancien (`True` = réussi).
    """
    failures = list(recent_outcomes[:BREAKER_WINDOW]).count(False)
    if failures >= BREAKER_FAILURES:
        return ScanPlan(
            [],
            f"{failures} échecs sur les {BREAKER_WINDOW} derniers scans : scans en pause. "
            "Examiner les échecs, puis relancer les partitions à la main pour reprendre.",
        )

    candidates = [key for key in pending if key not in requested]
    if not candidates:
        return ScanPlan([], "Rien à scanner avec le détecteur courant.")

    room = MAX_QUEUED - in_flight
    if room <= 0:
        return ScanPlan([], f"File pleine ({in_flight} scans en attente ou en cours).")

    return ScanPlan(candidates[:room])
