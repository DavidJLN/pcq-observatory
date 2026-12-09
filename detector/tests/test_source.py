"""Tests de l'extraction des `use` d'un fichier Rust (phase 1, N2, étape 1).

`extract_uses` déplie chaque déclaration `use` en chemins complets, un par élément importé,
avec la ligne où l'élément est écrit. C'est la matière première de N2 : la suite reliera
`rsa::pkcs1v15::SigningKey` à l'algorithme « RSA (signature) ».

À ce stade, on extrait tout, sans filtrer : `std::…`, `crate::…` et les crates inconnues de la
base sont rendus tels quels. Le filtrage est l'étape suivante.
"""

from pathlib import Path
from textwrap import dedent

from pqcobs.source import UsePath, extract_uses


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
