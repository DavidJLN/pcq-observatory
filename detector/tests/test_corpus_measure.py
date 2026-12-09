"""Mesure du détecteur sur le corpus étiqueté (phase 1, étape 3).

Les chiffres publiés vivent dans `corpus/RESULTS.md`. Ce test recalcule tout et vérifie que le
fichier est à jour : modifier la base de connaissances ou un détecteur sans régénérer les
chiffres fait échouer la CI. Pour régénérer :

    python detector/tests/support/measure.py

Marqué `corpus` : télécharge les crates au premier passage (voir `corpus_sources.py`).
"""

import pytest

from measure import RESULTS_FILE, render_results

pytestmark = pytest.mark.corpus


def test_published_results_are_up_to_date() -> None:
    expected = render_results()

    assert RESULTS_FILE.is_file(), "RESULTS.md absent : lancer detector/tests/support/measure.py"
    assert RESULTS_FILE.read_text(encoding="utf-8") == expected, (
        "chiffres périmés : relancer python detector/tests/support/measure.py"
    )
