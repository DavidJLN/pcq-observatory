"""Tests de l'extraction des `use` d'un fichier Rust (phase 1, N2, étape 1).

`extract_uses` déplie chaque déclaration `use` en chemins complets, un par élément importé,
avec la ligne où l'élément est écrit. C'est la matière première de N2 : la suite reliera
`rsa::pkcs1v15::SigningKey` à l'algorithme « RSA (signature) ».

À ce stade, on extrait tout, sans filtrer : `std::…`, `crate::…` et les crates inconnues de la
base sont rendus tels quels. Le filtrage est l'étape suivante.
"""

from pathlib import Path
from textwrap import dedent

from pqcobs.detection import Detection, Level
from pqcobs.knowledge import Crate, CrateKind, KnowledgeBase, Symbol
from pqcobs.source import UsePath, detect_from_source, detect_from_uses, extract_uses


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


def test_sorted_by_algorithm_then_source() -> None:
    assert detect("rsa::pss::VerifyingKey", "aes_gcm::Aes256Gcm", "rsa::pkcs1v15::SigningKey") == [
        ("aes-256-gcm", 1.0, "aes_gcm::Aes256Gcm"),
        ("rsa-signature", 1.0, "rsa::pkcs1v15::SigningKey"),
        ("rsa-signature", 1.0, "rsa::pss::VerifyingKey"),
    ]


# --- Étape 2 : analyse d'une crate entière ---------------------------------------------------
# `detect_from_source` lit le code livré d'une crate, comme l'étiquetage du corpus (règle 3) :
# `src/` et `build.rs`, pas `tests/`, `examples/` ni `benches/`. Chaque détection garde le
# fichier et la ligne : ce sont les « occurrences » du CBOM.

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
            "src/lib.rs": "use rsa::pss::SigningKey;\n",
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
        ("rsa-signature", "build.rs", 1),
        ("rsa-signature", "src/lib.rs", 1),
    ]


def test_crate_without_source_gives_nothing(tmp_path: Path) -> None:
    assert detect_from_source(tmp_path, KB) == []
