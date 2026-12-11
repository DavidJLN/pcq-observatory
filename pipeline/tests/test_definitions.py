"""Le squelette du pipeline : Dagster trouve les définitions et sait produire un asset.

Un *asset* Dagster est une donnée produite par une fonction Python (un fichier, une table, une
valeur). `materialize` produit des assets en mémoire, sans serveur ni base Dagster : c'est la
façon de les tester comme de simples fonctions.
"""

import pqcobs
from dagster import materialize

from pqcobs_pipeline.definitions import crates_io_dump, defs, detector_version, population


def test_detector_version_asset_comes_from_the_detector() -> None:
    # Premier lien entre le pipeline et le détecteur. Cette version servira à savoir quelles
    # crates rescanner quand le détecteur change (traitement incrémental).
    result = materialize([detector_version])

    assert result.success
    assert result.output_for_node("detector_version") == pqcobs.__version__


def test_definitions_expose_the_assets() -> None:
    # `defs` est l'objet que lit `dagster dev` (voir `[tool.dagster]` dans pyproject.toml).
    # Si un asset n'y est pas déclaré, il n'apparaît pas dans l'interface et ne s'exécute pas.
    assert defs.resolve_asset_graph().get_all_asset_keys() == {
        detector_version.key,
        crates_io_dump.key,
        population.key,
    }
