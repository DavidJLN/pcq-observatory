"""Automatisation du pipeline : quand rafraîchir la population, quelles crates scanner.

Chaque décision est une fonction pure, testée sans Dagster ; les sensors de `definitions.py`
leur fournissent l'état de l'instance.

Rafraîchir (`refresh_skip_reason`) : dès que le dernier dump a `REFRESH_AFTER` jours. On
regarde l'âge des données plutôt que l'heure : peu importe quand `dagster dev` tourne.

Reconstruire l'entrepôt (`warehouse_skip_reason`) : dès que ses données ont changé et que tout
est calme, ni rafraîchissement, ni scan, ni export de la base en cours ou à venir.

Scanner (`plan_scans`), avec trois garde-fous :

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
from datetime import date, timedelta

MAX_QUEUED = 100
BREAKER_WINDOW = 20
BREAKER_FAILURES = 10

# Âge à partir duquel le dernier dump est remplacé : un point par semaine dans l'historique,
# pour ~2,5 Go téléchargés à chaque fois.
REFRESH_AFTER = timedelta(days=7)


def refresh_skip_reason(
    latest_dump: date | None, *, today: date, in_flight: bool, attempted: bool
) -> str | None:
    """Pourquoi ne pas rafraîchir la population maintenant ; `None` s'il faut le faire.

    - `latest_dump` : la date du dernier dump utilisé (`None` s'il n'y en a aucun) ;
    - `in_flight` : un rafraîchissement est en attente ou en cours, quelle que soit son origine ;
    - `attempted` : le sensor en a déjà demandé un aujourd'hui, quel que soit son sort.
    """
    if latest_dump is None:
        return "Aucun dump : lancer refresh_population à la main la première fois (~2,5 Go)."
    due = latest_dump + REFRESH_AFTER
    if today < due:
        return f"Dump du {latest_dump} encore récent : prochain rafraîchissement le {due}."
    if in_flight:
        return "Rafraîchissement déjà en attente ou en cours."
    if attempted:
        return "Rafraîchissement déjà tenté aujourd'hui : examiner l'échec, nouvel essai demain."
    return None


def warehouse_skip_reason(
    *,
    inputs_at: float | None,
    built_at: float | None,
    building: bool,
    producing: bool,
    to_request: int,
    attempted: bool,
) -> str | None:
    """Pourquoi ne pas reconstruire l'entrepôt maintenant ; `None` s'il faut le faire.

    - `inputs_at` : dernier changement des données (secondes Unix ; `None` s'il n'y en a pas) ;
    - `built_at` : *début* de la dernière construction réussie : des données arrivées pendant
      qu'elle tournait ont pu lui échapper ;
    - `building`, `producing` : une construction, ou bien un rafraîchissement, un scan ou un
      export de la base de connaissances, est en attente ou en cours ;
    - `to_request` : les crates que le sensor de scan n'a pas encore demandées. Celles qu'il a
      demandées et qui ont échoué ne comptent pas : l'entrepôt les note `not-scanned` ;
    - `attempted` : une construction a déjà été demandée pour ces mêmes données.
    """
    if inputs_at is None:
        return "Aucune donnée : lancer refresh_population."
    if built_at is not None and built_at > inputs_at:
        return "Entrepôt à jour."
    if building:
        return "Construction déjà en attente ou en cours."
    if producing:
        return "Rafraîchissement, scans ou export en cours : construction à la fin."
    if to_request:
        return f"{to_request} crates restent à scanner : construction à la fin."
    if attempted:
        return "Construction déjà tentée sur ces données : examiner l'échec, puis la relancer."
    return None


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
