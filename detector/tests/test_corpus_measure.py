"""Mesure du détecteur sur le corpus étiqueté (phase 1, étape 3).

Les chiffres publiés vivent dans `corpus/RESULTS.md`, et en version machine dans
`corpus/RESULTS.json` (lue par le tableau de bord). Ces tests recalculent tout et vérifient
que les deux fichiers sont à jour : modifier la base de connaissances ou un détecteur sans
régénérer les chiffres fait échouer la CI. Pour régénérer :

    python detector/tests/support/measure.py

Marqué `corpus` : télécharge les crates au premier passage (voir `pqcobs.fetch`).
"""

import pytest

from measure import (
    RESULTS_FILE,
    RESULTS_JSON_FILE,
    Measures,
    measure_corpus,
    render_results,
    render_results_json,
)

pytestmark = pytest.mark.corpus


@pytest.fixture(scope="module")
def measures() -> Measures:
    # Une seule mesure pour les deux fichiers : c'est la partie lente (bootstrap compris).
    return measure_corpus()


def test_published_results_are_up_to_date(measures: Measures) -> None:
    expected = render_results(measures)

    assert RESULTS_FILE.is_file(), "RESULTS.md absent : lancer detector/tests/support/measure.py"
    assert RESULTS_FILE.read_text(encoding="utf-8") == expected, (
        "chiffres périmés : relancer python detector/tests/support/measure.py"
    )


def test_published_json_results_are_up_to_date(measures: Measures) -> None:
    expected = render_results_json(measures)

    assert RESULTS_JSON_FILE.is_file(), (
        "RESULTS.json absent : lancer detector/tests/support/measure.py"
    )
    assert RESULTS_JSON_FILE.read_text(encoding="utf-8") == expected, (
        "chiffres périmés : relancer python detector/tests/support/measure.py"
    )
