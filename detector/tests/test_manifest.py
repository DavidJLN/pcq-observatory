"""Tests de la lecture des dépendances d'un manifeste Cargo (phase 1, étape 1).

`read_dependencies` répond à : « quelles crates sont compilées avec cette crate, telle qu'un
utilisateur l'installe ? ». Ce sont les mêmes règles que pour étiqueter le corpus
(voir `corpus/README.md`) :
- features par défaut seulement : une dépendance optionnelle ne compte que si une feature par
  défaut l'active, directement ou par une chaîne de features ;
- code livré seulement : les dev-dependencies (tests, exemples) et build-dependencies
  (`build.rs`, exécuté à la compilation) ne comptent pas.

Chaque test écrit un petit `Cargo.toml` dans un dossier temporaire.
"""

import json
from pathlib import Path
from textwrap import dedent

import pytest

from pqcobs.detection import Detection, Level
from pqcobs.knowledge import KnowledgeBase, load_knowledge
from pqcobs.manifest import ManifestError, detect_from_manifest, read_dependencies


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return load_knowledge()


def write_manifest(directory: Path, body: str) -> Path:
    """Écrit un `Cargo.toml` (section [package] comprise) et renvoie son chemin."""
    path = directory / "Cargo.toml"
    header = '[package]\nname = "demo"\nversion = "0.1.0"\n\n'
    path.write_text(header + dedent(body), encoding="utf-8")
    return path


# --- Dépendances simples ---------------------------------------------------------------------


def test_reads_plain_dependencies(tmp_path: Path) -> None:
    # Les deux écritures de TOML : en ligne (`rsa = "0.10"`) et en table ([dependencies.sha2]).
    # crates.io publie la seconde : il réécrit le Cargo.toml de chaque crate qu'il reçoit.
    manifest = write_manifest(
        tmp_path,
        """
        [dependencies]
        rsa = "0.10"
        serde = { version = "1", features = ["derive"] }

        [dependencies.sha2]
        version = "0.11"
        """,
    )

    assert read_dependencies(manifest) == ["rsa", "serde", "sha2"]


def test_manifest_without_dependencies(tmp_path: Path) -> None:
    assert read_dependencies(write_manifest(tmp_path, "")) == []


def test_ignores_dev_and_build_dependencies(tmp_path: Path) -> None:
    # Ni les tests ni le build.rs ne sont livrés : leurs dépendances ne sont pas « utilisées ».
    manifest = write_manifest(
        tmp_path,
        """
        [dependencies]
        sha2 = "0.11"

        [dev-dependencies]
        blake2 = "0.11"

        [build-dependencies]
        md-5 = "0.11"
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


def test_renamed_dependency_uses_package_name(tmp_path: Path) -> None:
    # `sha = { package = "sha2" }` : le code écrit `use sha::…`, mais la crate est `sha2`.
    # La base de connaissances connaît les noms de paquets, pas les alias.
    manifest = write_manifest(
        tmp_path,
        """
        [dependencies]
        sha = { version = "0.11", package = "sha2" }
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


def test_includes_platform_specific_dependencies(tmp_path: Path) -> None:
    # Une dépendance réservée à une plateforme est compilée sur au moins une plateforme :
    # on la garde (mieux vaut la voir que la rater), en ignorant toujours les dev-dependencies.
    manifest = write_manifest(
        tmp_path,
        """
        [target.'cfg(unix)'.dependencies]
        ring = "0.17"

        [target.'cfg(windows)'.dependencies.aws-lc-rs]
        version = "1"

        [target.'cfg(unix)'.dev-dependencies]
        openssl = "0.10"
        """,
    )

    assert read_dependencies(manifest) == ["aws-lc-rs", "ring"]


def test_same_crate_listed_twice_appears_once(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path,
        """
        [dependencies]
        sha2 = "0.11"

        [target.'cfg(unix)'.dependencies]
        sha2 = { version = "0.11", features = ["asm"] }
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


# --- Dépendances optionnelles et features ----------------------------------------------------
# Rappel Cargo : une dépendance `optional = true` n'est compilée que si une feature l'active.
# Une feature est une liste d'éléments :
# - "autre"      : active une autre feature de la crate ;
# - "dep:x"      : active la dépendance optionnelle x ;
# - "x/feat"     : active la feature `feat` de x, et active x si x est optionnelle ;
# - "x?/feat"    : active `feat` de x *seulement si* x est déjà active (n'active pas x).
# Une dépendance optionnelle jamais citée sous la forme "dep:x" crée en plus une feature
# implicite du même nom, `x`, qui l'active.


def test_ignores_optional_dependency_without_default_features(tmp_path: Path) -> None:
    # Le cas `cookie` : aucune feature par défaut, donc aucune crypto.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        signed = ["dep:hmac"]

        [dependencies]
        hmac = { version = "0.13", optional = true }
        """,
    )

    assert read_dependencies(manifest) == []


def test_default_feature_activates_optional_dependency(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["signed"]
        signed = ["dep:hmac"]
        private = ["dep:aes-gcm"]

        [dependencies]
        hmac = { version = "0.13", optional = true }
        aes-gcm = { version = "0.11", optional = true }
        """,
    )

    assert read_dependencies(manifest) == ["hmac"]


def test_follows_chains_of_features(tmp_path: Path) -> None:
    # Le cas `age` : default → legacy → legacy-decrypt → dep:x25519-dalek.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["legacy"]
        legacy = ["legacy-decrypt"]
        legacy-decrypt = ["dep:x25519-dalek"]

        [dependencies]
        x25519-dalek = { version = "3", optional = true }
        """,
    )

    assert read_dependencies(manifest) == ["x25519-dalek"]


def test_feature_cycles_terminate(tmp_path: Path) -> None:
    # Cargo refuse les cycles, mais un manifeste mal formé ne doit pas bloquer l'analyse.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["a"]
        a = ["b"]
        b = ["a", "dep:sha2"]

        [dependencies]
        sha2 = { version = "0.11", optional = true }
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


def test_implicit_feature_of_optional_dependency(tmp_path: Path) -> None:
    # Écriture ancienne (avant Rust 1.60) : `default = ["sha2"]` active directement la
    # dépendance optionnelle sha2, par sa feature implicite.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["sha2"]

        [dependencies]
        sha2 = { version = "0.11", optional = true }
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


def test_dependency_feature_activates_optional_dependency(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["fast"]
        fast = ["sha2/asm"]

        [dependencies]
        sha2 = { version = "0.11", optional = true }
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


def test_weak_dependency_feature_does_not_activate(tmp_path: Path) -> None:
    # Le cas `ml-kem` : `alloc = ["pkcs8?/alloc"]` n'active pas pkcs8.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["alloc"]
        alloc = ["pkcs8?/alloc"]

        [dependencies]
        pkcs8 = { version = "0.11", optional = true }
        """,
    )

    assert read_dependencies(manifest) == []


def test_features_refer_to_renamed_dependency_by_its_alias(tmp_path: Path) -> None:
    # Dans [features], une dépendance renommée est désignée par son alias, pas par son paquet.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["dep:sha"]

        [dependencies]
        sha = { version = "0.11", package = "sha2", optional = true }
        """,
    )

    assert read_dependencies(manifest) == ["sha2"]


# --- Erreurs ---------------------------------------------------------------------------------


def test_invalid_toml_raises_manifest_error(tmp_path: Path) -> None:
    path = tmp_path / "Cargo.toml"
    path.write_text("[dependencies\nrsa = ", encoding="utf-8")

    with pytest.raises(ManifestError, match="Cargo.toml"):
        read_dependencies(path)


def test_missing_manifest_raises_manifest_error(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="Cargo.toml"):
        read_dependencies(tmp_path / "Cargo.toml")


# --- Détection N1 : dépendances → algorithmes ------------------------------------------------
# Confiance (option B, hypothèse à calibrer sur le corpus) : 1 / nombre d'algorithmes que fournit
# la crate. Dépendre de `hmac` dit presque sûrement « HMAC » ; dépendre de `sha2` laisse six
# variantes possibles, et le corpus montre qu'en général une seule sert.


def test_detects_algorithms_of_known_dependencies(tmp_path: Path, kb: KnowledgeBase) -> None:
    manifest = write_manifest(
        tmp_path,
        """
        [dependencies]
        hmac = "0.13"
        rsa = "0.10"
        serde = "1"
        """,
    )

    assert detect_from_manifest(manifest, kb) == [
        Detection("hmac", Level.N1, 1.0, "hmac"),
        Detection("rsa-encryption", Level.N1, 0.5, "rsa"),
        Detection("rsa-signature", Level.N1, 0.5, "rsa"),
    ]


def test_confidence_is_one_over_number_of_algorithms(tmp_path: Path, kb: KnowledgeBase) -> None:
    # Arrondie à deux décimales : au-delà, la précision serait illusoire.
    manifest = write_manifest(tmp_path, '[dependencies]\nsha2 = "0.11"\nring = "0.17"\n')

    confidences = {(d.source, d.confidence) for d in detect_from_manifest(manifest, kb)}

    assert confidences == {
        ("sha2", round(1 / len(kb.crates["sha2"].algorithms), 2)),  # 6 → 0.17
        ("ring", round(1 / len(kb.crates["ring"].algorithms), 2)),  # boîte à outils : très bas
    }


def test_algorithm_provided_by_two_dependencies_is_detected_twice(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # Une détection par dépendance : la sortie CBOM gardera chaque piste, avec sa confiance.
    manifest = write_manifest(tmp_path, '[dependencies]\nsha2 = "0.11"\nring = "0.17"\n')

    sources = [d.source for d in detect_from_manifest(manifest, kb) if d.algorithm == "sha-256"]

    assert sources == ["ring", "sha2"]


def test_detection_ignores_inactive_optional_dependencies(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # Le piège `jsonwebtoken` : N1 s'appuie sur `read_dependencies`, pas sur la liste brute.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        rust_crypto = ["dep:rsa"]

        [dependencies]
        rsa = { version = "0.10", optional = true }
        """,
    )

    assert detect_from_manifest(manifest, kb) == []


def test_demo_signer_matches_expected_cbom(kb: KnowledgeBase) -> None:
    # Test d'acceptation : les méthodes `manifest-analysis` du CBOM cible, écrit à la main,
    # sont exactement les détections N1 du détecteur.
    fixture = Path(__file__).parent / "fixtures" / "demo-signer"
    cbom = json.loads((fixture / "expected.cbom.json").read_text(encoding="utf-8"))

    expected = set()
    for component in cbom["components"]:
        if component["type"] != "cryptographic-asset":
            continue
        algorithm = component["bom-ref"].removeprefix("crypto/algorithm/")
        for method in component["evidence"]["identity"][0]["methods"]:
            if method["technique"] == "manifest-analysis":
                expected.add((algorithm, method["confidence"]))

    detected = {
        (d.algorithm, d.confidence) for d in detect_from_manifest(fixture / "Cargo.toml", kb)
    }

    assert detected == expected
