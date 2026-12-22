"""Tests de l'extraction des `use` d'un fichier Rust (phase 1, N2, étape 1).

`extract_uses` déplie chaque déclaration `use` en chemins complets, un par élément importé,
avec la ligne où l'élément est écrit. C'est la matière première de N2 : la suite reliera
`rsa::pkcs1v15::SigningKey` à l'algorithme « RSA (signature) ».

À ce stade, on extrait tout, sans filtrer : `std::…`, `crate::…` et les crates inconnues de la
base sont rendus tels quels. Le filtrage est l'étape suivante.
"""

import time
from pathlib import Path
from textwrap import dedent

import pytest

from pqcobs.detection import Detection, Level
from pqcobs.knowledge import Crate, CrateKind, KnowledgeBase, Symbol, load_knowledge
from pqcobs.source import (
    UsePath,
    detect_from_source,
    detect_from_uses,
    extract_code_paths,
    extract_uses,
)


def uses(code: str) -> list[tuple[str, int]]:
    """Raccourci : (chemin, ligne) de chaque `use` de `code`."""
    return [(u.path, u.line) for u in extract_uses(dedent(code).encode())]


def test_simple_use() -> None:
    assert extract_uses(b"use sha2::Sha256;\n") == [UsePath("sha2::Sha256", 1)]


def test_grouped_use_is_expanded() -> None:
    assert uses("use rsa::pkcs1v15::{Signature, SigningKey};\n") == [
        ("rsa::pkcs1v15::Signature", 1),
        ("rsa::pkcs1v15::SigningKey", 1),
    ]


def test_nested_groups() -> None:
    code = "use rsa::{pkcs1v15::{SigningKey, VerifyingKey}, RsaPrivateKey};\n"

    assert uses(code) == [
        ("rsa::pkcs1v15::SigningKey", 1),
        ("rsa::pkcs1v15::VerifyingKey", 1),
        ("rsa::RsaPrivateKey", 1),
    ]


def test_self_in_group_designates_the_prefix() -> None:
    # `use rsa::{self, …}` importe le module `rsa` lui-même.
    assert uses("use rsa::{self, RsaPrivateKey};\n") == [
        ("rsa", 1),
        ("rsa::RsaPrivateKey", 1),
    ]


def test_alias_keeps_the_real_path() -> None:
    # `as H` change le nom local, pas ce qui est importé.
    assert uses("use sha2::Sha256 as H;\n") == [("sha2::Sha256", 1)]


def test_wildcard() -> None:
    assert uses("use rsa::*;\nuse sha2::{digest::*, Sha256};\n") == [
        ("rsa::*", 1),
        ("sha2::digest::*", 2),
        ("sha2::Sha256", 2),
    ]


def test_pub_use_and_leading_double_colon() -> None:
    # `pub use` (réexport) importe aussi ; `::sha2` désigne explicitement la crate externe.
    assert uses("pub use ::sha2::Sha256;\n") == [("sha2::Sha256", 1)]


def test_each_item_of_a_multiline_group_has_its_own_line() -> None:
    code = """\
        use rsa::{
            RsaPrivateKey,
            pkcs1v15::SigningKey,
        };
        """

    assert uses(code) == [("rsa::RsaPrivateKey", 2), ("rsa::pkcs1v15::SigningKey", 3)]


def test_finds_uses_inside_functions_and_modules() -> None:
    code = """\
        mod signing {
            use rsa::RsaPrivateKey;
        }

        fn digest() {
            use sha2::Sha256;
        }
        """

    assert uses(code) == [("rsa::RsaPrivateKey", 2), ("sha2::Sha256", 6)]


def test_ignores_comments_and_strings() -> None:
    # Avantage d'un vrai analyseur sur une expression régulière.
    code = """\
        // use rsa::RsaPrivateKey;
        /* use md5::Md5; */
        const DOC: &str = "use sha1::Sha1;";
        """

    assert uses(code) == []


def test_keeps_local_and_standard_paths() -> None:
    assert uses("use crate::keys::Key;\nuse std::fmt;\n") == [
        ("crate::keys::Key", 1),
        ("std::fmt", 2),
    ]


def test_tolerates_syntax_errors_elsewhere() -> None:
    # tree-sitter récupère après une erreur : un fichier en partie invalide (macro exotique,
    # syntaxe trop récente pour la grammaire) ne doit pas faire perdre ses `use`.
    code = "use sha2::Sha256;\nfn broken( {\nuse rsa::RsaPrivateKey;\n"

    assert ("sha2::Sha256", 1) in uses(code)


def test_demo_signer() -> None:
    # La fixture du CBOM cible : ses occurrences attendues viennent de ces lignes.
    lib = Path(__file__).parent / "fixtures" / "demo-signer" / "src" / "lib.rs"

    assert [(u.path, u.line) for u in extract_uses(lib.read_bytes())] == [
        ("rsa::pkcs1v15::Signature", 5),
        ("rsa::pkcs1v15::SigningKey", 5),
        ("rsa::pkcs1v15::VerifyingKey", 5),
        ("rsa::signature::SignatureEncoding", 6),
        ("rsa::signature::Signer", 6),
        ("rsa::signature::Verifier", 6),
        ("rsa::PrivateKey", 7),
        ("rsa::PublicKey", 7),
        ("sha2::Sha256", 8),
    ]


# --- Code conditionnel : `#[cfg(…)]` ----------------------------------------------------------
# Un élément précédé de `#[cfg(prédicat)]` n'est compilé que si le prédicat est vrai (voir
# `test_cfg.py`). `extract_uses` reçoit les features actives et saute ce qui est sûrement
# désactivé dans une installation par défaut : c'était la première source de faux positifs N2.


def active_uses(code: str, features: set[str]) -> list[tuple[str, int]]:
    return [(u.path, u.line) for u in extract_uses(dedent(code).encode(), features)]


def test_skips_use_behind_inactive_feature() -> None:
    code = """\
        #[cfg(feature = "ssh")]
        use rsa::Oaep;
        #[cfg(feature = "std")]
        use sha2::Sha256;
        """

    assert active_uses(code, {"std"}) == [("sha2::Sha256", 4)]


def test_skips_whole_item_behind_inactive_cfg() -> None:
    # L'attribut porte sur tout l'élément : module en ligne, fonction, bloc `impl`…
    code = """\
        #[cfg(test)]
        mod tests {
            use rsa::RsaPrivateKey;
        }

        #[cfg(feature = "ssh")]
        fn ssh() {
            use aes::Aes128;
        }

        fn kept() {
            #[cfg(test)]
            use md5::Md5;
            use sha2::Sha256;
        }
        """

    assert active_uses(code, set()) == [("sha2::Sha256", 14)]


def test_skips_test_functions() -> None:
    # `#[test]` implique la compilation en mode test, sans `cfg` explicite.
    code = """\
        #[test]
        fn roundtrip() {
            use rsa::RsaPrivateKey;
        }
        """

    assert active_uses(code, set()) == []


@pytest.mark.parametrize(
    "attribute",
    [
        "#[tokio::test]",
        '#[tokio::test(flavor = "multi_thread")]',
        "#[async_std::test]",
        "#[test_log::test]",
        "#[rstest]",
        "#[test_case(1, 2)]",
        "#[wasm_bindgen_test]",
    ],
)
def test_skips_functions_of_test_frameworks(attribute: str) -> None:
    # Les cadres de test (tokio, rstest, test-case…) définissent leur propre attribut, qui se
    # déplie en `#[test]` : la fonction n'est compilée que pour les tests, même hors de
    # `#[cfg(test)]` (constat J6 de l'audit : `md5::Md5::new()` y était détecté).
    code = f"""\
        {attribute}
        fn roundtrip() {{
            use rsa::RsaPrivateKey;
        }}
        """

    assert active_uses(code, set()) == []


def test_attributes_merely_named_like_tests_keep_their_item() -> None:
    # Seul le dernier segment compte, et seulement s'il vaut exactement `test` : un attribut
    # qui se contente de contenir le mot (`#[testing]`, `#[test_helper]`) ne dit rien.
    code = """\
        #[testing]
        fn a() { use rsa::Oaep; }
        #[my_crate::test_helper]
        fn b() { use rsa::Pss; }
        """

    assert [path for path, _ in active_uses(code, set())] == ["rsa::Oaep", "rsa::Pss"]


def test_inner_attribute_disables_enclosing_module() -> None:
    # `#![cfg(…)]` (avec `!`) s'applique à ce qui le contient : le module, ou le fichier entier.
    code = """\
        mod legacy {
            #![cfg(feature = "legacy")]
            use rsa::Oaep;
        }
        use sha2::Sha256;
        """

    assert active_uses(code, set()) == [("sha2::Sha256", 5)]
    assert active_uses('#![cfg(feature = "legacy")]\nuse rsa::Oaep;\n', set()) == []


def test_keeps_platform_specific_code() -> None:
    # Prédicat inconnu (selon la machine) : le code est gardé.
    code = """\
        #[cfg(unix)]
        use sha2::Sha256;
        """

    assert active_uses(code, set()) == [("sha2::Sha256", 2)]


def test_comments_and_other_attributes_between_cfg_and_item() -> None:
    code = """\
        #[cfg(feature = "ssh")]
        // commentaire
        #[allow(unused_imports)]
        use rsa::Oaep;
        use sha2::Sha256;
        """

    assert active_uses(code, set()) == [("sha2::Sha256", 5)]


def test_cfg_attr_is_not_a_condition() -> None:
    # `cfg_attr(prédicat, attribut)` ajoute un attribut sous condition, il ne retire rien.
    code = """\
        #[cfg_attr(test, allow(dead_code))]
        use sha2::Sha256;
        """

    assert active_uses(code, set()) == [("sha2::Sha256", 2)]


# --- Chemins écrits dans le code, sans `use` ------------------------------------------------
# Rust permet de nommer une crate directement dans le code : `md5::Md5::new()`,
# `type H = hmac::Hmac<sha2::Sha512>;`. Le corpus montre que c'est fréquent (totp-rs,
# ironrdp-pdu, cloudfront_sign). `extract_code_paths` relève ces chemins, hors des `use`.


def code_paths(code: str) -> list[tuple[str, int]]:
    return [(p.path, p.line) for p in extract_code_paths(dedent(code).encode())]


def test_paths_in_expressions_keep_their_line() -> None:
    code = """\
        fn digest() {
            let hasher = md5::Md5::new();
            let alg = ring::signature::ECDSA_P256_SHA256_ASN1;
        }
        """

    # Le chemin le plus long seulement : `md5::Md5::new`, pas aussi son préfixe `md5::Md5`.
    assert code_paths(code) == [
        ("md5::Md5::new", 2),
        ("ring::signature::ECDSA_P256_SHA256_ASN1", 3),
    ]


def test_paths_in_types_and_generic_arguments() -> None:
    code = "type HmacSha512 = hmac::Hmac<sha2::Sha512>;\n"

    assert code_paths(code) == [("hmac::Hmac", 1), ("sha2::Sha512", 1)]


def test_generic_arguments_are_removed_from_the_path() -> None:
    # « turbofish » `::<…>` : les paramètres génériques ne font pas partie du chemin.
    code = "fn f() { rsa::Pkcs1v15Sign::new::<sha1::Sha1>(); }\n"

    assert code_paths(code) == [("rsa::Pkcs1v15Sign::new", 1), ("sha1::Sha1", 1)]


def test_use_declarations_are_not_code_paths() -> None:
    # Ils sont déjà relevés par `extract_uses`.
    assert code_paths("use sha2::Sha256;\n") == []


def test_path_rooted_in_an_import_is_completed_by_it() -> None:
    # Le cas de native-tls : `use openssl::hash::MessageDigest;` puis `MessageDigest::sha256()`.
    # La racine du chemin est un nom importé : on la remplace par le chemin de l'import.
    code = """\
        use openssl::hash::MessageDigest;
        use ring::signature as sig;
        fn f() {
            let md = MessageDigest::sha256();
            let alg = &sig::ED25519;
        }
        """

    assert code_paths(code) == [
        ("openssl::hash::MessageDigest::sha256", 4),
        ("ring::signature::ED25519", 5),
    ]


def test_local_names_do_not_become_crates() -> None:
    # Le cas d'ironrdp-pdu : un module local s'appelle `rsa`. Importé, il se complète en un
    # chemin local (`crate::…`) ; déclaré par `mod`, il devient `self::rsa::…` (relatif au
    # module courant). Dans les deux cas, `rsa::encrypt…` ne désigne pas la crate `rsa`.
    imported = """\
        use crate::crypto::rsa;
        fn f() { rsa::encrypt_with_public_key(m, k); }
        """
    declared = """\
        mod rsa;
        fn f() { rsa::encrypt_with_public_key(m, k); }
        """

    assert code_paths(imported) == [("crate::crypto::rsa::encrypt_with_public_key", 2)]
    assert code_paths(declared) == [("self::rsa::encrypt_with_public_key", 2)]


def test_use_of_a_declared_module_is_relative_to_the_current_module() -> None:
    # Rust 2018 : dans `src/lib.rs`, `use ring_like::digest;` désigne le module local
    # `ring_like` déclaré par `mod ring_like;`, pas une crate. C'est le cas de rcgen.
    assert uses("mod ring_like;\nuse ring_like::digest;\n") == [("self::ring_like::digest", 2)]


def test_importing_the_crate_itself_does_not_shadow_it() -> None:
    code = """\
        use sha2;
        fn f() { sha2::Sha256::new(); }
        """

    assert code_paths(code) == [("sha2::Sha256::new", 2)]


# --- Chemins écrits dans un appel de macro ---------------------------------------------------
# Pour l'analyseur, les arguments d'une macro sont une suite de jetons, pas du code : la macro
# en fait ce qu'elle veut. On y relève quand même les chemins qualifiés.


def test_paths_in_macro_arguments() -> None:
    # Les cas d'aws-smithy-checksums et de hpke.
    code = """\
        use openssl::hash::MessageDigest;
        rustcrypto_digest!(Sha1 => sha1::Sha1, ::sha1::Digest);
        define_mlkem!(
            mlkem768,
            ml_kem::MlKem768, // sha2::Sha256
            "md5::Md5",
        );
        fn f() { vec![MessageDigest::sha256(), Some(rsa::Pss::new::<sha2::Sha512>())]; }
        """

    assert code_paths(code) == [
        ("sha1::Sha1", 2),
        ("sha1::Digest", 2),
        ("ml_kem::MlKem768", 5),
        ("openssl::hash::MessageDigest::sha256", 8),
        ("rsa::Pss::new", 8),
        ("sha2::Sha512", 8),
    ]


def test_macro_arguments_behind_an_inactive_cfg_are_skipped() -> None:
    # Dans une suite de jetons, `#[cfg(…)]` n'est pas un nœud d'attribut : il faut le
    # reconnaître. La condition porte jusqu'à la fin de l'élément : `;`, `,` ou bloc `{ … }`.
    code = """\
        cfg_if! {
            if #[cfg(feature = "openssl")] {
                fn f() { openssl::sha::sha1(b""); }
            } else {
                fn f() { sha1::Sha1::new(); }
            }
        }
        items! {
            #[cfg(test)]
            #[inline]
            const A: X = md5::Md5::new();
            #[cfg(unix)]
            const B: X = sha2::Sha256::new();
        }
        """

    assert code_paths(code) == [("sha1::Sha1::new", 5), ("sha2::Sha256::new", 13)]


def test_generated_code_and_macro_definitions_are_not_read() -> None:
    # `quote!` fabrique du code destiné à une autre crate, et `macro_rules!` définit un
    # modèle : rien n'est utilisé tant que la macro n'est pas appelée.
    code = """\
        macro_rules! digest { () => { md5::Md5::new() }; }
        fn f() -> TokenStream { quote! { sha2::Sha256::new() } }
        fn g() { wrap!(syn::parse_quote!(sha1::Sha1)); }
        """

    assert [path for path, _ in code_paths(code) if path != "syn::parse_quote"] == []


def test_code_paths_skip_inactive_code() -> None:
    code = """\
        #[cfg(test)]
        mod tests {
            fn f() { sha2::Sha512::digest(b""); }
        }
        // md5::Md5::new()
        const DOC: &str = "sha1::Sha1::new()";
        """

    assert code_paths(code) == []


def test_cfg_on_match_arm_and_struct_field() -> None:
    # Le cas de ssh-key : `#[cfg(feature = "p256")]` sur un bras de `match`. Pour un bras
    # (`match_arm`) ou un champ d'une expression de struct (`field_initializer`), tree-sitter
    # range l'attribut *dans* l'élément, comme premier enfant, et non comme frère précédent.
    # Le bras entier, corps compris, dépend de la condition.
    code = """\
        fn f(curve: Curve) -> Key {
            match curve {
                #[cfg(feature = "p256")]
                Curve::P256 => { p256::SecretKey::generate_from_rng(rng); }
                #[cfg(unix)]
                Curve::Ed25519 => { ed25519_dalek::SigningKey::generate(rng); }
                _ => unreachable!(),
            }
            Key { #[cfg(feature = "sha1")] legacy: sha1::Sha1::new(), modern: sha2::Sha256::new() }
        }
        """

    # `unix` n'est pas une feature : la condition est indécidable, le bras est gardé, motif
    # compris (`Curve::Ed25519`, chemin local sans effet sur la détection).
    assert code_paths(code) == [
        ("Curve::Ed25519", 6),
        ("ed25519_dalek::SigningKey::generate", 6),
        ("sha2::Sha256::new", 9),
    ]
    assert ("p256::SecretKey::generate_from_rng", 4) in [
        (p.path, p.line) for p in extract_code_paths(dedent(code).encode(), {"p256"})
    ]


# --- Étape 2 : des chemins `use` aux algorithmes ---------------------------------------------
# `detect_from_uses` cherche chaque chemin dans les `symbols` de la base de connaissances. Ces
# tests utilisent une petite base fabriquée, pour montrer chaque règle isolément ; le contenu
# réel des symboles est vérifié par la mesure sur le corpus.

KB = KnowledgeBase(
    algorithms={},  # le détecteur ne lit que les crates
    crates={
        "rsa": Crate(
            name="rsa",
            kind=CrateKind.DEDICATED,
            algorithms=("rsa-signature", "rsa-encryption"),
            symbols=(
                Symbol("pkcs1v15::SigningKey", ("rsa-signature",)),
                Symbol("pss", ("rsa-signature",)),
                Symbol("RsaPrivateKey", ("rsa-signature", "rsa-encryption")),
            ),
        ),
        "aes-gcm": Crate(
            name="aes-gcm",
            kind=CrateKind.DEDICATED,
            algorithms=("aes-128-gcm", "aes-256-gcm"),
            symbols=(Symbol("Aes256Gcm", ("aes-256-gcm",)),),
        ),
        "ring": Crate(
            name="ring",
            kind=CrateKind.TOOLKIT,
            algorithms=("ecdsa", "ed25519"),
            symbols=(
                Symbol("signature::ECDSA_*", ("ecdsa",)),
                Symbol("signature::Ed25519KeyPair", ("ed25519",)),
            ),
        ),
        "sha2": Crate(name="sha2", kind=CrateKind.DEDICATED, algorithms=("sha-256",)),
    },
)


def detect(*paths: str) -> list[tuple[str, float, str]]:
    """Raccourci : (algorithme, confiance, source) de chaque détection N2."""
    found = detect_from_uses([UsePath(path, 1) for path in paths], KB)
    assert all(d.level is Level.N2 for d in found)
    return [(d.algorithm, d.confidence, d.source) for d in found]


def test_exact_symbol() -> None:
    assert detect("rsa::pkcs1v15::SigningKey") == [
        ("rsa-signature", 1.0, "rsa::pkcs1v15::SigningKey")
    ]


def test_symbol_covers_what_is_below_it() -> None:
    # `pss` est un module : tout ce qui y est rangé relève de la signature RSA-PSS.
    assert detect("rsa::pss::SigningKey", "rsa::pss") == [
        ("rsa-signature", 1.0, "rsa::pss"),
        ("rsa-signature", 1.0, "rsa::pss::SigningKey"),
    ]


def test_symbol_does_not_match_a_longer_name() -> None:
    # La couverture se fait par segments de chemin, pas par préfixe de texte.
    assert detect("rsa::pssx", "aes_gcm::Aes256GcmSiv") == []


def test_ambiguous_symbol_splits_confidence() -> None:
    # Même règle que N1 (1/n) : la clé privée RSA sert à signer ou à déchiffrer.
    assert detect("rsa::RsaPrivateKey") == [
        ("rsa-encryption", 0.5, "rsa::RsaPrivateKey"),
        ("rsa-signature", 0.5, "rsa::RsaPrivateKey"),
    ]


def test_symbol_naming_several_algorithms_together_is_certain() -> None:
    # `HMAC_SHA256` désigne HMAC *et* SHA-256 : contrairement à un symbole ambigu, qui désigne
    # l'un *ou* l'autre, la confiance n'est pas partagée.
    kb = KnowledgeBase(
        algorithms={},
        crates={
            "ring": Crate(
                "ring",
                CrateKind.TOOLKIT,
                ("hmac", "sha-256"),
                (
                    Symbol("hmac::HMAC_SHA256", ("hmac", "sha-256"), together=True),
                    Symbol("hmac", ("hmac",)),
                ),
            )
        },
    )

    found = detect_from_uses([UsePath("ring::hmac::HMAC_SHA256", 1)], kb)

    assert [(d.algorithm, d.confidence) for d in found] == [("hmac", 1.0), ("sha-256", 1.0)]


def test_hyphen_in_crate_name_becomes_underscore() -> None:
    # Cargo accepte `aes-gcm` comme nom de crate, mais un identifiant Rust ne peut pas contenir
    # de tiret : dans le code, la crate s'appelle `aes_gcm`.
    assert detect("aes_gcm::Aes256Gcm") == [("aes-256-gcm", 1.0, "aes_gcm::Aes256Gcm")]


def test_wildcard_in_pattern() -> None:
    assert detect(
        "ring::signature::ECDSA_P256_SHA256_ASN1_SIGNING",
        "ring::signature::Ed25519KeyPair",
    ) == [
        ("ecdsa", 1.0, "ring::signature::ECDSA_P256_SHA256_ASN1_SIGNING"),
        ("ed25519", 1.0, "ring::signature::Ed25519KeyPair"),
    ]


def test_path_without_matching_symbol_is_ignored() -> None:
    # Un trait générique (`Digest`), le module parent seul ou un joker d'import ne disent pas
    # quel algorithme est utilisé : on préfère ne rien détecter (le faux positif est le risque
    # principal du projet).
    assert detect("rsa::traits::PublicKeyParts", "ring::signature", "rsa::*") == []


def test_crate_without_symbols_is_ignored() -> None:
    # `sha2` n'a pas (encore) de symboles : il n'est détecté qu'au niveau N1.
    assert detect("sha2::Sha256") == []


def test_unknown_crates_and_local_paths_are_ignored() -> None:
    assert detect("std::collections::HashMap", "crate::rsa::SigningKey", "serde::Serialize") == []


def test_renamed_dependency_is_recognized_under_its_alias() -> None:
    # `signer = { package = "rsa" }` dans Cargo.toml : le code écrit `use signer::…`. Un tiret
    # dans l'alias devient un souligné, comme pour un nom de paquet.
    found = detect_from_uses(
        [UsePath("signer::pss::SigningKey", 1), UsePath("my_aead::Aes256Gcm", 2)],
        KB,
        renamed={"signer": "rsa", "my-aead": "aes-gcm", "other": "serde"},
    )

    assert [(d.algorithm, d.source) for d in found] == [
        ("aes-256-gcm", "my_aead::Aes256Gcm"),
        ("rsa-signature", "signer::pss::SigningKey"),
    ]


def test_sorted_by_algorithm_then_source() -> None:
    assert detect("rsa::pss::VerifyingKey", "aes_gcm::Aes256Gcm", "rsa::pkcs1v15::SigningKey") == [
        ("aes-256-gcm", 1.0, "aes_gcm::Aes256Gcm"),
        ("rsa-signature", 1.0, "rsa::pkcs1v15::SigningKey"),
        ("rsa-signature", 1.0, "rsa::pss::VerifyingKey"),
    ]


# --- Étape 2 : analyse d'une crate entière ---------------------------------------------------
# `detect_from_source` lit le code livré d'une crate, comme l'étiquetage du corpus (règle 3), et
# comme le compilateur : il part des racines (`src/lib.rs`, `src/main.rs`…) et suit
# les déclarations `mod x;` actives. Le script de construction (`build.rs`) n'en est pas : il
# s'exécute à la compilation, sur la machine de qui compile, et n'est pas livré (constat J3).
# Un fichier qu'aucun module actif ne déclare n'est pas
# compilé : `tests/`, `examples/`, `benches/`, mais aussi `src/ssh.rs` derrière
# `#[cfg(feature = "ssh")] mod ssh;` quand `ssh` n'est pas une feature par défaut. Chaque
# détection garde le fichier et la ligne : ce sont les « occurrences » du CBOM.

FIXTURES = Path(__file__).parent / "fixtures"


def test_detection_keeps_file_and_line() -> None:
    found = detect_from_source(FIXTURES / "demo-signer", KB)

    assert found == [
        Detection(
            "rsa-signature",
            Level.N2,
            1.0,
            "rsa::pkcs1v15::SigningKey",
            location="src/lib.rs",
            line=5,
        )
    ]


def write_crate(root: Path, files: dict[str, str]) -> Path:
    for relative, code in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")
    return root


def test_reads_only_shipped_code(tmp_path: Path) -> None:
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "use rsa::pss::SigningKey;\nmod crypto;\n",
            "src/crypto/mod.rs": "pub mod aead;\n",
            "src/crypto/aead.rs": "\nuse aes_gcm::Aes256Gcm;\n",
            "build.rs": "use rsa::pkcs1v15::SigningKey;\n",
            "tests/it.rs": "use rsa::pss::BlindedSigningKey;\n",
            "examples/demo.rs": "use rsa::pss::VerifyingKey;\n",
            "benches/bench.rs": "use aes_gcm::Aes256Gcm;\n",
        },
    )

    found = [(d.algorithm, d.location, d.line) for d in detect_from_source(root, KB)]

    # Chemins relatifs à la racine, séparés par `/` quel que soit le système (Windows compris).
    assert found == [
        ("aes-256-gcm", "src/crypto/aead.rs", 2),
        ("rsa-signature", "src/lib.rs", 1),
    ]


def test_crate_without_source_gives_nothing(tmp_path: Path) -> None:
    assert detect_from_source(tmp_path, KB) == []


def found_in(root: Path) -> list[tuple[str, str]]:
    """Raccourci : (algorithme, fichier) de chaque détection."""
    return [(d.algorithm, d.location or "") for d in detect_from_source(root, KB)]


def test_ignores_file_that_no_module_declares(tmp_path: Path) -> None:
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod keys;\n",
            "src/keys.rs": "use rsa::pss::SigningKey;\n",
            "src/old_keys.rs": "use aes_gcm::Aes256Gcm;\n",  # vestige jamais déclaré
        },
    )

    assert found_in(root) == [("rsa-signature", "src/keys.rs")]


def test_module_files_of_a_non_root_file(tmp_path: Path) -> None:
    # Rust 2018 : les sous-modules de `src/keys.rs` sont dans `src/keys/`. Ceux d'un fichier
    # `mod.rs` (ou d'une racine) sont dans son propre dossier.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod keys;\nmod aead;\n",
            "src/keys.rs": "mod signing;\n",
            "src/keys/signing.rs": "use rsa::pss::SigningKey;\n",
            "src/aead/mod.rs": "mod gcm;\n",
            "src/aead/gcm.rs": "use aes_gcm::Aes256Gcm;\n",
        },
    )

    assert found_in(root) == [
        ("aes-256-gcm", "src/aead/gcm.rs"),
        ("rsa-signature", "src/keys/signing.rs"),
    ]


def test_inline_module_nests_its_declarations(tmp_path: Path) -> None:
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod crypto {\n    mod aead;\n}\n",
            "src/crypto/aead.rs": "use aes_gcm::Aes256Gcm;\n",
        },
    )

    assert found_in(root) == [("aes-256-gcm", "src/crypto/aead.rs")]


def test_path_attribute_overrides_module_file(tmp_path: Path) -> None:
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": '#[path = "backends/rustcrypto.rs"]\nmod backend;\n',
            "src/backends/rustcrypto.rs": "use aes_gcm::Aes256Gcm;\n",
        },
    )

    assert found_in(root) == [("aes-256-gcm", "src/backends/rustcrypto.rs")]


def test_skips_module_behind_inactive_feature(tmp_path: Path) -> None:
    # Le cas d'`age` et de `jsonwebtoken` dans le corpus : la crypto optionnelle est rangée
    # dans des modules entiers, déclarés sous `#[cfg(feature = "…")]`.
    files = {
        "src/lib.rs": '#[cfg(feature = "ssh")]\nmod ssh;\n#[cfg(test)]\nmod tests;\n',
        "src/ssh.rs": "use rsa::pss::SigningKey;\n",
        "src/tests.rs": "use aes_gcm::Aes256Gcm;\n",
    }
    manifest = '[package]\nname = "demo"\nversion = "0.1.0"\n\n[features]\n'

    without_ssh = write_crate(tmp_path / "a", files | {"Cargo.toml": manifest + "ssh = []\n"})
    with_ssh = write_crate(
        tmp_path / "b", files | {"Cargo.toml": manifest + 'default = ["ssh"]\nssh = []\n'}
    )

    assert found_in(without_ssh) == []
    assert found_in(with_ssh) == [("rsa-signature", "src/ssh.rs")]


def test_crate_roots(tmp_path: Path) -> None:
    # Racines par convention : bibliothèque, programme principal, programmes de `src/bin/`.
    # crates.io réécrit le Cargo.toml avec des chemins explicites (`[lib] path = …`,
    # `[[bin]] path = …`) : ils sont lus aussi. Le script de construction, même déclaré
    # (`build = "tools/gen.rs"`), n'est pas une racine : il n'est pas livré.
    root = write_crate(
        tmp_path,
        {
            "Cargo.toml": (
                '[package]\nname = "demo"\nversion = "0.1.0"\nbuild = "tools/gen.rs"\n\n'
                '[lib]\npath = "lib/demo.rs"\n\n[[bin]]\nname = "x"\npath = "cli/x.rs"\n'
            ),
            "lib/demo.rs": "use aes_gcm::Aes256Gcm;\n",
            "cli/x.rs": "use rsa::pss::SigningKey;\n",
            "src/main.rs": "use rsa::pss::VerifyingKey;\n",
            "src/bin/tool.rs": "use rsa::pkcs1v15::SigningKey;\n",
            "src/bin/other/main.rs": "use rsa::RsaPrivateKey;\n",
            "tools/gen.rs": "use rsa::pss::BlindedSigningKey;\n",
        },
    )

    assert {location for _, location in found_in(root)} == {
        "lib/demo.rs",
        "cli/x.rs",
        "src/main.rs",
        "src/bin/tool.rs",
        "src/bin/other/main.rs",
    }


def test_module_cycle_terminates(tmp_path: Path) -> None:
    # Un `#[path]` peut désigner un fichier déjà lu : chaque fichier n'est lu qu'une fois.
    root = write_crate(
        tmp_path,
        {"src/lib.rs": '#[path = "lib.rs"]\nmod again;\nuse aes_gcm::Aes256Gcm;\n'},
    )

    assert found_in(root) == [("aes-256-gcm", "src/lib.rs")]


def test_crate_reads_renamed_dependencies_from_its_manifest(tmp_path: Path) -> None:
    root = write_crate(
        tmp_path,
        {
            "Cargo.toml": (
                '[package]\nname = "demo"\nversion = "0.1.0"\n\n'
                '[dependencies]\nsigner = { version = "0.10", package = "rsa" }\n'
            ),
            "src/lib.rs": "use signer::pss::SigningKey;\n",
        },
    )

    assert found_in(root) == [("rsa-signature", "src/lib.rs")]


def test_conditional_path_attribute(tmp_path: Path) -> None:
    # Le cas de `native-tls` : `#[cfg_attr(prédicat, path = "…")]` choisit le fichier du module
    # selon la plateforme. On suit chaque chemin dont le prédicat n'est pas sûrement faux : il
    # est compilé sur au moins une plateforme. Une feature inactive, elle, est écartée.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": (
                '#[cfg_attr(unix, path = "imp/unix.rs")]\n'
                '#[cfg_attr(windows, path = "imp/windows.rs")]\n'
                '#[cfg_attr(feature = "fake", path = "imp/fake.rs")]\n'
                "mod imp;\n"
            ),
            "src/imp/unix.rs": "use rsa::pss::SigningKey;\n",
            "src/imp/windows.rs": "use aes_gcm::Aes256Gcm;\n",
            "src/imp/fake.rs": "use rsa::RsaPrivateKey;\n",
        },
    )

    assert found_in(root) == [
        ("aes-256-gcm", "src/imp/windows.rs"),
        ("rsa-signature", "src/imp/unix.rs"),
    ]


def test_crate_detects_paths_written_in_code(tmp_path: Path) -> None:
    # Comme cloudfront_sign : `rsa.sign(rsa::Pkcs1v15Sign::new::<Sha1>(), …)`, sans `use`.
    root = write_crate(
        tmp_path,
        {"src/lib.rs": "fn sign() {\n    let k = rsa::pss::SigningKey::<Sha256>::new(key);\n}\n"},
    )

    found = detect_from_source(root, KB)

    assert [(d.algorithm, d.source, d.line) for d in found] == [
        ("rsa-signature", "rsa::pss::SigningKey::new", 2)
    ]


def test_completed_path_counts_when_the_import_designates_nothing(tmp_path: Path) -> None:
    # `use ring::signature;` ne désigne aucun algorithme ; `signature::Ed25519KeyPair`, si.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": (
                "use ring::signature;\n"
                "fn f() {\n"
                "    let k = signature::Ed25519KeyPair::from_pkcs8(der);\n"
                "}\n"
            )
        },
    )

    found = detect_from_source(root, KB)

    assert [(d.algorithm, d.source, d.line) for d in found] == [
        ("ed25519", "ring::signature::Ed25519KeyPair::from_pkcs8", 3)
    ]


def test_completed_path_is_not_counted_twice(tmp_path: Path) -> None:
    # `use rsa::pss::SigningKey;` désigne déjà l'algorithme : chaque `SigningKey::new(…)` du
    # code n'ajouterait qu'un doublon. Seul l'import compte.
    root = write_crate(
        tmp_path,
        {"src/lib.rs": "use rsa::pss::SigningKey;\nfn f() {\n    SigningKey::new(k);\n}\n"},
    )

    found = detect_from_source(root, KB)

    assert [(d.source, d.line) for d in found] == [("rsa::pss::SigningKey", 1)]


# --- Réexports locaux --------------------------------------------------------------------
# Le cas de rcgen : un module de la crate réexporte une autre crate (`pub(crate) use ring::*;`
# dans `src/ring_like.rs`), et le reste du code passe par lui (`use crate::ring_like::signature;`).
# Comme le compilateur, N2 connaît le chemin de module de chaque fichier (`crate::ring_like`) et
# ses réexports, et résout chaque chemin jusqu'à une crate externe.


def test_completed_path_counts_when_it_says_more_than_its_import(tmp_path: Path) -> None:
    # Le cas de quinn-proto : `use ring::hmac;` désigne déjà HMAC, mais `hmac::HMAC_SHA256`
    # ajoute SHA-256. Seul un chemin qui n'apprend rien de plus est un doublon.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": (
                'use ring::hmac;\nfn f(k: &hmac::Key) { hmac::Key::new(hmac::HMAC_SHA256, b""); }\n'
            )
        },
    )

    found = {(d.algorithm, d.source) for d in detect_from_source(root, load_knowledge())}
    assert found == {
        ("hmac", "ring::hmac"),
        ("hmac", "ring::hmac::HMAC_SHA256"),
        ("sha-256", "ring::hmac::HMAC_SHA256"),
    }


def detections_in(root: Path) -> list[tuple[str, str, str, int]]:
    return [
        (d.algorithm, d.source, d.location or "", d.line or 0) for d in detect_from_source(root, KB)
    ]


def test_glob_reexport_is_resolved(tmp_path: Path) -> None:
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod backend;\nmod keys;\n",
            "src/backend.rs": "pub(crate) use ring::*;\n",
            "src/keys.rs": (
                "use crate::backend::signature::{self, Ed25519KeyPair};\n"
                "fn f() { let a = &signature::ECDSA_P256_SHA256_ASN1; }\n"
            ),
        },
    )

    assert detections_in(root) == [
        ("ecdsa", "ring::signature::ECDSA_P256_SHA256_ASN1", "src/keys.rs", 2),
        ("ed25519", "ring::signature::Ed25519KeyPair", "src/keys.rs", 1),
    ]


def test_mutual_glob_reexports_are_resolved_quickly(tmp_path: Path) -> None:
    # Le cas de cexpr, const-str… (premier passage sur crates.io) : la racine réexporte ses
    # modules par joker (`pub use a::*;`) et chaque module réimporte la racine (`use super::*;`).
    # Chaque joker ouvre une branche qui en ouvre autant : sans mémoire des chemins déjà
    # visités, la résolution explose (minutes de calcul, gigaoctets de mémoire).
    modules = [f"m{i}" for i in range(12)]
    lib = "".join(f"mod {m};\npub use {m}::*;\n" for m in modules) + "mod backend;\n"
    files = {f"src/{m}.rs": "use super::*;\n" for m in modules}
    files["src/lib.rs"] = lib
    files["src/backend.rs"] = "pub(crate) use ring::*;\nuse super::*;\n"
    files["src/m0.rs"] = "use super::*;\nuse crate::backend::signature::Ed25519KeyPair;\n"
    root = write_crate(tmp_path, files)

    start = time.perf_counter()
    found = detections_in(root)

    assert time.perf_counter() - start < 2
    assert found == [("ed25519", "ring::signature::Ed25519KeyPair", "src/m0.rs", 2)]


def test_glob_import_of_local_enum_variants_terminates(tmp_path: Path) -> None:
    # Le cas de cexpr : `use self::EvalResult::*;` importe les variantes d'un enum local.
    # `EvalResult` est un élément local du module, qui masque les jokers : il ne faut pas lui
    # appliquer son propre joker (`…::EvalResult::EvalResult::…`, qui s'allonge sans fin).
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod expr;\n",
            "src/expr.rs": (
                "pub enum EvalResult { Int(i64) }\n"
                "use self::EvalResult::*;\n"
                "use ring::signature;\n"
                "fn f() { let a = EvalResult::Int(1); let k = signature::Ed25519KeyPair::new(); }\n"
            ),
        },
    )

    assert detections_in(root) == [
        ("ed25519", "ring::signature::Ed25519KeyPair::new", "src/expr.rs", 4)
    ]


def test_glob_and_named_reexport_in_cycle_terminate(tmp_path: Path) -> None:
    # Le cas d'itertools : la racine réexporte l'enum (`pub use crate::either_or_both::
    # EitherOrBoth;`) et son module en importe les variantes par la racine (`use
    # crate::EitherOrBoth::*;`). Joker et réexport se renvoient la balle et le chemin grandit
    # à chaque tour : `EitherOrBoth` n'y est pas reconnu comme local, faute de connaître les
    # enums de la crate. Le garde-fou sur la longueur des chemins arrête la résolution.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": (
                "mod either_or_both;\n"
                "pub use crate::either_or_both::EitherOrBoth;\n"
                "use crate::either_or_both::Left;\n"
                "use ring::signature;\n"
                "fn f() { let k = signature::Ed25519KeyPair::new(); }\n"
            ),
            "src/either_or_both.rs": (
                "use crate::EitherOrBoth::*;\npub enum EitherOrBoth { Left(i64) }\n"
            ),
        },
    )

    assert detections_in(root) == [
        ("ed25519", "ring::signature::Ed25519KeyPair::new", "src/lib.rs", 5)
    ]


def test_named_reexport_and_relative_paths_are_resolved(tmp_path: Path) -> None:
    # `pub use rsa::pss as sig;` réexporte sous un autre nom ; `super::` remonte d'un module ;
    # `use backend::…` dans `src/lib.rs` désigne le module local `backend`.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod backend;\nmod user;\nuse backend::sig::VerifyingKey;\n",
            "src/backend.rs": "pub use rsa::pss as sig;\n",
            "src/user.rs": "fn f() { super::backend::sig::SigningKey::new(k); }\n",
        },
    )

    assert detections_in(root) == [
        # Le réexport est lui-même un `use` qui désigne l'algorithme.
        ("rsa-signature", "rsa::pss", "src/backend.rs", 1),
        ("rsa-signature", "rsa::pss::SigningKey::new", "src/user.rs", 1),
        ("rsa-signature", "rsa::pss::VerifyingKey", "src/lib.rs", 3),
    ]


def test_inactive_reexport_is_ignored(tmp_path: Path) -> None:
    # Un réexport sous une feature non activée n'existe pas dans la crate compilée.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod backend;\nmod keys;\n",
            "src/backend.rs": '#[cfg(feature = "ring")]\npub(crate) use ring::*;\n',
            "src/keys.rs": "use crate::backend::signature::Ed25519KeyPair;\n",
        },
    )

    assert detections_in(root) == []


def test_local_item_that_is_not_a_reexport_stays_local(tmp_path: Path) -> None:
    # Le cas d'ironrdp-pdu : `mod rsa;` local, sans réexport de la crate `rsa`.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod rsa;\nfn f() { rsa::encrypt_with_public_key(m, k); }\n",
            "src/rsa.rs": "use num_bigint::BigUint;\npub fn encrypt_with_public_key() {}\n",
        },
    )

    assert detections_in(root) == []


def test_imports_of_an_inline_module_belong_to_it(tmp_path: Path) -> None:
    # Le cas de rustls (src/crypto/aws_lc_rs/mod.rs) : un module en ligne a ses propres imports,
    # résolus depuis lui (`super::` y désigne le module du fichier). Ils ne remplacent pas ceux
    # du fichier, et il réexporte sous son propre chemin (`crate::backend::groups::…`).
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": "mod backend;\nmod keys;\n",
            "src/backend.rs": (
                "pub(crate) use ring as ring_like;\n"
                "mod shim {\n"
                "    use super::ring_like;\n"
                "}\n"
                "pub mod groups {\n"
                "    pub use super::ring_like::signature::Ed25519KeyPair;\n"
                "}\n"
            ),
            "src/keys.rs": (
                "use crate::backend::ring_like::signature;\n"
                "fn f() { let a = &signature::ECDSA_P256_SHA256_ASN1; }\n"
                "use crate::backend::groups::Ed25519KeyPair;\n"
            ),
        },
    )

    assert detections_in(root) == [
        ("ecdsa", "ring::signature::ECDSA_P256_SHA256_ASN1", "src/keys.rs", 2),
        ("ed25519", "ring::signature::Ed25519KeyPair", "src/backend.rs", 6),
        ("ed25519", "ring::signature::Ed25519KeyPair", "src/keys.rs", 3),
    ]


def test_use_may_start_with_an_imported_name(tmp_path: Path) -> None:
    # Rust 2018 : un `use` peut partir d'un nom importé dans le même module.
    root = write_crate(
        tmp_path,
        {"src/lib.rs": "use ring as ring_like;\nuse ring_like::signature::Ed25519KeyPair;\n"},
    )

    assert detections_in(root) == [
        ("ed25519", "ring::signature::Ed25519KeyPair", "src/lib.rs", 2),
    ]


def test_included_file_is_part_of_the_module(tmp_path: Path) -> None:
    # Le cas de russh : `src/lib.rs` insère tout son code par `include!("lib_inner.rs")`. Le
    # texte inclus fait partie du module qui l'inclut : ses `mod x;` se cherchent à côté du
    # fichier qui contient le `include!`. Un `include!` inactif est ignoré, comme tout élément.
    root = write_crate(
        tmp_path,
        {
            "src/lib.rs": (
                '#[cfg(feature = "absent")]\n'
                'include!("off.rs");\n'
                'include!("inner.rs");\n'
                'include!(concat!(env!("OUT_DIR"), "/generated.rs"));\n'
            ),
            "src/inner.rs": "mod keys;\nuse ring::signature::Ed25519KeyPair;\n",
            "src/keys.rs": "use rsa::pss::SigningKey;\nuse crate::Ed25519KeyPair as K;\n",
            "src/off.rs": "use aes_gcm::Aes256Gcm;\n",
        },
    )

    assert detections_in(root) == [
        ("ed25519", "ring::signature::Ed25519KeyPair", "src/inner.rs", 2),
        ("ed25519", "ring::signature::Ed25519KeyPair", "src/keys.rs", 2),
        ("rsa-signature", "rsa::pss::SigningKey", "src/keys.rs", 1),
    ]
