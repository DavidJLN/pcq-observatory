"""Précision et rappel d'un détecteur sur le corpus étiqueté.

Définitions et choix (micro-moyenne, algorithmes `uncertain` exclus) : voir les tests,
`tests/test_evaluation.py`.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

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

    def __add__(self, other: "Score") -> "Score":
        return Score(
            crates=self.crates + other.crates,
            clean_crates=self.clean_crates + other.clean_crates,
            true_positives=self.true_positives + other.true_positives,
            false_positives=self.false_positives + other.false_positives,
            false_negatives=self.false_negatives + other.false_negatives,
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
    false_positives = len(predicted - truth)
    return Score(
        crates=1,
        clean_crates=1 if false_positives == 0 else 0,
        true_positives=len(predicted & truth),
        false_positives=false_positives,
        false_negatives=len(truth - predicted),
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
    pas une précision de 100 %. Il suppose les observations indépendantes ; ici, les
    détections d'une même crate ne le sont pas tout à fait, d'où un intervalle un peu trop
    étroit. `None` sans aucune observation.
    """
    if total == 0:
        return None
    p = successes / total
    z2 = _Z_95 * _Z_95
    denominator = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denominator
    margin = _Z_95 * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total)) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def render_markdown(scores: dict[str, Score]) -> str:
    """Tableau Markdown des scores, dans un ordre fixe : le fichier publié reste stable."""
    lines = [
        "| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in [*Category, TOTAL]:
        s = scores[key]
        name = f"**{key}**" if key == TOTAL else str(key)
        precision = format_ratio(s.true_positives, s.true_positives + s.false_positives)
        recall = format_ratio(s.true_positives, s.true_positives + s.false_negatives)
        lines.append(
            f"| {name} | {s.crates} | {s.clean_crates} | {s.true_positives} | {s.false_positives} "
            f"| {s.false_negatives} | {precision} | {recall} |"
        )
    return "\n".join(lines) + "\n"


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def format_ratio(successes: int, total: int) -> str:
    """`0.50 (0.09–0.91)` : le ratio et son intervalle de confiance, ou `—` s'il est indéfini."""
    interval = wilson_interval(successes, total)
    if interval is None:
        return "—"
    low, high = interval
    return f"{successes / total:.2f} ({low:.2f}–{high:.2f})"
