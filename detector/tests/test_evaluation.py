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
from evaluation import (
    Score,
    bootstrap_interval,
    confidence_interval,
    render_markdown,
    score,
    score_corpus,
    score_record,
    wilson_interval,
)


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
        "| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        "| crypto-library | 0 | 0 | 0 | 0 | 0 | — | — |",
        "| crypto-user | 1 | 0 | 1 | 1 | 0 | 0.50 (0.09–0.91) | 1.00 (0.21–1.00) |",
        "| false-positive-trap | 0 | 0 | 0 | 0 | 0 | — | — |",
        "| no-crypto | 1 | 1 | 0 | 0 | 0 | — | — |",
        "| **total** | 2 | 1 | 1 | 1 | 0 | 0.50 (0.09–0.91) | 1.00 (0.21–1.00) |",
    ]


# --- Intervalles de confiance ----------------------------------------------------------------
# Une proportion mesurée sur peu d'éléments est incertaine : 1 détection juste sur 1 ne prouve
# pas une précision de 100 %. L'intervalle de Wilson (à 95 %) reste dans [0, 1] et reste
# valable près de 0 et de 1, là où l'intervalle « classique » p ± 1,96·√(p(1−p)/n) donnerait
# [1, 1] pour 5 sur 5. Valeurs de référence calculées à la main.


@pytest.mark.parametrize(
    ("successes", "total", "expected"),
    [
        (1, 2, (0.0945, 0.9055)),
        (1, 1, (0.2065, 1.0)),
        (76, 79, (0.8942, 0.9870)),
        (0, 5, (0.0, 0.4345)),
    ],
)
def test_wilson_interval(successes: int, total: int, expected: tuple[float, float]) -> None:
    low, high = wilson_interval(successes, total)

    assert low == pytest.approx(expected[0], abs=1e-3)
    assert high == pytest.approx(expected[1], abs=1e-3)


def test_wilson_interval_is_undefined_without_observation() -> None:
    assert wilson_interval(0, 0) is None


# --- Intervalle par crate (bootstrap) --------------------------------------------------------
# Wilson suppose les détections indépendantes. Elles ne le sont pas : les faux positifs de N1
# viennent par paquets d'une même crate (dépendre de `rustls` en fait annoncer une quinzaine
# d'un coup). Le bootstrap par crate tire des crates au hasard, avec remise, et recalcule le
# ratio à chaque tirage : la dispersion de ces ratios mesure l'incertitude réelle, paquets
# compris (constat J8 de l'audit).


def test_bootstrap_is_reproducible() -> None:
    # Graine fixe : RESULTS.md, vérifié par `pytest -m corpus`, doit rester stable.
    clusters = [(3, 4), (0, 6), (5, 5), (1, 3)]

    assert bootstrap_interval(clusters) == bootstrap_interval(clusters)


def test_bootstrap_widens_the_interval_when_errors_come_in_packets() -> None:
    # 9 crates entièrement justes, 1 crate avec 50 faux positifs d'un coup : selon que le
    # tirage la prend ou non, la précision va du simple au double. Wilson n'en voit rien.
    clusters = [(5, 5)] * 9 + [(0, 50)]

    low, high = bootstrap_interval(clusters)
    wilson_low, wilson_high = wilson_interval(45, 95)

    assert high - low > 2 * (wilson_high - wilson_low)


def test_bootstrap_agrees_with_wilson_for_independent_observations() -> None:
    # Une observation par crate : rien n'est groupé, les deux méthodes se rejoignent.
    clusters = [(1, 1)] * 50 + [(0, 1)] * 50

    low, high = bootstrap_interval(clusters)

    assert low == pytest.approx(wilson_interval(50, 100)[0], abs=0.03)
    assert high == pytest.approx(wilson_interval(50, 100)[1], abs=0.03)


def test_bootstrap_is_undefined_without_observation() -> None:
    assert bootstrap_interval([(0, 0), (0, 0)]) is None


def test_published_interval_is_the_widest_of_both() -> None:
    # Avec une seule crate, le bootstrap retire toujours la même : il s'effondre en un point
    # (5 sur 5 → [1, 1]). Wilson couvre alors le petit nombre d'observations.
    assert confidence_interval([(5, 5)]) == wilson_interval(5, 5)
    # Avec des paquets, c'est le bootstrap qui l'emporte.
    clusters = [(5, 5)] * 9 + [(0, 50)]
    assert confidence_interval(clusters) == bootstrap_interval(clusters)


def test_score_keeps_the_counts_of_each_crate() -> None:
    # Le détail par crate (VP, FP, FN) suit les additions : c'est ce que le bootstrap tire.
    # Il n'entre pas dans l'égalité de deux scores, qui reste celle des compteurs.
    a = score(make_label("a", used=("hmac",)), {"hmac", "sha-1"})
    b = score(make_label("b", used=("sha-256",)), set())

    assert (a + b).per_crate == ((1, 1, 0), (0, 0, 1))
    assert a + b == Score(
        crates=2, clean_crates=1, true_positives=1, false_positives=1, false_negatives=1
    )


def test_table_uses_the_per_crate_interval() -> None:
    results = [(make_label(f"ok{i}", used=("hmac",)), {"hmac"}) for i in range(9)]
    noisy = {f"x{i}" for i in range(20)}
    results.append((make_label("noisy", used=("hmac",)), {"hmac", *noisy}))

    total = render_markdown(score_corpus(results)).splitlines()[-1]

    tp, detected = 10, 30
    clusters = [(1, 1)] * 9 + [(1, 21)]
    low, high = confidence_interval(clusters)
    assert total.endswith(f"| {tp / detected:.2f} ({low:.2f}–{high:.2f}) | 1.00 (0.72–1.00) |")
    assert (low, high) != pytest.approx(wilson_interval(tp, detected))


# --- Version machine des scores (tableau de bord) ---------------------------------------------
# Le tableau de bord affiche la précision à côté des statuts : il lit les mêmes chiffres que
# RESULTS.md, en JSON. Les ratios sont arrondis à 4 décimales : le fichier est commité, et des
# chiffres au-delà ne diraient rien de plus qu'un intervalle large de plusieurs centièmes.


def test_score_record_has_counts_ratios_and_intervals() -> None:
    clusters = [(3, 4), (1, 1)]
    s = Score(
        crates=2,
        clean_crates=1,
        true_positives=4,
        false_positives=1,
        false_negatives=2,
        per_crate=((3, 1, 2), (1, 0, 0)),
    )

    record = score_record(s)

    low, high = confidence_interval(clusters)
    assert record == {
        "crates": 2,
        "clean_crates": 1,
        "true_positives": 4,
        "false_positives": 1,
        "false_negatives": 2,
        "precision": 0.8,
        "precision_interval": [round(low, 4), round(high, 4)],
        "recall": round(4 / 6, 4),
        "recall_interval": [round(x, 4) for x in confidence_interval([(3, 5), (1, 1)])],
    }


def test_score_record_keeps_undefined_ratios_null() -> None:
    # 0 / 0 n'est pas 0 : un ratio indéfini reste nul (null en JSON), comme le « — » du
    # tableau, et le tableau de bord ne peut pas l'afficher comme une précision nulle.
    record = score_record(Score(crates=3, clean_crates=3))

    assert record["precision"] is None
    assert record["precision_interval"] is None
    assert record["recall"] is None
    assert record["recall_interval"] is None
