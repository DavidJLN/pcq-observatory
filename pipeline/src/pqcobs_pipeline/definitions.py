"""Point d'entrée Dagster : les assets du pipeline et l'objet `Definitions` qui les regroupe.

`dagster dev` (lancé depuis pipeline/) importe ce module et lit `defs` (voir `[tool.dagster]`
dans pyproject.toml).
"""

import pqcobs
from dagster import Definitions, asset


# Le décorateur `@asset` transforme la fonction en asset : son nom devient la clé de l'asset,
# sa valeur de retour la donnée produite. Les paramètres de la fonction (aucun ici) déclarent
# les assets dont elle dépend : c'est ainsi que Dagster construit le graphe.
@asset
def detector_version() -> str:
    """Version du détecteur `pqcobs` utilisé pour le scan."""
    return pqcobs.__version__


defs = Definitions(assets=[detector_version])
