"""Tests de la mesure à la première rencontre.

Le détecteur est corrigé à partir des crates du corpus : ses chiffres sur ces crates sont
donc optimistes (il a « révisé » sur elles). Pour estimer honnêtement ce qu'il vaut sur des
crates inconnues, chaque lot tiré au hasard est mesuré **avant** toute correction, et ces
chiffres sont figés dans `corpus/measures/first_contact.yaml` : un lot déjà mesuré ne peut
pas être remesuré.
"""

from datetime import date
from pathlib import Path

import pytest

from corpus_labels import CORPUS_DIR, Group, load_corpus
from evaluation import Score
from first_contact import (
    FIRST_CONTACT_FILE,
    FirstContact,
    FirstContactError,
    load_first_contacts,
    record_first_contact,
    render_first_contacts,
)
from pqcobs.knowledge import load_knowledge

CONTACT = FirstContact(
    batch="random-2026-12-10",
    measured_on=date(2026, 12, 10),
    detector_version="0.0.1",
    crates=("anyhow", "serde"),
    n1=Score(crates=2, clean_crates=1, true_positives=3, false_positives=1, false_negatives=0),
    n2=Score(crates=2, clean_crates=2, true_positives=2, false_positives=0, false_negatives=1),
)


def test_no_file_means_no_batch_measured(tmp_path: Path) -> None:
    assert load_first_contacts(tmp_path / "first_contact.yaml") == []


def test_recorded_batch_is_read_back(tmp_path: Path) -> None:
    path = tmp_path / "first_contact.yaml"

    record_first_contact(path, CONTACT)

    assert load_first_contacts(path) == [CONTACT]


def test_recorded_batch_keeps_the_counts_of_each_crate(tmp_path: Path) -> None:
    # Le détail par crate est figé avec le lot : son intervalle pourra tenir compte des
    # paquets de faux positifs (bootstrap par crate), comme celui du corpus.
    path = tmp_path / "first_contact.yaml"
    n1 = Score(crates=2, true_positives=3, false_positives=1, per_crate=((3, 0, 0), (0, 1, 0)))

    record_first_contact(path, FirstContact(**{**CONTACT.__dict__, "n1": n1}))

    assert load_first_contacts(path)[0].n1.per_crate == ((3, 0, 0), (0, 1, 0))


def test_batches_accumulate_in_order(tmp_path: Path) -> None:
    path = tmp_path / "first_contact.yaml"
    later = FirstContact(
        batch="random-2027-01-15",
        measured_on=date(2027, 1, 15),
        detector_version="0.1.0",
        crates=("bytes",),
        n1=Score(crates=1, clean_crates=1),
        n2=Score(crates=1, clean_crates=1),
    )

    record_first_contact(path, CONTACT)
    record_first_contact(path, later)

    assert load_first_contacts(path) == [CONTACT, later]


def test_a_measured_batch_is_frozen(tmp_path: Path) -> None:
    # Remesurer un lot après avoir corrigé le détecteur effacerait la mesure honnête.
    path = tmp_path / "first_contact.yaml"
    record_first_contact(path, CONTACT)

    with pytest.raises(FirstContactError, match="déjà mesuré"):
        record_first_contact(path, CONTACT)
    assert load_first_contacts(path) == [CONTACT]


def test_renders_one_row_per_batch() -> None:
    table = render_first_contacts([CONTACT])

    assert table.splitlines() == [
        "| Lot | Mesuré le | Version | Crates | N1 précision | N1 rappel | N1 sans FP "
        "| N2 précision | N2 rappel | N2 sans FP |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
        "| random-2026-12-10 | 2026-12-10 | 0.0.1 | 2 | 0.75 (0.30–0.95) | 1.00 (0.44–1.00) "
        "| 1 | 1.00 (0.34–1.00) | 0.67 (0.21–0.94) | 2 |",
    ]


def test_renders_a_sentence_when_nothing_is_measured() -> None:
    assert render_first_contacts([]) == "Aucun lot mesuré pour l'instant.\n"


def test_real_record_matches_the_labels() -> None:
    # Chaque crate d'un lot mesuré doit garder son étiquette, avec ce lot : on ne retire pas
    # une crate gênante d'un lot après coup.
    # Le recensement est écarté : il peut contenir une autre version d'une crate d'un lot.
    labels = {
        label.crate: label
        for label in load_corpus(CORPUS_DIR, load_knowledge())
        if label.group is Group.CORPUS
    }

    for contact in load_first_contacts(FIRST_CONTACT_FILE):
        for crate in contact.crates:
            assert crate in labels, f"{contact.batch} : étiquette de {crate} absente"
            assert labels[crate].batch == contact.batch, f"{crate} : lot différent"
        batch_members = {name for name, label in labels.items() if label.batch == contact.batch}
        assert batch_members == set(contact.crates), f"{contact.batch} : crates ajoutées après"
