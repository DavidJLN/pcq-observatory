"""Tests du paquet lui-même : version, métadonnées publiées.

Au départ, simple test de fumée de la chaîne outillage (venv, pip install -e, pytest, CI).
Il garde maintenant ce que la publication sur PyPI exige : une version unique et cohérente.
"""

import tomllib
from importlib.metadata import version
from pathlib import Path

import pqcobs

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_package_exposes_version() -> None:
    # __version__ doit exister et suivre la forme X.Y.Z.
    assert pqcobs.__version__.count(".") == 2


def test_version_has_a_single_source() -> None:
    # La version n'est écrite qu'une fois, dans `pqcobs/__init__.py` ; le pyproject la déclare
    # « dynamique » et hatchling l'y lit à la construction (constat F13 de l'audit). Deux
    # copies finiraient par diverger : PyPI afficherait une version, le CBOM et l'empreinte
    # du détecteur une autre.
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]

    assert "version" not in project
    assert "version" in project["dynamic"]


def test_package_declares_the_mit_license_and_ships_its_text() -> None:
    # La licence MIT exige que son texte accompagne toute copie du logiciel : le paquet publié
    # doit le contenir. Un paquet ne peut inclure que des fichiers de son propre dossier
    # (PEP 639 interdit `../`) : `detector/LICENSE` est une copie de celle de la racine, et ce
    # test garantit qu'elles ne divergent jamais.
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    root_license = PYPROJECT.parents[1] / "LICENSE"
    package_license = PYPROJECT.parent / "LICENSE"

    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    assert package_license.read_bytes() == root_license.read_bytes()


def test_package_links_to_its_repository() -> None:
    # Sur PyPI, la page du paquet renvoie au dépôt (sources, documentation, mesures publiées).
    urls = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["urls"]

    assert urls["Repository"] == "https://github.com/DavidJLN/pcq-observatory"


def test_installed_version_is_the_code_version() -> None:
    # Les métadonnées de l'installation (ce que pip et PyPI voient) disent la même version que
    # le code. Échoue aussi si le paquet n'a pas été réinstallé après un changement de version.
    assert version("pqcobs") == pqcobs.__version__
