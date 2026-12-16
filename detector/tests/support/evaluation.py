"""Précision et rappel d'un détecteur sur le corpus étiqueté.

Définitions et choix (micro-moyenne, algorithmes `uncertain` exclus) : voir les tests,
`tests/test_evaluation.py`.
"""

import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from corpus_labels import Category, Label

TOTAL = "total"


@dataclass(frozen=True)
class Score:
    """Compteurs d'une crate ou d'un groupe de crates. Les ratios s'en déduisent."""

    crates: int = 0
    # Crates sans aucun faux positif. Une crate sans crypto bien traitée ne pèse rien dans la
    # précision (ratio 0 / 0) : ce compteur rend visible qu'on n'y a rien inventé.
    clean_crates: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    # (VP, FP, FN) de chaque crate, dans l'ordre des additions : c'est ce que le bootstrap
    # tire au hasard (voir `bootstrap_interval`). Un détail qui sert aux intervalles, pas
    # l'identité du score : il n'entre pas dans l'égalité (`compare=False`). Vide pour les
    # lots figés avant qu'on le garde : leurs intervalles se limitent alors à Wilson.
    per_crate: tuple[tuple[int, int, int], ...] = field(default=(), compare=False)

    def __add__(self, other: "Score") -> "Score":
        return Score(
            crates=self.crates + other.crates,
            clean_crates=self.clean_crates + other.clean_crates,
            true_positives=self.true_positives + other.true_positives,
            false_positives=self.false_positives + other.false_positives,
            false_negatives=self.false_negatives + other.false_negatives,
            per_crate=self.per_crate + other.per_crate,
        )

    def precision_interval(self) -> tuple[float, float] | None:
        """Intervalle de confiance à 95 % de la précision (voir `confidence_interval`)."""
        return self._interval([(tp, tp + fp) for tp, fp, _ in self.per_crate], self.false_positives)

    def recall_interval(self) -> tuple[float, float] | None:
        """Intervalle de confiance à 95 % du rappel (voir `confidence_interval`)."""
        return self._interval([(tp, tp + fn) for tp, _, fn in self.per_crate], self.false_negatives)

    def _interval(self, clusters: list[tuple[int, int]], errors: int) -> tuple[float, float] | None:
        # Sans détail par crate (lot figé à l'ancienne), une seule « crate » qui porte tout :
        # le bootstrap s'efface et il reste l'intervalle de Wilson.
        return confidence_interval(
            clusters or [(self.true_positives, self.true_positives + errors)]
        )

    @property
    def precision(self) -> float | None:
        """Part des détections qui sont justes. `None` sans aucune détection (0 / 0)."""
        return _ratio(self.true_positives, self.true_positives + self.false_positives)

    @property
    def recall(self) -> float | None:
        """Part des algorithmes utilisés qui sont détectés. `None` s'il n'y en a aucun."""
        return _ratio(self.true_positives, self.true_positives + self.false_negatives)


def score(label: Label, detected: set[str]) -> Score:
    """Compare les algorithmes détectés pour une crate à son étiquette."""
    excluded = {item.algorithm for item in label.uncertain}
    predicted = detected - excluded
    truth = label.used_ids
    true_positives = len(predicted & truth)
    false_positives = len(predicted - truth)
    false_negatives = len(truth - predicted)
    return Score(
        crates=1,
        clean_crates=1 if false_positives == 0 else 0,
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        per_crate=((true_positives, false_positives, false_negatives),),
    )


def score_corpus(results: Iterable[tuple[Label, set[str]]]) -> dict[str, Score]:
    """Scores par catégorie et au total (clé `"total"`). Toutes les catégories sont présentes."""
    # Les membres de `Category` sont aussi des chaînes (StrEnum) : ils servent de clés
    # à côté de "total".
    scores: dict[str, Score] = {category: Score() for category in Category}
    for label, detected in results:
        scores[label.category] += score(label, detected)
    scores[TOTAL] = sum((scores[category] for category in Category), Score())
    return scores


# Quantile de la loi normale pour un niveau de confiance de 95 %.
_Z_95 = 1.96


def wilson_interval(successes: int, total: int) -> tuple[float, float] | None:
    """Intervalle de confiance à 95 % de la proportion `successes / total` (Wilson, 1927).

    Contrairement à l'intervalle « classique » p ± z·√(p(1−p)/n), il reste dans [0, 1] et ne
    s'effondre pas en un point quand p vaut 0 ou 1 : 5 détections justes sur 5 ne prouvent
    pas une précision de 100 %. Il suppose les observations indépendantes, ce que ne sont pas
    les détections d'une même crate : seul, il est trop étroit (voir `confidence_interval`).
    `None` sans aucune observation.
    """
    if total == 0:
        return None
    p = successes / total
    z2 = _Z_95 * _Z_95
    denominator = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denominator
    margin = _Z_95 * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total)) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


# Nombre de tirages du bootstrap et graine du générateur. 10 000 tirages stabilisent les
# bornes au centième ; la graine fixe rend le fichier publié reproductible, octet pour octet.
_RESAMPLES = 10_000
_SEED = 0


def bootstrap_interval(
    clusters: Sequence[tuple[int, int]], *, resamples: int = _RESAMPLES, seed: int = _SEED
) -> tuple[float, float] | None:
    """Intervalle à 95 % d'un ratio, par bootstrap sur les crates (« cluster bootstrap »).

    `clusters` donne, pour chaque crate, (succès, total) : (VP, VP + FP) pour la précision.
    À chaque tirage, on reprend autant de crates qu'il y en a, au hasard et avec remise (une
    crate peut sortir deux fois, une autre jamais), et on recalcule le ratio global. Les
    bornes sont les centiles 2,5 et 97,5 de ces ratios. Comme on tire des crates entières,
    un paquet de faux positifs venu d'une seule crate entre ou sort d'un bloc : l'intervalle
    reflète cette dépendance, que Wilson ignore. `None` sans aucune observation.
    """
    if sum(total for _, total in clusters) == 0:
        return None
    rng = random.Random(seed)
    ratios = []
    for _ in range(resamples):
        drawn = rng.choices(clusters, k=len(clusters))
        total = sum(t for _, t in drawn)
        if total:  # un tirage sans observation n'a pas de ratio : on l'écarte
            ratios.append(sum(s for s, _ in drawn) / total)
    ratios.sort()
    return ratios[int(0.025 * len(ratios))], ratios[int(0.975 * len(ratios)) - 1]


def confidence_interval(clusters: Sequence[tuple[int, int]]) -> tuple[float, float] | None:
    """L'intervalle publié : le plus large de Wilson et du bootstrap par crate.

    Chacun couvre un défaut de l'autre. Le bootstrap rend compte des paquets d'erreurs d'une
    même crate, mais s'effondre quand les crates sont trop peu nombreuses (une seule crate à
    5 sur 5 donne toujours 1). Wilson couvre le petit nombre d'observations, mais suppose
    les détections indépendantes. On garde la borne basse la plus basse et la borne haute la
    plus haute : c'est prudent, et c'est le sens du projet (ne pas surestimer).
    """
    wilson = wilson_interval(sum(s for s, _ in clusters), sum(t for _, t in clusters))
    bootstrap = bootstrap_interval(clusters)
    if wilson is None or bootstrap is None:
        return None
    return min(wilson[0], bootstrap[0]), max(wilson[1], bootstrap[1])


def render_markdown(scores: dict[str, Score]) -> str:
    """Tableau Markdown des scores, dans un ordre fixe : le fichier publié reste stable."""
    lines = [
        "| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in [*Category, TOTAL]:
        s = scores[key]
        name = f"**{key}**" if key == TOTAL else str(key)
        precision = format_ratio(s.precision, s.precision_interval())
        recall = format_ratio(s.recall, s.recall_interval())
        lines.append(
            f"| {name} | {s.crates} | {s.clean_crates} | {s.true_positives} | {s.false_positives} "
            f"| {s.false_negatives} | {precision} | {recall} |"
        )
    return "\n".join(lines) + "\n"


def score_record(s: Score) -> dict[str, Any]:
    """Le score en version machine (RESULTS.json, lu par le tableau de bord).

    Mêmes chiffres que le tableau Markdown, ratios et bornes arrondis à 4 décimales : le
    fichier est commité, et au-delà les décimales changeraient au moindre détail sans rien
    dire de plus qu'un intervalle large de plusieurs centièmes. Un ratio indéfini (0 / 0)
    reste `None` (`null` en JSON), jamais 0.
    """
    return {
        "crates": s.crates,
        "clean_crates": s.clean_crates,
        "true_positives": s.true_positives,
        "false_positives": s.false_positives,
        "false_negatives": s.false_negatives,
        "precision": _round(s.precision),
        "precision_interval": _round_interval(s.precision_interval()),
        "recall": _round(s.recall),
        "recall_interval": _round_interval(s.recall_interval()),
    }


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _round_interval(interval: tuple[float, float] | None) -> list[float] | None:
    return None if interval is None else [round(bound, 4) for bound in interval]


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def format_ratio(ratio: float | None, interval: tuple[float, float] | None) -> str:
    """`0.50 (0.09–0.91)` : le ratio et son intervalle de confiance, ou `—` s'il est indéfini."""
    if ratio is None or interval is None:
        return "—"
    low, high = interval
    return f"{ratio:.2f} ({low:.2f}–{high:.2f})"
