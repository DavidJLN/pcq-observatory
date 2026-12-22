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
from pqcobs.manifest import (
    ManifestError,
    Package,
    detect_from_manifest,
    read_dependencies,
    read_enabled_features,
    read_locked_versions,
    read_package,
    read_renamed_dependencies,
)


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


def test_ignores_dependencies_of_a_condition_that_is_never_true_by_default(tmp_path: Path) -> None:
    # Le cas de rav1e : `rand_chacha` ne sert qu'aux tests de robustesse. `fuzzing`, `loom`…
    # sont des drapeaux passés à la main au compilateur, absents d'une installation normale.
    manifest = write_manifest(
        tmp_path,
        """
        [target.'cfg(fuzzing)'.dependencies]
        rand_chacha = "0.9"

        [target.'cfg(any(loom, test))'.dependencies]
        sha2 = "0.11"

        [target.'cfg(not(fuzzing))'.dependencies]
        ring = "0.17"

        [target.x86_64-pc-windows-msvc.dependencies]
        openssl = "0.10"
        """,
    )

    # La dernière table porte un nom de plateforme, pas une condition : gardée.
    assert read_dependencies(manifest) == ["openssl", "ring"]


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


def test_reads_renamed_dependencies(tmp_path: Path) -> None:
    # alias → paquet, pour N2 : le code importe une dépendance renommée sous son alias
    # (`use md5::Md5` pour `md5 = { package = "md-5" }`).
    manifest = write_manifest(
        tmp_path,
        """
        [dependencies]
        md5 = { version = "0.10", package = "md-5" }
        sha2 = "0.11"

        [target.'cfg(unix)'.dependencies]
        my-rsa = { version = "0.10", package = "rsa", optional = true }
        """,
    )

    assert read_renamed_dependencies(manifest) == {"md5": "md-5", "my-rsa": "rsa"}


# --- Features actives ------------------------------------------------------------------------
# Le code Rust se conditionne avec `#[cfg(feature = "x")]` : pour savoir quel code est compilé
# (niveau N2), il faut la liste des features activées par défaut, pas seulement les dépendances.


def test_enabled_features_follow_default_chain(tmp_path: Path) -> None:
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["legacy"]
        legacy = ["legacy-decrypt"]
        legacy-decrypt = []
        ssh = []
        """,
    )

    # `default` est elle-même une feature : `#[cfg(feature = "default")]` est vrai.
    assert read_enabled_features(manifest) == {"default", "legacy", "legacy-decrypt"}


def test_no_features_table_means_no_enabled_feature(tmp_path: Path) -> None:
    assert read_enabled_features(write_manifest(tmp_path, "")) == set()


def test_implicit_feature_of_activated_optional_dependency(tmp_path: Path) -> None:
    # Une dépendance optionnelle jamais citée en `dep:pem` crée une feature `pem` : le code peut
    # écrire `#[cfg(feature = "pem")]`.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["pem"]

        [dependencies]
        pem = { version = "3", optional = true }
        """,
    )

    assert read_enabled_features(manifest) == {"default", "pem"}


def test_dependency_feature_activates_implicit_feature(tmp_path: Path) -> None:
    # `"pem/std"` active la dépendance `pem`, donc aussi sa feature implicite `pem`.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["pem/std"]

        [dependencies]
        pem = { version = "3", optional = true }
        """,
    )

    assert read_enabled_features(manifest) == {"default", "pem"}


def test_dep_syntax_creates_no_feature(tmp_path: Path) -> None:
    # Avec `dep:pem`, la dépendance est activée mais aucune feature `pem` n'existe.
    manifest = write_manifest(
        tmp_path,
        """
        [features]
        default = ["dep:pem"]

        [dependencies]
        pem = { version = "3", optional = true }
        """,
    )

    assert read_enabled_features(manifest) == {"default"}


# --- Erreurs ---------------------------------------------------------------------------------


def test_invalid_toml_raises_manifest_error(tmp_path: Path) -> None:
    path = tmp_path / "Cargo.toml"
    path.write_text("[dependencies\nrsa = ", encoding="utf-8")

    with pytest.raises(ManifestError, match="Cargo.toml"):
        read_dependencies(path)


def test_missing_manifest_raises_manifest_error(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="Cargo.toml"):
        read_dependencies(tmp_path / "Cargo.toml")


# --- Identité du paquet et versions verrouillées ---------------------------------------------
# Le CBOM identifie chaque crate par un purl (`pkg:cargo/rsa@0.10.0`), qui exige une version
# exacte. `Cargo.toml` ne donne qu'une contrainte (`rsa = "0.10"` accepte 0.10.0, 0.10.1…) : la
# version réellement compilée est dans `Cargo.lock`, que crates.io livre avec chaque crate.


def test_reads_package_name_and_version(tmp_path: Path) -> None:
    assert read_package(write_manifest(tmp_path, "")) == Package("demo", "0.1.0")


def test_inherited_version_is_unknown(tmp_path: Path) -> None:
    # Dans un workspace, `version.workspace = true` renvoie au manifeste racine, qu'on ne lit
    # pas. crates.io réécrit ces manifestes avec la version concrète : le cas ne touche que
    # l'analyse d'un dépôt local.
    path = tmp_path / "Cargo.toml"
    path.write_text('[package]\nname = "demo"\nversion.workspace = true\n', encoding="utf-8")

    assert read_package(path) == Package("demo", None)


def test_manifest_without_package_raises_manifest_error(tmp_path: Path) -> None:
    # Manifeste « virtuel » d'un workspace : il regroupe des crates sans en être une.
    path = tmp_path / "Cargo.toml"
    path.write_text('[workspace]\nmembers = ["a", "b"]\n', encoding="utf-8")

    with pytest.raises(ManifestError, match=r"\[package\]"):
        read_package(path)


def write_lockfile(directory: Path, body: str) -> Path:
    path = directory / "Cargo.lock"
    path.write_text("version = 4\n" + dedent(body), encoding="utf-8")
    return path


def test_reads_versions_of_direct_dependencies(tmp_path: Path) -> None:
    # La racine liste ses dépendances directes. Une dépendance d'une dépendance (`cmov`, tirée
    # par `ml-kem`) n'en fait pas partie : c'est du transitif, le niveau N3.
    lockfile = write_lockfile(
        tmp_path,
        """
        [[package]]
        name = "demo"
        version = "0.1.0"
        dependencies = ["ml-kem", "rsa"]

        [[package]]
        name = "ml-kem"
        version = "0.3.5"
        dependencies = ["cmov"]

        [[package]]
        name = "cmov"
        version = "0.4.0"

        [[package]]
        name = "rsa"
        version = "0.10.0"
        """,
    )

    assert read_locked_versions(lockfile, "demo") == {"ml-kem": "0.3.5", "rsa": "0.10.0"}


def test_lockfile_disambiguates_crate_present_in_two_versions(tmp_path: Path) -> None:
    # Quand une crate figure en deux versions dans le graphe, Cargo écrit la version dans la
    # référence (`"rand 0.8.5"`) : le nom seul ne suffirait plus à la retrouver.
    lockfile = write_lockfile(
        tmp_path,
        """
        [[package]]
        name = "demo"
        version = "0.1.0"
        dependencies = ["rand 0.8.5", "other"]

        [[package]]
        name = "other"
        version = "1.0.0"
        dependencies = ["rand 0.9.1"]

        [[package]]
        name = "rand"
        version = "0.8.5"

        [[package]]
        name = "rand"
        version = "0.9.1"
        """,
    )

    assert read_locked_versions(lockfile, "demo") == {"other": "1.0.0", "rand": "0.8.5"}


def test_missing_lockfile_gives_no_versions(tmp_path: Path) -> None:
    # Pas de `Cargo.lock` (dépôt local qui ne le versionne pas) : versions inconnues, et le CBOM
    # s'en passera plutôt que d'échouer.
    assert read_locked_versions(tmp_path / "Cargo.lock", "demo") == {}


def test_demo_signer_locked_versions() -> None:
    fixture = Path(__file__).parent / "fixtures" / "demo-signer"

    assert read_locked_versions(fixture / "Cargo.lock", "demo-signer") == {
        "ml-kem": "0.3.5",
        "rsa": "0.10.0",
        "sha2": "0.11.3",
    }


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


def test_crate_of_the_knowledge_base_implements_its_algorithms(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # La crate analysée figure elle-même dans la base : elle *implémente* ses algorithmes
    # (règle 4 du corpus). Confiance 1,0 pour chacun, et non 1/n comme pour une dépendance :
    # la question n'est pas « lequel sert ? », ils sont tous dans son code. Source : le nom du
    # paquet, sans ambiguïté avec une dépendance (une crate ne dépend pas d'elle-même).
    path = tmp_path / "Cargo.toml"
    path.write_text(
        '[package]\nname = "sha2"\nversion = "0.11.3"\n\n[dependencies]\nhmac = "0.13"\n',
        encoding="utf-8",
    )

    found = detect_from_manifest(path, kb)

    assert Detection("hmac", Level.N1, 1.0, "hmac") in found
    assert [d for d in found if d.source == "sha2"] == [
        Detection(algorithm, Level.N1, 1.0, "sha2")
        for algorithm in sorted(kb.crates["sha2"].algorithms)
    ]


def write_own_manifest(directory: Path, name: str, features: str) -> Path:
    """Écrit le `Cargo.toml` d'une crate de la base, avec sa section [features]."""
    path = directory / "Cargo.toml"
    path.write_text(
        f'[package]\nname = "{name}"\nversion = "0.14.0"\n\n[features]\n' + dedent(features),
        encoding="utf-8",
    )
    return path


def test_crate_of_the_knowledge_base_skips_algorithms_behind_non_default_features(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # `p256` n'implémente ECDH qu'avec sa feature optionnelle `ecdh` (constat J1 de l'audit) :
    # installée par défaut, elle ne compile que ECDSA. Même règle que pour les dépendances
    # (features par défaut seulement), appliquée cette fois au code de la crate elle-même.
    manifest = write_own_manifest(
        tmp_path,
        "p256",
        """
        default = ["arithmetic", "ecdsa"]
        arithmetic = []
        ecdsa = ["arithmetic"]
        ecdh = ["arithmetic"]
        """,
    )

    assert [d for d in detect_from_manifest(manifest, kb) if d.source == "p256"] == [
        Detection("ecdsa", Level.N1, 1.0, "p256")
    ]


def test_crate_of_the_knowledge_base_keeps_algorithms_of_default_features(
    tmp_path: Path, kb: KnowledgeBase
) -> None:
    # Une feature activée par une chaîne de features par défaut compte aussi.
    manifest = write_own_manifest(
        tmp_path,
        "p256",
        """
        default = ["full"]
        full = ["ecdsa", "ecdh"]
        ecdsa = []
        ecdh = []
        """,
    )

    assert [d.algorithm for d in detect_from_manifest(manifest, kb) if d.source == "p256"] == [
        "ecdh",
        "ecdsa",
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
