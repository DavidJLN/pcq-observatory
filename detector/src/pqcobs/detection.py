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
    # hypothèse, vérifiée sur le corpus (une détection à 0,5 devrait être juste une fois sur deux).
    confidence: float
    source: str  # ce qui a déclenché la détection : nom de la dépendance (N1), symbole (N2)…
