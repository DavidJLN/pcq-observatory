"""Tests du tirage au hasard des lots du corpus.

Un lot tiré au hasard dans la population visée (les crates les plus téléchargées) mesure ce
que vaut le détecteur sur l'écosystème réel, pas seulement sur des cas choisis. Le tirage
doit être :
- reproductible : n'importe qui peut le refaire à partir de la population et du nom du lot ;
- non manipulable : le nom du lot sert de graine, fixé avant de voir le résultat ;
- indépendant de la version de Python : on trie par empreinte SHA-256, sans `random`.
"""

from pathlib import Path

import pytest

from sample import SampleError, draw_sample, read_population

POPULATION = [f"crate-{i}" for i in range(100)]


def test_same_batch_gives_the_same_sample() -> None:
    assert draw_sample(POPULATION, 10, "random-2026-12-10") == draw_sample(
        POPULATION, 10, "random-2026-12-10"
    )


def test_another_batch_gives_another_sample() -> None:
    assert draw_sample(POPULATION, 10, "random-2026-12-10") != draw_sample(
        POPULATION, 10, "random-2027-01-15"
    )


def test_sample_does_not_depend_on_population_order() -> None:
    # Seul le contenu de la population compte, pas l'ordre du classement téléchargé.
    assert draw_sample(POPULATION, 10, "lot") == draw_sample(list(reversed(POPULATION)), 10, "lot")


def test_sample_has_the_requested_size_without_duplicates() -> None:
    sample = draw_sample(POPULATION, 10, "lot")

    assert len(sample) == len(set(sample)) == 10
    assert set(sample) <= set(POPULATION)


def test_excluded_crates_are_never_drawn() -> None:
    # Les crates déjà au corpus sont écartées : le détecteur a été réglé sur elles.
    excluded = set(draw_sample(POPULATION, 10, "lot"))

    sample = draw_sample(POPULATION, 10, "lot", exclude=excluded)

    assert not set(sample) & excluded


def test_known_draw() -> None:
    # Valeur de référence, calculée à part : tri par SHA-256 de « lot:crate ». Protège contre
    # un changement involontaire de la méthode, qui rendrait les tirages passés impossibles à
    # refaire.
    assert draw_sample(POPULATION, 3, "random-2026-12-10") == ["crate-59", "crate-58", "crate-78"]


def test_rejects_a_sample_larger_than_the_population() -> None:
    with pytest.raises(SampleError, match="seulement 2"):
        draw_sample(["a", "b"], 3, "lot")


def test_reads_population_ignoring_comments_and_blank_lines(tmp_path: Path) -> None:
    path = tmp_path / "population.txt"
    path.write_text("# source : crates.io\n\nserde\nsyn  \n", encoding="utf-8")

    assert read_population(path) == ["serde", "syn"]
