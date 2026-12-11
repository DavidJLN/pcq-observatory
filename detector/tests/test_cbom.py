"""Tests de la sortie CBOM (phase 1) : des détections N1 et N2 au document CycloneDX 1.7.

Le test d'acceptation compare la sortie au CBOM cible de `demo-signer`, écrit à la main
(`fixtures/demo-signer/expected.cbom.json`). Les autres tests fixent les cas que cette crate
n'illustre pas : version inconnue, algorithme vu seulement dans le code, etc.

Rappel du modèle CycloneDX utilisé :
- la crate analysée est décrite dans `metadata.component` ;
- chaque dépendance connue de la base de connaissances est un composant `library` ;
- chaque algorithme détecté est un composant `cryptographic-asset`, avec ses preuves
  (`evidence.identity` : comment on l'a trouvé ; `evidence.occurrences` : où, dans le code) ;
- `dependencies` relie la crate à ses bibliothèques (`dependsOn`) et chaque bibliothèque aux
  algorithmes qu'elle fournit (`provides`).
"""

import json
from pathlib import Path
from typing import Any

import pytest

from cyclonedx_schema import cyclonedx_validator, load_json
from pqcobs import __version__
from pqcobs.cbom import analyze, build_cbom, render_cbom
from pqcobs.detection import Detection, Level
from pqcobs.knowledge import KnowledgeBase, load_knowledge
from pqcobs.manifest import Package, detect_from_manifest
from pqcobs.source import detect_from_source

FIXTURE = Path(__file__).parent / "fixtures" / "demo-signer"


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return load_knowledge()


def asset(cbom: dict[str, Any], algorithm: str) -> dict[str, Any]:
    (found,) = [c for c in cbom["components"] if c["bom-ref"] == f"crypto/algorithm/{algorithm}"]
    return found


# --- Test d'acceptation ----------------------------------------------------------------------


def test_demo_signer_matches_expected_cbom(kb: KnowledgeBase) -> None:
    expected = load_json(FIXTURE / "expected.cbom.json")
    # La version de l'outil change à chaque publication : le fichier écrit à la main ne doit pas
    # devoir suivre. On compare donc avec la version installée.
    expected["metadata"]["tools"]["components"][0]["version"] = __version__

    assert build_cbom(FIXTURE, kb) == expected


def test_output_is_reproducible(kb: KnowledgeBase) -> None:
    # Ni horodatage ni numéro de série aléatoire : deux analyses du même code donnent le même
    # texte, octet pour octet. C'est ce qui permet de comparer deux versions d'une crate par un
    # simple diff, et à l'entrepôt (phase 3) de ne stocker que ce qui change.
    first = json.dumps(build_cbom(FIXTURE, kb))
    second = json.dumps(build_cbom(FIXTURE, kb))

    assert first == second


def test_analysis_gives_the_detections_behind_the_cbom(kb: KnowledgeBase) -> None:
    # Le pipeline (phase 2) range le CBOM *et* les détections à plat : `analyze` lit la crate
    # une seule fois, `render_cbom` assemble ensuite le document sans relire de fichier.
    analysis = analyze(FIXTURE, kb)

    assert analysis.package.name == "demo-signer"
    assert analysis.detections == (
        detect_from_manifest(FIXTURE / "Cargo.toml", kb) + detect_from_source(FIXTURE, kb)
    )
    cbom = render_cbom(analysis.package, analysis.libraries, analysis.detections, kb)
    assert cbom == build_cbom(FIXTURE, kb)


# --- Cas particuliers, sur des détections fabriquées ------------------------------------------


def test_unknown_versions_give_purls_without_version(kb: KnowledgeBase) -> None:
    # Sans Cargo.lock ni version de paquet : le purl reste valide sans `@version`, et le champ
    # `version` est omis plutôt qu'inventé.
    cbom = render_cbom(
        Package("demo", None),
        libraries={"hmac": None},
        detections=[Detection("hmac", Level.N1, 1.0, "hmac")],
        kb=kb,
    )

    assert cbom["metadata"]["component"] == {
        "type": "library",
        "bom-ref": "pkg:cargo/demo",
        "name": "demo",
        "purl": "pkg:cargo/demo",
    }
    (library,) = [c for c in cbom["components"] if c["type"] == "library"]
    assert library == {
        "type": "library",
        "bom-ref": "pkg:cargo/hmac",
        "name": "hmac",
        "purl": "pkg:cargo/hmac",
    }
    (method,) = asset(cbom, "hmac")["evidence"]["identity"][0]["methods"]
    assert method["value"] == "dépendance hmac"
    cyclonedx_validator().validate(cbom)


def test_algorithm_seen_only_in_code(kb: KnowledgeBase) -> None:
    # Cas d'un `use` vers une crate qui n'est pas une dépendance directe (renommée, par exemple) :
    # l'algorithme existe sans méthode `manifest-analysis` ni bibliothèque qui le fournisse.
    cbom = render_cbom(
        Package("demo", "0.1.0"),
        libraries={},
        detections=[Detection("sha-256", Level.N2, 1.0, "sha2::Sha256", "src/main.rs", 3)],
        kb=kb,
    )

    evidence = asset(cbom, "sha-256")["evidence"]
    assert evidence["identity"][0]["methods"] == [
        {"technique": "source-code-analysis", "confidence": 1.0, "value": "sha2::Sha256"}
    ]
    assert evidence["occurrences"] == [
        {"location": "src/main.rs", "line": 3, "symbol": "sha2::Sha256"}
    ]
    assert cbom["dependencies"] == [{"ref": "pkg:cargo/demo@0.1.0"}]
    cyclonedx_validator().validate(cbom)


def test_method_keeps_best_detection_of_its_level(kb: KnowledgeBase) -> None:
    # Une méthode par niveau : sa confiance est la meilleure des détections de ce niveau, sa
    # valeur dit laquelle. Le détail reste disponible ailleurs : `provides` pour N1 (toutes les
    # bibliothèques qui fournissent l'algorithme), `occurrences` pour N2 (tous les symboles).
    cbom = render_cbom(
        Package("demo", "0.1.0"),
        libraries={},
        detections=[
            Detection("sha-256", Level.N2, 0.5, "sha2::Ambigu", "src/a.rs", 9),
            Detection("sha-256", Level.N2, 1.0, "sha2::Sha256", "src/a.rs", 2),
        ],
        kb=kb,
    )

    (identity,) = asset(cbom, "sha-256")["evidence"]["identity"]
    assert identity["confidence"] == 1.0
    assert identity["methods"] == [
        {"technique": "source-code-analysis", "confidence": 1.0, "value": "sha2::Sha256"}
    ]
    assert [o["line"] for o in asset(cbom, "sha-256")["evidence"]["occurrences"]] == [2, 9]


def test_algorithm_family_outside_registry_is_omitted(kb: KnowledgeBase) -> None:
    # Le schéma n'accepte dans `algorithmFamily` que les valeurs du registre CycloneDX. « RSA »
    # n'y figure pas (le registre découpe par schéma : RSASSA-PSS, RSAES-OAEP…).
    cbom = render_cbom(
        Package("demo", "0.1.0"),
        libraries={},
        detections=[Detection("rsa-signature", Level.N2, 1.0, "rsa::pss", "src/lib.rs", 1)],
        kb=kb,
    )

    properties = asset(cbom, "rsa-signature")["cryptoProperties"]["algorithmProperties"]
    assert properties == {"primitive": "signature"}


def test_algorithm_implemented_by_the_analyzed_crate(kb: KnowledgeBase) -> None:
    # La crate analysée est dans la base (`ml-kem`) : la détection N1 a pour source son propre
    # nom. Le CBOM le dit (« implémenté par la crate »), et c'est la crate elle-même qui
    # fournit l'algorithme (`provides` sur sa propre entrée de `dependencies`).
    cbom = render_cbom(
        Package("ml-kem", "0.3.7"),
        libraries={},
        detections=[Detection("ml-kem", Level.N1, 1.0, "ml-kem")],
        kb=kb,
    )

    assert asset(cbom, "ml-kem")["evidence"]["identity"][0]["methods"] == [
        {
            "technique": "manifest-analysis",
            "confidence": 1.0,
            "value": "implémenté par la crate ml-kem 0.3.7",
        }
    ]
    assert cbom["dependencies"] == [
        {"ref": "pkg:cargo/ml-kem@0.3.7", "provides": ["crypto/algorithm/ml-kem"]}
    ]
    cyclonedx_validator().validate(cbom)


def test_no_detection_gives_a_valid_empty_cbom(kb: KnowledgeBase) -> None:
    # Une crate sans cryptographie (le cas le plus fréquent sur crates.io) a quand même un CBOM :
    # il affirme « rien trouvé », ce qui est une information.
    cbom = render_cbom(Package("demo", "0.1.0"), libraries={}, detections=[], kb=kb)

    assert cbom["components"] == []
    assert cbom["dependencies"] == [{"ref": "pkg:cargo/demo@0.1.0"}]
    cyclonedx_validator().validate(cbom)
