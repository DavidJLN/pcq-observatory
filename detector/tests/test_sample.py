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

from sample import SampleError, crypto_stratum, draw_sample, latest_stable, read_population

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


# --- Sous-population « crypto » --------------------------------------------------------------
# La plupart des crates populaires n'ont aucune crypto : un tirage uniforme n'en contient
# presque pas. On tire donc aussi dans la sous-population des crates qui dépendent d'une crate
# de la base de connaissances. Elle se calcule depuis l'index de crates.io (une ligne JSON par
# version publiée), sans le détecteur : la mesure reste indépendante de l'outil mesuré.


def version(vers: str, deps: list[dict] | None = None, yanked: bool = False) -> dict:
    """Une entrée de l'index crates.io (format réduit aux champs utilisés)."""
    return {"vers": vers, "deps": deps or [], "yanked": yanked}


def dep(name: str, kind: str | None = "normal", package: str | None = None) -> dict:
    entry = {"name": name, "kind": kind, "optional": False}
    if package is not None:
        entry["package"] = package
    return entry


def test_latest_stable_skips_yanked_and_pre_releases() -> None:
    records = [
        version("1.2.0"),
        version("1.10.0"),
        version("2.0.0-rc.1"),
        version("1.11.0", yanked=True),
    ]

    assert latest_stable(records)["vers"] == "1.10.0"  # 1.10 > 1.2 : comparaison numérique


def test_latest_stable_is_none_without_stable_version() -> None:
    assert latest_stable([version("0.1.0-alpha"), version("0.2.0", yanked=True)]) is None


def test_stratum_keeps_crates_depending_on_the_knowledge_base() -> None:
    index = {
        "uses-sha2": [version("1.0.0", [dep("sha2"), dep("serde")])],
        "optional-ring": [version("1.0.0", [{**dep("ring"), "optional": True}])],
        "no-crypto": [version("1.0.0", [dep("serde")])],
    }

    stratum = crypto_stratum(["no-crypto", "uses-sha2", "optional-ring"], index, {"sha2", "ring"})

    # Ordre de la population conservé ; une dépendance optionnelle compte aussi.
    assert stratum == ["uses-sha2", "optional-ring"]


def test_stratum_ignores_dev_and_build_dependencies() -> None:
    # Ni les dépendances de développement (tests, exemples) ni celles du script de construction
    # (`build.rs`, exécuté à la compilation) ne sont livrées : même règle que N1 et N2 (J3).
    index = {
        "tests-only": [version("1.0.0", [dep("sha2", kind="dev")])],
        "build-only": [version("1.0.0", [dep("aes", kind="build")])],
    }

    assert crypto_stratum(["tests-only", "build-only"], index, {"sha2", "aes"}) == []


def test_stratum_follows_renamed_dependencies() -> None:
    # `md5 = { package = "md-5" }` : l'index garde l'alias dans `name`, le vrai nom dans `package`.
    index = {
        "renamed": [version("1.0.0", [dep("md5", package="md-5")])],
        "homonym": [version("1.0.0", [dep("md5")])],  # la crate `md5`, absente de la base
    }

    assert crypto_stratum(["renamed", "homonym"], index, {"md-5"}) == ["renamed"]


def test_stratum_includes_crates_of_the_knowledge_base_themselves() -> None:
    index = {"sha2": [version("0.11.0", [dep("digest")])]}

    assert crypto_stratum(["sha2"], index, {"sha2"}) == ["sha2"]


def test_stratum_looks_at_the_latest_stable_version_only() -> None:
    # Une ancienne version dépendait de ring ; la dernière non : la crate n'est plus concernée.
    index = {"moved-on": [version("1.0.0", [dep("ring")]), version("2.0.0", [dep("serde")])]}

    assert crypto_stratum(["moved-on"], index, {"ring"}) == []
