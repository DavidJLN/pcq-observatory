"""Les chiffres publiés, en version machine (`corpus/RESULTS.json`).

RESULTS.md se lit ; RESULTS.json se lit par programme : le tableau de bord (phase 4) en tire
la précision et le rappel qu'il affiche à côté des statuts. Les deux fichiers viennent de la
même mesure, et `pytest -m corpus` vérifie qu'ils sont à jour.

Ces tests-ci n'ont pas besoin du réseau : ils assemblent des scores donnés.
"""

import json
from datetime import date

from corpus_labels import Category, Group, Label
from evaluation import TOTAL, Score, score_record
from first_contact import FirstContact
from measure import Measures, render_results, render_results_json, select_labels

N1 = Score(crates=2, clean_crates=1, true_positives=3, false_positives=1, per_crate=((3, 1, 0),))
N2 = Score(crates=2, clean_crates=2, true_positives=2, false_negatives=1, per_crate=((2, 0, 1),))

CENSUS_N1 = Score(crates=7, true_positives=5, false_positives=5, per_crate=((5, 5, 0),))
CENSUS_N2 = Score(crates=7, clean_crates=7, true_positives=4, per_crate=((4, 0, 0),))

MISSED = Score(crates=9, clean_crates=9, false_negatives=9, per_crate=((0, 0, 9),))


def corpus_scores(total: Score) -> dict[str, Score]:
    # Comme score_corpus : toutes les catégories, plus le total.
    return {**{category: Score() for category in Category}, TOTAL: total}


def measures() -> Measures:
    contact = FirstContact(
        batch="random-2026-12-10",
        measured_on=date(2026, 12, 10),
        detector_version="0.0.1",
        crates=("a", "b"),
        n1=N1,
        n2=N2,
    )
    return Measures(
        first_contacts=[contact],
        n1=corpus_scores(N1),
        n2=corpus_scores(N2),
        census_n1=corpus_scores(CENSUS_N1),
        census_n2=corpus_scores(CENSUS_N2),
        missed_n1=corpus_scores(MISSED),
        missed_n2=corpus_scores(MISSED),
    )


def test_first_contact_batches_come_first_with_their_scores() -> None:
    # La première rencontre est l'estimation honnête : le tableau de bord doit pouvoir la
    # présenter comme le chiffre de référence, le corpus complet étant optimiste.
    results = json.loads(render_results_json(measures()))

    assert list(results) == ["first_contact", "corpus"]
    assert results["first_contact"] == [
        {
            "batch": "random-2026-12-10",
            "measured_on": "2026-12-10",
            "detector_version": "0.0.1",
            "crates": ["a", "b"],
            "n1": score_record(N1),
            "n2": score_record(N2),
        }
    ]


def test_corpus_scores_are_given_by_level_and_category() -> None:
    results = json.loads(render_results_json(measures()))

    assert list(results["corpus"]) == ["n1", "n2"]
    # Même ordre que les tableaux de RESULTS.md : les catégories, puis le total.
    assert list(results["corpus"]["n1"]) == [*Category, TOTAL]
    assert results["corpus"]["n1"][TOTAL] == score_record(N1)
    assert results["corpus"]["n2"][TOTAL] == score_record(N2)


def test_the_file_is_a_readable_diff() -> None:
    text = render_results_json(measures())

    assert text.endswith("}\n")
    assert len(text.splitlines()) > 1


# --- Recensement -------------------------------------------------------------------------------
# Ses crates sont choisies parce que le détecteur y a vu de la crypto. Mélangées au corpus,
# elles changeraient les chiffres publiés sans que le détecteur ait changé.


def label(
    crate: str,
    *,
    batch: str | None = None,
    census: date | None = None,
    missed: date | None = None,
) -> Label:
    return Label(
        crate=crate,
        version="1.0.0",
        checksum="a" * 64,
        category=Category.NO_CRYPTO,
        labeled_on=date(2026, 12, 22),
        used=(),
        batch=batch,
        census=census,
        missed=missed,
    )


def test_the_groups_never_share_a_label() -> None:
    chosen, drawn = label("chosen"), label("drawn", batch="random-2026-12-10")
    counted = label("counted", census=date(2026, 12, 22))
    overlooked = label("overlooked", missed=date(2026, 12, 22))
    labels = [chosen, counted, drawn, overlooked]

    assert select_labels(labels) == [chosen, drawn]
    assert select_labels(labels, batch="random-2026-12-10") == [drawn]
    assert select_labels(labels, group=Group.CENSUS) == [counted]
    assert select_labels(labels, group=Group.MISSED) == [overlooked]


def test_census_has_its_own_section_after_the_corpus() -> None:
    corpus, rest = render_results(measures()).split("## Recensement")
    census, _ = rest.split("## Crates ratées")

    assert "| **total** | 7 |" not in corpus
    assert census.count("| **total** | 7 |") == 2  # un tableau par niveau


def test_missed_crates_have_their_own_section_at_the_end() -> None:
    before, missed = render_results(measures()).split("## Crates ratées")

    assert "| **total** | 9 |" not in before
    assert missed.count("| **total** | 9 |") == 2  # un tableau par niveau


def test_census_and_missed_crates_stay_out_of_the_json_file() -> None:
    # Le tableau de bord affiche la précision du corpus : aucun des deux ne doit y entrer.
    assert list(json.loads(render_results_json(measures()))) == ["first_contact", "corpus"]
