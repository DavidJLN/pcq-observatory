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
    Symbol,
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


# --- Symboles (N2) ---------------------------------------------------------------------------
# `symbols` relie un chemin du code (relatif à la racine de la crate) aux algorithmes qu'il
# désigne. C'est ce qui permet à N2 d'être plus précis que N1 : `rsa::pkcs1v15::SigningKey`
# désigne la signature RSA, pas le chiffrement. Champ facultatif : une crate sans symboles
# n'est détectée qu'au niveau N1.

CRATES_WITH_SYMBOLS = VALID_CRATES.replace(
    "  algorithms: [rsa-signature, rsa-encryption]\n",
    # Pas de `dedent` ici : il retirerait aussi l'indentation de deux espaces que YAML exige
    # sous l'entrée `- name: rsa`.
    "  algorithms: [rsa-signature, rsa-encryption]\n"
    "  symbols:\n"
    "    pkcs1v15::SigningKey: [rsa-signature]\n"
    "    Oaep: [rsa-encryption]\n"
    "    RsaPrivateKey: [rsa-signature, rsa-encryption]\n",
)


def test_symbols_are_optional(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert kb.crates["rsa"].symbols == ()


def test_loads_symbols_in_file_order(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path, crates=CRATES_WITH_SYMBOLS))

    assert kb.crates["rsa"].symbols == (
        Symbol("pkcs1v15::SigningKey", ("rsa-signature",)),
        Symbol("Oaep", ("rsa-encryption",)),
        Symbol("RsaPrivateKey", ("rsa-signature", "rsa-encryption")),
    )


def test_rejects_symbol_without_algorithms(tmp_path: Path) -> None:
    crates = CRATES_WITH_SYMBOLS.replace("Oaep: [rsa-encryption]", "Oaep: []")

    with pytest.raises(KnowledgeError, match="Oaep"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


def test_rejects_symbol_algorithm_not_provided_by_the_crate(tmp_path: Path) -> None:
    # Plus strict qu'une simple référence au catalogue : `ml-kem-768` existe bien, mais la crate
    # `rsa` ne le fournit pas. Un symbole ne peut désigner qu'un algorithme de sa propre crate,
    # ce qui garde N1 et N2 cohérents (N2 affine N1, il ne le contredit pas).
    crates = CRATES_WITH_SYMBOLS.replace("Oaep: [rsa-encryption]", "Oaep: [ml-kem-768]")

    with pytest.raises(KnowledgeError, match="ml-kem-768"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


def test_symbol_may_name_several_algorithms_together(tmp_path: Path) -> None:
    # Une liste veut dire « l'un de ces algorithmes » ; `all` veut dire « tous à la fois ».
    crates = CRATES_WITH_SYMBOLS.replace(
        "RsaPrivateKey: [rsa-signature, rsa-encryption]",
        "RsaPrivateKey: {all: [rsa-signature, rsa-encryption]}",
    )

    symbols = load_knowledge(write_knowledge(tmp_path, crates=crates)).crates["rsa"].symbols

    assert [symbol.together for symbol in symbols] == [False, False, True]
    assert symbols[2].algorithms == ("rsa-signature", "rsa-encryption")


def test_rejects_symbol_with_another_key_than_all(tmp_path: Path) -> None:
    crates = CRATES_WITH_SYMBOLS.replace("Oaep: [rsa-encryption]", "Oaep: {any: [rsa-encryption]}")

    with pytest.raises(KnowledgeError, match="Oaep"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


def test_rejects_symbols_that_are_not_a_mapping(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace(
        "  algorithms: [ml-kem-768]\n", "  algorithms: [ml-kem-768]\n  symbols: [MlKem768]\n"
    )

    with pytest.raises(KnowledgeError, match="symbols"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


# --- Nom de la bibliothèque (`lib`) ----------------------------------------------------------
# Dans le code, une crate s'appelle par le nom de sa bibliothèque. Par défaut, c'est le nom du
# paquet, tirets remplacés par des soulignés (`ml-kem` → `ml_kem`) ; un paquet peut en déclarer
# un autre dans son `[lib] name` (`md-5` → `md5`). Le champ `lib` de la base le note.


def test_rust_name_defaults_to_package_name_with_underscores(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert kb.crates["ml-kem"].lib is None
    assert kb.crates["ml-kem"].rust_name == "ml_kem"


def test_lib_overrides_rust_name(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace("- name: ml-kem\n", "- name: ml-kem\n  lib: mlkem\n")

    assert load_knowledge(write_knowledge(tmp_path, crates=crates)).crates["ml-kem"].rust_name == (
        "mlkem"
    )


def test_rejects_non_textual_lib(tmp_path: Path) -> None:
    crates = VALID_CRATES.replace("- name: ml-kem\n", "- name: ml-kem\n  lib: 5\n")

    with pytest.raises(KnowledgeError, match="lib"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


# --- Features qui compilent un algorithme (`features`) ---------------------------------------
# Une crate peut ne compiler un algorithme que si une de ses features est activée : `p256`
# n'implémente ECDH qu'avec la feature `ecdh`, absente des features par défaut. Le champ
# `features` le note (algorithme → feature) ; un algorithme absent est toujours compilé.

CRATES_WITH_FEATURES = VALID_CRATES.replace(
    "  algorithms: [rsa-signature, rsa-encryption]\n",
    "  algorithms: [rsa-signature, rsa-encryption]\n  features:\n    rsa-encryption: encrypt\n",
)


def test_features_are_optional(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert kb.crates["rsa"].feature_of("rsa-encryption") is None


def test_loads_the_feature_that_compiles_an_algorithm(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path, crates=CRATES_WITH_FEATURES))

    assert kb.crates["rsa"].feature_of("rsa-encryption") == "encrypt"
    assert kb.crates["rsa"].feature_of("rsa-signature") is None


def test_rejects_feature_of_an_algorithm_not_provided_by_the_crate(tmp_path: Path) -> None:
    crates = CRATES_WITH_FEATURES.replace("rsa-encryption: encrypt", "ml-kem-768: encrypt")

    with pytest.raises(KnowledgeError, match="ml-kem-768"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


def test_rejects_non_textual_feature(tmp_path: Path) -> None:
    crates = CRATES_WITH_FEATURES.replace("rsa-encryption: encrypt", "rsa-encryption: [encrypt]")

    with pytest.raises(KnowledgeError, match="features"):
        load_knowledge(write_knowledge(tmp_path, crates=crates))


# --- Composantes des hybrides ----------------------------------------------------------------
# Un hybride garde son identifiant propre (sa construction, son standard), mais déclare les
# échanges de clé qu'il combine. L'entrepôt pourra ainsi regrouper TLS et SSH par composantes.

X25519 = dedent(
    """\

    - id: x25519
      name: X25519
      family: X25519
      primitive: key-agree
      classification: quantum-vulnerable
    """
)


def hybrid(components: str, classification: str = "hybrid") -> str:
    """Catalogue valide + X25519 + un hybride `x25519-mlkem768` aux composantes données."""
    return (
        VALID_ALGORITHMS
        + X25519
        + dedent(
            f"""\

            - id: x25519-mlkem768
              name: X25519MLKEM768
              family: Hybrid ML-KEM
              primitive: kem
              classification: {classification}
            """
        )
        + (f"  components: {components}\n" if components else "")
    )


def test_hybrid_lists_its_components(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path, algorithms=hybrid("[x25519, ml-kem-768]")))

    assert kb.algorithms["x25519-mlkem768"].components == ("x25519", "ml-kem-768")


def test_components_may_be_declared_before_being_defined(tmp_path: Path) -> None:
    # L'ordre du fichier est libre : on vérifie les références une fois tout chargé.
    algorithms = hybrid("[x25519, ml-kem-768]")
    hybrid_entry = algorithms[algorithms.index("- id: x25519-mlkem768") :]
    reordered = hybrid_entry + "\n" + algorithms[: algorithms.index("- id: x25519-mlkem768")]

    kb = load_knowledge(write_knowledge(tmp_path, algorithms=reordered))

    assert kb.algorithms["x25519-mlkem768"].components == ("x25519", "ml-kem-768")


def test_other_algorithms_have_no_components(tmp_path: Path) -> None:
    kb = load_knowledge(write_knowledge(tmp_path))

    assert kb.algorithms["ml-kem-768"].components == ()


@pytest.mark.parametrize("components", ["", "[ml-kem-768]"])
def test_rejects_hybrid_without_two_components(tmp_path: Path, components: str) -> None:
    with pytest.raises(KnowledgeError, match="au moins deux composantes"):
        load_knowledge(write_knowledge(tmp_path, algorithms=hybrid(components)))


def test_rejects_components_on_a_non_hybrid(tmp_path: Path) -> None:
    algorithms = hybrid("[x25519, ml-kem-768]", classification="quantum-resistant")

    with pytest.raises(KnowledgeError, match="réservées aux hybrides"):
        load_knowledge(write_knowledge(tmp_path, algorithms=algorithms))


def test_rejects_unknown_component(tmp_path: Path) -> None:
    with pytest.raises(KnowledgeError, match="composante inconnue 'x448'"):
        load_knowledge(write_knowledge(tmp_path, algorithms=hybrid("[x448, ml-kem-768]")))


@pytest.mark.parametrize(
    ("components", "missing"),
    [
        ("[x25519, rsa-encryption]", "quantum-resistant"),  # rien de post-quantique
        ("[ml-kem-768, ml-kem-768]", "quantum-vulnerable"),  # rien de classique
    ],
)
def test_rejects_hybrid_that_does_not_mix_both_worlds(
    tmp_path: Path, components: str, missing: str
) -> None:
    with pytest.raises(KnowledgeError, match=f"aucune composante {missing}"):
        load_knowledge(write_knowledge(tmp_path, algorithms=hybrid(components)))
