"""Test de fumée : vérifie seulement que le paquet s'installe et s'importe.

Il sert à valider la chaîne outillage (venv, pip install -e, pytest, CI) avant d'écrire
le moindre détecteur. Les vrais tests arrivent en phase 0/1, toujours écrits avant le code.
"""

import pqcobs


def test_package_exposes_version() -> None:
    # __version__ doit exister et suivre la forme X.Y.Z.
    assert pqcobs.__version__.count(".") == 2
