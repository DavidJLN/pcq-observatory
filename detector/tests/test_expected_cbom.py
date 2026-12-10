"""Tests du CBOM cible écrit à la main (phase 0, étape 3).

`fixtures/demo-signer/` est une crate Rust minuscule et réelle (elle compile). Son CBOM attendu,
`expected.cbom.json`, est écrit à la main : il fixe la forme exacte de ce que `cbom.py` produit.
`test_cbom.py` vérifie que la sortie lui est identique.

Ici, on vérifie deux choses sur ce fichier :
1. il est valide selon le schéma officiel CycloneDX 1.7 ;
2. il est cohérent avec la base de connaissances (noms, primitives, classifications…).
"""

from pathlib import Path
from typing import Any

import pytest
from jsonschema.exceptions import ValidationError

from cyclonedx_schema import cyclonedx_validator, load_json, registry_families
from pqcobs.knowledge import load_knowledge

TESTS_DIR = Path(__file__).parent
EXPECTED_CBOM = TESTS_DIR / "fixtures" / "demo-signer" / "expected.cbom.json"

# Préfixe de nos propriétés : CycloneDX recommande un espace de noms par outil pour éviter les
# collisions entre outils qui enrichissent le même BOM.
PROPERTY_PREFIX = "pqcobs:"


# --- Outils ----------------------------------------------------------------------------------


def properties_of(component: dict[str, Any]) -> dict[str, str]:
    """Nos propriétés `pqcobs:*` d'un composant, sous forme de dictionnaire sans le préfixe."""
    return {
        prop["name"].removeprefix(PROPERTY_PREFIX): prop["value"]
        for prop in component.get("properties", [])
        if prop["name"].startswith(PROPERTY_PREFIX)
    }


def crypto_assets(cbom: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in cbom["components"] if c["type"] == "cryptographic-asset"]


# --- 1. Validité selon le schéma officiel ----------------------------------------------------


def test_expected_cbom_is_valid_cyclonedx_1_7() -> None:
    cbom = load_json(EXPECTED_CBOM)

    assert cbom["specVersion"] == "1.7"
    cyclonedx_validator().validate(cbom)


def test_validator_really_rejects_invalid_documents() -> None:
    # « Tester le test » : sans ce garde-fou, un validateur mal configuré (références non
    # résolues, mauvais schéma) pourrait tout accepter et le test ci-dessus passerait à tort.
    cbom = load_json(EXPECTED_CBOM)
    asset = crypto_assets(cbom)[0]
    asset["cryptoProperties"]["algorithmProperties"]["primitive"] = "not-a-primitive"

    with pytest.raises(ValidationError):
        cyclonedx_validator().validate(cbom)


# --- 2. Cohérence avec la base de connaissances ----------------------------------------------


def test_crypto_assets_match_knowledge_base() -> None:
    kb = load_knowledge()
    families = registry_families()

    assets = crypto_assets(load_json(EXPECTED_CBOM))
    assert assets, "le CBOM cible doit contenir des algorithmes"

    for asset in assets:
        props = properties_of(asset)
        algorithm = kb.algorithms[props["knowledge-id"]]
        algorithm_props = asset["cryptoProperties"]["algorithmProperties"]

        assert asset["bom-ref"] == f"crypto/algorithm/{algorithm.id}"
        assert asset["name"] == algorithm.name
        assert asset["cryptoProperties"]["assetType"] == "algorithm"
        assert algorithm_props["primitive"] == algorithm.primitive
        assert props["classification"] == algorithm.classification
        # `algorithmFamily` n'est émis que si la famille est dans le registre officiel.
        if algorithm.family in families:
            assert algorithm_props["algorithmFamily"] == algorithm.family
        else:
            assert "algorithmFamily" not in algorithm_props


def test_libraries_provide_exactly_their_known_algorithms() -> None:
    # La relation `provides` (bibliothèque → algorithmes) recopie la base de connaissances :
    # c'est la déduction du niveau N1.
    kb = load_knowledge()
    cbom = load_json(EXPECTED_CBOM)

    libraries = {c["bom-ref"]: c for c in cbom["components"] if c["type"] == "library"}
    provides = {d["ref"]: set(d.get("provides", [])) for d in cbom["dependencies"]}

    assert libraries
    for ref, library in libraries.items():
        crate = kb.crates[library["name"]]
        expected = {f"crypto/algorithm/{algorithm_id}" for algorithm_id in crate.algorithms}
        assert provides[ref] == expected, library["name"]


def test_every_detection_says_how_it_was_made() -> None:
    # Chaque algorithme porte au moins une méthode de détection, avec sa confiance :
    # manifest-analysis = N1 (dépendances), source-code-analysis = N2 (code).
    allowed = {"manifest-analysis", "source-code-analysis"}

    for asset in crypto_assets(load_json(EXPECTED_CBOM)):
        (identity,) = asset["evidence"]["identity"]
        methods = identity["methods"]
        assert methods, asset["bom-ref"]
        assert {m["technique"] for m in methods} <= allowed
        # La confiance globale est celle de la meilleure méthode.
        assert identity["confidence"] == max(m["confidence"] for m in methods)
