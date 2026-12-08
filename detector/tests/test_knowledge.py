"""Tests du chargeur de la base de connaissances (phase 0, étape 1).

La base de connaissances est faite de deux fichiers YAML :
- `algorithms.yaml` : catalogue des algorithmes, chacun classé une seule fois ;
- `crates.yaml`     : crates → identifiants d'algorithmes (références vers le catalogue).

Ces tests n'utilisent pas la vraie base (remplie à l'étape 2) : chacun écrit une petite base
dans un dossier temporaire (`tmp_path`, fourni par pytest), puis la modifie juste assez pour
provoquer l'erreur visée. Ainsi, chaque test montre la règle qu'il vérifie et rien d'autre.
"""

from pathlib import Path
from textwrap import dedent

import pytest

from pqcobs.knowledge import (
    Algorithm,
    Classification,
    Crate,
    CrateKind,
    KnowledgeBase,
    KnowledgeError,
    Primitive,
    load_knowledge,
)

# --- Base minimale valide, point de départ de tous les tests --------------------------------

VALID_ALGORITHMS = dedent(
    """\
    - id: rsa-signature
      name: RSA (signature)
      family: RSA
      primitive: signature
      classification: quantum-vulnerable
      standard: FIPS 186-5

    - id: rsa-encryption
      name: RSA (chiffrement)
      family: RSA
      primitive: pke
      classification: quantum-vulnerable

    - id: ml-kem-768
      name: ML-KEM-768
      family: ML-KEM
      primitive: kem
      classification: quantum-resistant
      standard: FIPS 203
    """
)

VALID_CRATES = dedent(
    """\
    - name: rsa
      kind: dedicated
      algorithms: [rsa-signature, rsa-encryption]

    - name: ml-kem
      kind: dedicated
      algorithms: [ml-kem-768]
    """
)


def write_knowledge(
    directory: Path,
    algorithms: str = VALID_ALGORITHMS,
    crates: str = VALID_CRATES,
) -> Path:
    """Écrit une base de connaissances dans `directory` et renvoie ce dossier."""
    (directory / "algorithms.yaml").write_text(algorithms, encoding="utf-8")
    (directory / "crates.yaml").write_text(crates, encoding="utf-8")
    return directory


# --- Chargement d'une base valide ------------------------------------------------------------


def test_loads_algorithms_indexed_by_id(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert isinstance(kb, KnowledgeBase)
    assert set(kb.algorithms) == {"rsa-signature", "rsa-encryption", "ml-kem-768"}
    assert kb.algorithms["ml-kem-768"] == Algorithm(
        id="ml-kem-768",
        name="ML-KEM-768",
        family="ML-KEM",
        primitive=Primitive.KEM,
        classification=Classification.QUANTUM_RESISTANT,
        standard="FIPS 203",
    )


def test_standard_is_optional(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert kb.algorithms["rsa-encryption"].standard is None


def test_loads_crates_indexed_by_name(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert set(kb.crates) == {"rsa", "ml-kem"}
    assert kb.crates["rsa"] == Crate(
        name="rsa",
        kind=CrateKind.DEDICATED,
        algorithms=("rsa-signature", "rsa-encryption"),
    )


# --- Vocabulaires contrôlés ------------------------------------------------------------------
# Une faute de frappe (« quantum-vulnerabel ») ne doit jamais passer en silence : elle
# fausserait toutes les statistiques en aval.


def test_accepts_classically_broken(tmp_path: Path) -> None:
    # MD5, SHA-1… sont cassés sans ordinateur quantique : ils ont leur propre classe.
    algorithms = VALID_ALGORITHMS + dedent(
        """\

        - id: md5
          name: MD5
          family: MD5
          primitive: hash
          classification: classically-broken
        """
    )

    kb = load_knowledge(write_knowledge(tmp_path, algorithms=algorithms))

    assert kb.algorithms["md5"].classification is Classification.CLASSICALLY_BROKEN


def test_rejects_unknown_classification(tmp_path: Path) -> None:
    algorithms = VALID_ALGORITHMS.replace(
        "classification: quantum-resistant", "classification: quantum-proof"
    )

    with pytest.raises(KnowledgeError, match="quantum-proof"):
        load_knowledge(write_knowledge(tmp_path, algorithms=algorithms))


def test_rejects_unknown_primitive(tmp_path: Path) -> None:
    # « encryption » n'est pas dans le vocabulaire CycloneDX : le bon terme est « pke ».
    algorithms = VALID_ALGORITHMS.replace("primitive: pke", "primitive: encryption")

    with pytest.raises(KnowledgeError, match="encryption"):
        load_knowledge(write_knowledge(tmp_path, algorithms=algorithms))


def test_rejects_unknown_crate_kind(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace("kind: dedicated", "kind: library", 1)

    with pytest.raises(KnowledgeError, match="library"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


# --- Champs obligatoires ---------------------------------------------------------------------


def test_rejects_algorithm_missing_required_field(tmp_path: Path) -> None:
    algorithms = VALID_ALGORITHMS.replace("  family: ML-KEM\n", "")

    with pytest.raises(KnowledgeError, match="family"):
        load_knowledge(write_knowledge(tmp_path, algorithms=algorithms))


def test_rejects_crate_without_algorithms(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace("algorithms: [ml-kem-768]", "algorithms: []")

    with pytest.raises(KnowledgeError, match="ml-kem"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


# --- Unicité ---------------------------------------------------------------------------------
# Indexer par identifiant écraserait silencieusement un doublon : on le refuse explicitement.


def test_rejects_duplicate_algorithm_id(tmp_path: Path) -> None:
    algorithms = VALID_ALGORITHMS.replace("id: rsa-encryption", "id: rsa-signature")

    with pytest.raises(KnowledgeError, match="rsa-signature"):
        load_knowledge(write_knowledge(tmp_path, algorithms=algorithms))


def test_rejects_duplicate_crate_name(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace("name: ml-kem", "name: rsa")

    with pytest.raises(KnowledgeError, match="rsa"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


# --- Intégrité référentielle -----------------------------------------------------------------
# Équivalent d'une clé étrangère en base de données : une crate ne peut citer qu'un
# algorithme présent dans le catalogue.


def test_rejects_crate_referencing_unknown_algorithm(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace("[ml-kem-768]", "[ml-kem-1024]")

    with pytest.raises(KnowledgeError, match="ml-kem-1024"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))
