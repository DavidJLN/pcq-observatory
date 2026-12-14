"""Modèle commun aux détecteurs : une détection = un algorithme repéré, et comment.

Chaque niveau (N1 : dépendances, N2 : code source…) produit des `Detection`. La sortie CBOM
les regroupe par algorithme : c'est pourquoi une détection est petite et sans état.
"""

from dataclasses import dataclass
from enum import StrEnum


class Level(StrEnum):
    """Niveau de détection (voir CLAUDE.md). La précision est mesurée niveau par niveau."""

    N1 = "N1"  # dépendances déclarées dans le manifeste
    N2 = "N2"  # code source


@dataclass(frozen=True)
class Detection:
    """Un algorithme repéré par un détecteur."""

    algorithm: str  # identifiant de la base de connaissances
    level: Level
    # Entre 0 et 1 : probabilité estimée que l'algorithme soit réellement utilisé. C'est une
    # hypothèse non calibrée : aucune mesure ne vérifie encore qu'une détection à 0,5 est juste
    # une fois sur deux (voir « Limites connues » dans le README).
    confidence: float
    source: str  # ce qui a déclenché la détection : nom de la dépendance (N1), symbole (N2)…
    # Où, dans le code, pour N2 : fichier relatif à la racine de la crate (séparateur `/`) et
    # ligne (à partir de 1). Ce sont les « occurrences » du CBOM. Vides pour N1.
    location: str | None = None
    line: int | None = None
