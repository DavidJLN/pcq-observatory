"""Tests du chargeur des étiquettes du corpus (phase 0, étape 4).

Le format et les règles d'étiquetage sont décrits dans `corpus/README.md`. Comme pour la base de
connaissances, chaque test écrit une petite étiquette dans un dossier temporaire, puis la modifie
juste assez pour provoquer l'erreur visée.

Le chargeur vit dans `tests/support/corpus_labels.py` et non dans le paquet : c'est un outil de
mesure du détecteur, pas une fonctionnalité livrée aux utilisateurs.
"""

from datetime import date
from pathlib import Path
from textwrap import dedent

import pytest

from corpus_labels import (
    CORPUS_DIR,
    Category,
    CorpusError,
    Group,
    Label,
    Uncertain,
    Usage,
    load_corpus,
)
from pqcobs.knowledge import KnowledgeBase, load_knowledge

CHECKSUM = "a" * 64  # un SHA-256 s'écrit en 64 caractères hexadécimaux

VALID_LABEL = dedent(
    f"""\
    crate: demo
    version: 1.2.3
    checksum: {CHECKSUM}
    category: crypto-user
    labeled_on: 2026-12-09
    used:
      - algorithm: rsa-signature
        evidence: src/lib.rs:12 — rsa::pkcs1v15::SigningKey
      - algorithm: sha-256
        evidence: src/lib.rs:13 — sha2::Sha256
    uncertain:
      - algorithm: sha-512
        reason: "générique sur `D: Digest`"
    notes: étiquette de test
    """
)


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    # La vraie base de connaissances suffit : les étiquettes ne font qu'y citer des identifiants.
    return load_knowledge()


def write_label(
    directory: Path, content: str = VALID_LABEL, filename: str = "demo-1.2.3.yaml"
) -> Path:
    (directory / filename).write_text(content, encoding="utf-8")
    return directory


def replace_line(old: str, new: str) -> str:
    """L'étiquette valide, avec une ligne remplacée (ou supprimée si `new` est vide)."""
    assert old in VALID_LABEL, old  # garde-fou : un remplacement sans effet rendrait le test faux
    return VALID_LABEL.replace(old, new)


# --- Chargement d'une étiquette valide -------------------------------------------------------


def test_loads_a_valid_label(tmp_path: Path, kb: KnowledgeBase) -> None:
    (label,) = load_corpus(write_label(tmp_path), kb)

    assert label == Label(
        crate="demo",
        version="1.2.3",
        checksum=CHECKSUM,
        category=Category.CRYPTO_USER,
        labeled_on=date(2026, 12, 9),
        used=(
            Usage("rsa-signature", "src/lib.rs:12 — rsa::pkcs1v15::SigningKey"),
            Usage("sha-256", "src/lib.rs:13 — sha2::Sha256"),
        ),
        uncertain=(Uncertain("sha-512", "générique sur `D: Digest`"),),
        notes="étiquette de test",
    )
    # Raccourci utilisé par le calcul de précision : l'ensemble des algorithmes vrais.
    assert label.used_ids == frozenset({"rsa-signature", "sha-256"})


def test_optional_fields_can_be_omitted(tmp_path: Path, kb: KnowledgeBase) -> None:
    content = dedent(
        f"""\
        crate: demo
        version: 1.2.3
        checksum: {CHECKSUM}
        category: no-crypto
        labeled_on: 2026-12-09
        used: []
        """
    )

    (label,) = load_corpus(write_label(tmp_path, content), kb)

    assert label.used == ()
    assert label.uncertain == ()
    assert label.notes is None
    assert label.batch is None  # sans lot : crate choisie à la main
    assert label.census is None  # hors recensement


def test_reads_the_batch_of_a_label(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Un lot regroupe des crates mesurées ensemble à leur première rencontre (tirage au hasard).
    content = VALID_LABEL + "batch: random-2026-12-10\n"

    (label,) = load_corpus(write_label(tmp_path, content), kb)

    assert label.batch == "random-2026-12-10"


@pytest.mark.parametrize("batch", ["Random 2026", "lot_1", '""'])
def test_rejects_malformed_batch(tmp_path: Path, kb: KnowledgeBase, batch: str) -> None:
    content = VALID_LABEL + f"batch: {batch}\n"

    with pytest.raises(CorpusError, match="`batch`"):
        load_corpus(write_label(tmp_path, content), kb)


# --- Recensement : des crates choisies parce que le détecteur y a vu de la crypto --------------


def test_reads_the_census_of_a_label(tmp_path: Path, kb: KnowledgeBase) -> None:
    content = VALID_LABEL + "census: 2026-12-22\n"

    (label,) = load_corpus(write_label(tmp_path, content), kb)

    assert label.census == date(2026, 12, 22)


@pytest.mark.parametrize("census", ["décembre", "2026-12-22 10:00:00", '""'])
def test_rejects_census_that_is_not_a_date(tmp_path: Path, kb: KnowledgeBase, census: str) -> None:
    content = VALID_LABEL + f"census: {census}\n"

    with pytest.raises(CorpusError, match="`census`"):
        load_corpus(write_label(tmp_path, content), kb)


def test_rejects_a_label_both_in_a_batch_and_in_the_census(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # Un lot est tiré au hasard et étiqueté à l'aveugle, le recensement ni l'un ni l'autre.
    content = VALID_LABEL + "batch: random-2026-12-10\ncensus: 2026-12-22\n"

    with pytest.raises(CorpusError, match="`batch` et `census`"):
        load_corpus(write_label(tmp_path, content), kb)


# --- Crates ratées : le détecteur n'y a rien vu, une recherche ciblée y a trouvé de la crypto ----


def test_reads_the_missed_date_of_a_label(tmp_path: Path, kb: KnowledgeBase) -> None:
    write_label(tmp_path, VALID_LABEL + "missed: 2026-12-22\n")

    [label] = load_corpus(tmp_path, kb)

    assert label.missed == date(2026, 12, 22)
    assert label.group is Group.MISSED


def test_rejects_missed_that_is_not_a_date(tmp_path: Path, kb: KnowledgeBase) -> None:
    write_label(tmp_path, VALID_LABEL + "missed: oui\n")

    with pytest.raises(CorpusError, match="`missed`"):
        load_corpus(tmp_path, kb)


@pytest.mark.parametrize("other", ["batch: random-2026-12-10", "census: 2026-12-22"])
def test_rejects_a_missed_label_that_is_also_drawn_or_counted(
    tmp_path: Path, kb: KnowledgeBase, other: str
) -> None:
    # Le recensement regroupe les crates détectées : une crate ne peut être détectée et ratée.
    write_label(tmp_path, VALID_LABEL + f"missed: 2026-12-22\n{other}\n")

    with pytest.raises(CorpusError, match="s'excluent"):
        load_corpus(tmp_path, kb)


def test_the_census_may_hold_another_version_of_a_corpus_crate(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # Les deux sont mesurés séparément : aucune crate ne pèse double dans un même tableau.
    write_label(tmp_path)
    newer = replace_line("version: 1.2.3", "version: 1.2.4") + "census: 2026-12-22\n"
    write_label(tmp_path, newer, "demo-1.2.4.yaml")

    labels = load_corpus(tmp_path, kb)

    assert [(label.version, label.census) for label in labels] == [
        ("1.2.3", None),
        ("1.2.4", date(2026, 12, 22)),
    ]


def test_rejects_two_versions_of_the_same_crate_in_the_census(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    census = "census: 2026-12-22\n"
    write_label(tmp_path, VALID_LABEL + census)
    newer = replace_line("version: 1.2.3", "version: 1.2.4") + census
    write_label(tmp_path, newer, "demo-1.2.4.yaml")

    with pytest.raises(CorpusError, match="demo"):
        load_corpus(tmp_path, kb)


def test_labels_are_sorted_by_crate_name(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Ordre stable, indépendant du système de fichiers : les rapports restent reproductibles.
    write_label(tmp_path, VALID_LABEL.replace("crate: demo", "crate: zeta"), "zeta-1.2.3.yaml")
    write_label(tmp_path, VALID_LABEL.replace("crate: demo", "crate: alpha"), "alpha-1.2.3.yaml")

    labels = load_corpus(tmp_path, kb)

    assert [label.crate for label in labels] == ["alpha", "zeta"]


def test_ignores_non_yaml_files(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Le README du corpus vit dans le même dossier que les étiquettes.
    (tmp_path / "README.md").write_text("# Corpus", encoding="utf-8")

    assert load_corpus(write_label(tmp_path), kb)


# --- Identité de la crate --------------------------------------------------------------------


def test_rejects_file_name_not_matching_crate_and_version(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # Le nom de fichier sert d'index pour un humain : il ne doit pas mentir.
    write_label(tmp_path, filename="demo-9.9.9.yaml")

    with pytest.raises(CorpusError, match="demo-9.9.9.yaml"):
        load_corpus(tmp_path, kb)


@pytest.mark.parametrize("version", ["1.2", "v1.2.3", "^1.2.3", "1.2.*"])
def test_rejects_versions_that_are_not_exact(
    tmp_path: Path, kb: KnowledgeBase, version: str
) -> None:
    # Une exigence de version Cargo (`^1.2`, `1.2.*`) désigne plusieurs versions : on doit en
    # étiqueter une seule, sinon le code lu et le code analysé peuvent différer.
    # Nom de fichier neutre : `*` et `^` sont interdits dans les noms de fichiers sous Windows.
    content = replace_line("version: 1.2.3", f'version: "{version}"')
    write_label(tmp_path, content, filename="demo.yaml")

    with pytest.raises(CorpusError, match="version"):
        load_corpus(tmp_path, kb)


def test_accepts_pre_release_versions(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Les crates post-quantiques sont souvent en pré-version (`0.3.0-rc.1`).
    content = replace_line("version: 1.2.3", "version: 0.3.0-rc.1")
    write_label(tmp_path, content, filename="demo-0.3.0-rc.1.yaml")

    (label,) = load_corpus(tmp_path, kb)

    assert label.version == "0.3.0-rc.1"


@pytest.mark.parametrize("checksum", ["abc", "A" * 64, "g" * 64])
def test_rejects_malformed_checksums(tmp_path: Path, kb: KnowledgeBase, checksum: str) -> None:
    # 64 caractères hexadécimaux en minuscules, la forme publiée par l'index crates.io.
    write_label(tmp_path, replace_line(f"checksum: {CHECKSUM}", f"checksum: {checksum}"))

    with pytest.raises(CorpusError, match="checksum"):
        load_corpus(tmp_path, kb)


def test_rejects_two_versions_of_the_same_crate(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Deux versions d'une même crate pèseraient double dans la précision.
    write_label(tmp_path)
    write_label(tmp_path, replace_line("version: 1.2.3", "version: 1.2.4"), "demo-1.2.4.yaml")

    with pytest.raises(CorpusError, match="demo"):
        load_corpus(tmp_path, kb)


# --- Champs obligatoires et vocabulaires -----------------------------------------------------


@pytest.mark.parametrize("line", ["crate: demo", "category: crypto-user", "labeled_on: 2026-12-09"])
def test_rejects_missing_required_field(tmp_path: Path, kb: KnowledgeBase, line: str) -> None:
    write_label(tmp_path, replace_line(line + "\n", ""))

    with pytest.raises(CorpusError, match=line.split(":")[0]):
        load_corpus(tmp_path, kb)


def test_rejects_missing_used_list(tmp_path: Path, kb: KnowledgeBase) -> None:
    # `used: []` est permis (aucune crypto), mais il doit être écrit : un oubli ne doit pas
    # passer pour « aucun algorithme ».
    content = VALID_LABEL.split("used:")[0]

    with pytest.raises(CorpusError, match="used"):
        load_corpus(write_label(tmp_path, content), kb)


def test_rejects_unknown_category(tmp_path: Path, kb: KnowledgeBase) -> None:
    write_label(tmp_path, replace_line("category: crypto-user", "category: crypto"))

    with pytest.raises(CorpusError, match="category"):
        load_corpus(tmp_path, kb)


def test_rejects_labeled_on_that_is_not_a_date(tmp_path: Path, kb: KnowledgeBase) -> None:
    # YAML reconnaît `2026-12-09` comme une date ; `09/12/2026` reste une chaîne ambiguë.
    write_label(tmp_path, replace_line("labeled_on: 2026-12-09", "labeled_on: 09/12/2026"))

    with pytest.raises(CorpusError, match="labeled_on"):
        load_corpus(tmp_path, kb)


def test_rejects_unknown_fields(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Une faute de frappe (`uncertian:`) ferait disparaître une section en silence.
    write_label(tmp_path, replace_line("uncertain:", "uncertian:"))

    with pytest.raises(CorpusError, match="uncertian"):
        load_corpus(tmp_path, kb)


# --- Algorithmes étiquetés -------------------------------------------------------------------


def test_rejects_algorithm_unknown_to_knowledge_base(tmp_path: Path, kb: KnowledgeBase) -> None:
    write_label(tmp_path, replace_line("algorithm: sha-256", "algorithm: sha256"))

    with pytest.raises(CorpusError, match="sha256"):
        load_corpus(tmp_path, kb)


def test_rejects_uncertain_algorithm_unknown_to_knowledge_base(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    write_label(tmp_path, replace_line("algorithm: sha-512", "algorithm: sha512"))

    with pytest.raises(CorpusError, match="sha512"):
        load_corpus(tmp_path, kb)


def test_rejects_duplicate_used_algorithm(tmp_path: Path, kb: KnowledgeBase) -> None:
    write_label(tmp_path, replace_line("algorithm: sha-256", "algorithm: rsa-signature"))

    with pytest.raises(CorpusError, match="rsa-signature"):
        load_corpus(tmp_path, kb)


def test_rejects_algorithm_both_used_and_uncertain(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Un algorithme est soit vrai, soit exclu du calcul : pas les deux.
    write_label(tmp_path, replace_line("algorithm: sha-512", "algorithm: sha-256"))

    with pytest.raises(CorpusError, match="sha-256"):
        load_corpus(tmp_path, kb)


@pytest.mark.parametrize(
    "evidence",
    ["rsa::pkcs1v15::SigningKey", "src/lib.rs — SigningKey", "src/lib.rs:abc — SigningKey"],
)
def test_rejects_evidence_without_location(
    tmp_path: Path, kb: KnowledgeBase, evidence: str
) -> None:
    # Règle 6 : chaque preuve commence par `fichier:ligne`, pour être vérifiable.
    old = "evidence: src/lib.rs:12 — rsa::pkcs1v15::SigningKey"
    write_label(tmp_path, replace_line(old, f"evidence: {evidence}"))

    with pytest.raises(CorpusError, match="evidence"):
        load_corpus(tmp_path, kb)


def test_rejects_uncertain_without_reason(tmp_path: Path, kb: KnowledgeBase) -> None:
    write_label(tmp_path, replace_line('    reason: "générique sur `D: Digest`"\n', ""))

    with pytest.raises(CorpusError, match="reason"):
        load_corpus(tmp_path, kb)


def test_rejects_no_crypto_label_with_algorithms(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Une crate « sans crypto » qui utilise RSA est une étiquette incohérente.
    write_label(tmp_path, replace_line("category: crypto-user", "category: no-crypto"))

    with pytest.raises(CorpusError, match="no-crypto"):
        load_corpus(tmp_path, kb)


def test_malformed_yaml_is_reported_as_corpus_error(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Piège classique : `: ` est interdit dans une valeur sans guillemets.
    write_label(tmp_path, replace_line('reason: "générique sur `D: Digest`"', "reason: D: Digest"))

    with pytest.raises(CorpusError, match=r"demo-1\.2\.3\.yaml"):
        load_corpus(tmp_path, kb)


def test_error_message_names_the_faulty_file(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Avec ~50 fichiers, une erreur doit dire lequel corriger.
    write_label(tmp_path, replace_line("category: crypto-user", "category: crypto"))

    with pytest.raises(CorpusError, match=r"demo-1\.2\.3\.yaml"):
        load_corpus(tmp_path, kb)


# --- Le vrai corpus --------------------------------------------------------------------------


def test_real_corpus_loads(kb: KnowledgeBase) -> None:
    # Toutes les étiquettes de tests/corpus/ respectent le format et citent des algorithmes connus.
    labels = load_corpus(CORPUS_DIR, kb)

    assert labels, "le corpus doit contenir au moins une étiquette"


def test_real_corpus_covers_every_category(kb: KnowledgeBase) -> None:
    # Un corpus sans pièges ni crates sans crypto ne mesurerait pas la précision.
    labels = load_corpus(CORPUS_DIR, kb)

    assert {label.category for label in labels} == set(Category)
