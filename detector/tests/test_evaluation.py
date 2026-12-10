"""Tests du calcul de précision et de rappel (phase 1, étape 3).

Pour une crate, on compare l'ensemble des algorithmes détectés à l'ensemble étiqueté :
- vrai positif (VP)  : détecté et réellement utilisé ;
- faux positif (FP)  : détecté mais pas utilisé ;
- faux négatif (FN)  : utilisé mais pas détecté.
précision = VP / (VP + FP), rappel = VP / (VP + FN).

Sur plusieurs crates, on additionne les VP, FP et FN avant de diviser (« micro-moyenne ») :
chaque algorithme pèse pareil, qu'il vienne d'une petite crate ou d'une grosse.

On compte aussi les crates « propres », sans aucun faux positif. Une crate sans crypto (ou un
piège) bien traitée ne pèse rien dans la précision (0 détection, ratio indéfini) : ce compteur
rend visible le fait de n'y avoir rien inventé.
"""

from datetime import date

import pytest

from corpus_labels import Category, Label, Uncertain, Usage
from evaluation import Score, render_markdown, score, score_corpus


def make_label(
    crate: str = "demo",
    category: Category = Category.CRYPTO_USER,
    used: tuple[str, ...] = (),
    uncertain: tuple[str, ...] = (),
) -> Label:
    return Label(
        crate=crate,
        version="1.0.0",
        checksum="a" * 64,
        category=category,
        labeled_on=date(2026, 12, 9),
        used=tuple(Usage(algorithm, "src/lib.rs:1 — test") for algorithm in used),
        uncertain=tuple(Uncertain(algorithm, "test") for algorithm in uncertain),
    )


# --- Une crate -------------------------------------------------------------------------------


def test_counts_true_false_positives_and_false_negatives() -> None:
    label = make_label(used=("rsa-signature", "sha-256"))

    result = score(label, detected={"rsa-signature", "rsa-encryption"})

    assert result == Score(crates=1, true_positives=1, false_positives=1, false_negatives=1)
    assert result.clean_crates == 0
    assert result.precision == 0.5
    assert result.recall == 0.5


def test_uncertain_algorithms_are_ignored() -> None:
    # Règle 7 du corpus : un algorithme `uncertain` n'est ni vrai ni faux.
    label = make_label(used=("hmac",), uncertain=("sha-512",))

    result = score(label, detected={"hmac", "sha-512"})

    assert result == Score(
        crates=1, clean_crates=1, true_positives=1, false_positives=0, false_negatives=0
    )


def test_precision_is_undefined_without_detection() -> None:
    # 0 / 0 n'est pas 0 : ne rien détecter n'est pas « se tromper à 100 % ».
    result = score(make_label(category=Category.NO_CRYPTO), detected=set())

    assert result.precision is None
    assert result.recall is None


def test_crate_without_detection_is_clean() -> None:
    assert score(make_label(category=Category.NO_CRYPTO), detected=set()).clean_crates == 1


def test_detection_on_no_crypto_crate_is_a_false_positive() -> None:
    result = score(make_label(category=Category.NO_CRYPTO), detected={"sha-256"})

    assert result.false_positives == 1
    assert result.clean_crates == 0
    assert result.precision == 0.0
    assert result.recall is None


# --- Plusieurs crates ------------------------------------------------------------------------


def test_scores_add_up_by_category_and_in_total() -> None:
    results = [
        (make_label("a", Category.CRYPTO_USER, used=("hmac",)), {"hmac", "sha-1"}),
        (make_label("b", Category.CRYPTO_USER, used=("x25519",)), {"x25519"}),
        (make_label("c", Category.NO_CRYPTO), set()),
    ]

    scores = score_corpus(results)

    assert scores[Category.CRYPTO_USER] == Score(
        crates=2, clean_crates=1, true_positives=2, false_positives=1, false_negatives=0
    )
    assert scores[Category.NO_CRYPTO] == Score(crates=1, clean_crates=1)
    assert scores["total"] == Score(crates=3, clean_crates=2, true_positives=2, false_positives=1)
    # Micro-moyenne : 2 VP sur 3 détections.
    assert scores["total"].precision == pytest.approx(2 / 3)


def test_every_category_appears_even_when_empty() -> None:
    # Le tableau publié garde toujours la même forme, même si une catégorie est vide.
    scores = score_corpus([])

    assert set(scores) == {*Category, "total"}
    assert scores["total"] == Score()


# --- Rendu publié ----------------------------------------------------------------------------


def test_renders_markdown_table() -> None:
    results = [
        (make_label("a", Category.CRYPTO_USER, used=("hmac",)), {"hmac", "sha-1"}),
        (make_label("c", Category.NO_CRYPTO), set()),
    ]

    table = render_markdown(score_corpus(results))

    assert table.splitlines() == [
        "| Catégorie | Crates | Sans FP | VP | FP | FN | Précision | Rappel |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        "| crypto-library | 0 | 0 | 0 | 0 | 0 | — | — |",
        "| crypto-user | 1 | 0 | 1 | 1 | 0 | 0.50 | 1.00 |",
        "| false-positive-trap | 0 | 0 | 0 | 0 | 0 | — | — |",
        "| no-crypto | 1 | 1 | 0 | 0 | 0 | — | — |",
        "| **total** | 2 | 1 | 1 | 1 | 0 | 0.50 | 1.00 |",
    ]
