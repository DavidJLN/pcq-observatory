"""Tests de la *vraie* base de connaissances, embarquée dans le paquet (phase 0, étape 2).

`test_knowledge.py` vérifie le chargeur sur de petites bases fabriquées. Ici, on vérifie les
données elles-mêmes : qu'elles se chargent (donc qu'elles respectent toutes les règles du
chargeur), qu'elles couvrent le périmètre décidé, et qu'elles ne contiennent rien de superflu.
"""

import pytest

from cyclonedx_schema import registry_families
from pqcobs.cbom import FAMILIES_OUTSIDE_REGISTRY
from pqcobs.knowledge import Classification, CrateKind, load_knowledge
from pqcobs.source import UsePath, detect_from_uses

# Périmètre validé en phase 0. Ajouter une crate ici *avant* de l'ajouter à la base.
EXPECTED_CRATES = {
    # Asymétrique classique
    "rsa", "p256", "p384", "k256", "secp256k1", "ed25519-dalek", "x25519-dalek", "dsa", "ecdsa",
    # Symétrique
    "aes", "aes-gcm", "aes-gcm-siv", "chacha20", "chacha20poly1305", "des",
    # Générateurs aléatoires fondés sur ChaCha
    "rand_chacha", "nanorand",
    # Hachage
    "sha2", "sha3", "shake", "blake2", "blake3", "sha1", "md-5",
    "sha1_smol", "sha-1", "sha1-checked", "md5", "blake2b_simd", "tiny-keccak", "bitcoin_hashes",
    # MAC / dérivation de clé
    "hmac", "cmac", "hkdf", "pbkdf2", "argon2", "scrypt",
    # Boîtes à outils
    "ring", "openssl", "aws-lc-rs", "rustls", "russh", "hpke",
    # Post-quantique
    "ml-kem", "ml-dsa", "slh-dsa", "pqcrypto-mlkem", "pqcrypto-mldsa", "oqs", "libcrux-ml-kem",
    # Hybride
    "x-wing",
}  # fmt: skip

# `oqs` propose une quinzaine de schémas post-quantiques : en dépendre ne dit pas lequel.
# `hpke` propose des KEM classiques, post-quantiques et hybrides : même chose.
# `bitcoin_hashes` réunit plusieurs familles : SHA-1, SHA-2, SHA-3, HMAC, HKDF.
TOOLKITS = {
    "ring", "openssl", "aws-lc-rs", "rustls", "russh", "oqs", "hpke", "bitcoin_hashes",
}  # fmt: skip


def test_packaged_knowledge_loads_without_argument() -> None:
    # Sans argument, `load_knowledge` lit la base livrée avec le paquet.
    kb = load_knowledge()

    assert kb.crates
    assert kb.algorithms


def test_covers_validated_scope() -> None:
    kb = load_knowledge()

    assert set(kb.crates) == EXPECTED_CRATES


def test_toolkits_are_marked_as_such() -> None:
    kb = load_knowledge()

    toolkits = {name for name, crate in kb.crates.items() if crate.kind is CrateKind.TOOLKIT}
    assert toolkits == TOOLKITS


# Règle unique pour le symétrique et le hachage : sécurité restante après Grover ≥ 128 bits
# → quantum-safe-symmetric, sinon quantum-weakened. Grover divise grossièrement par deux la
# sécurité d'une recherche exhaustive (clé de n bits → n/2 ; préimage d'une empreinte de
# n bits → n/2). Ces cas témoins empêchent de contredire la règle par mégarde.
GROVER_WITNESSES = [
    ("aes-128", Classification.QUANTUM_WEAKENED),  # 64 bits restants
    ("aes-192", Classification.QUANTUM_WEAKENED),  # 96 bits
    ("aes-192-gcm", Classification.QUANTUM_WEAKENED),  # 96 bits
    ("sha-224", Classification.QUANTUM_WEAKENED),  # 112 bits
    ("shake128", Classification.QUANTUM_WEAKENED),  # ≤ 64 bits
    ("aes-256", Classification.QUANTUM_SAFE_SYMMETRIC),  # 128 bits
    ("chacha20", Classification.QUANTUM_SAFE_SYMMETRIC),  # clé de 256 bits → 128 bits
    ("sha-256", Classification.QUANTUM_SAFE_SYMMETRIC),  # préimage 128 bits
]


@pytest.mark.parametrize(("algorithm_id", "expected"), GROVER_WITNESSES)
def test_grover_rule_witnesses(algorithm_id: str, expected: Classification) -> None:
    kb = load_knowledge()

    assert kb.algorithms[algorithm_id].classification is expected


# Un hybride est défini par sa construction, donc par son standard : mêmes composantes ne veut
# pas dire même algorithme. TLS concatène les secrets dans la négociation ; SSH les hache avec
# la fonction nommée dans l'identifiant ; X-Wing est un KEM autonome.
# Les composantes (`components`) disent ce qu'un hybride combine, pour regrouper par
# composantes sans perdre la construction. Les courbes NIST n'ont pas d'identifiant propre au
# catalogue : P-256 et P-384 sont la composante `ecdh`.
HYBRIDS_BY_CONSTRUCTION = [
    ("x25519-mlkem768", "draft-ietf-tls-ecdhe-mlkem", ("x25519", "ml-kem")),
    ("secp256r1-mlkem768", "draft-ietf-tls-ecdhe-mlkem", ("ecdh", "ml-kem")),
    ("mlkem768x25519-sha256", "draft-ietf-sshm-mlkem-hybrid-kex", ("ml-kem", "x25519")),
    ("mlkem768nistp256-sha256", "draft-ietf-sshm-mlkem-hybrid-kex", ("ml-kem", "ecdh")),
    ("mlkem1024nistp384-sha384", "draft-ietf-sshm-mlkem-hybrid-kex", ("ml-kem", "ecdh")),
    ("x-wing", "draft-connolly-cfrg-xwing-kem", ("ml-kem", "x25519")),
    ("mlkem768-p256", "draft-irtf-cfrg-concrete-hybrid-kems", ("ml-kem", "ecdh")),
    ("mlkem1024-p384", "draft-irtf-cfrg-concrete-hybrid-kems", ("ml-kem", "ecdh")),
]


@pytest.mark.parametrize(("algorithm_id", "standard", "components"), HYBRIDS_BY_CONSTRUCTION)
def test_hybrids_are_told_apart_by_their_standard(
    algorithm_id: str, standard: str, components: tuple[str, ...]
) -> None:
    kb = load_knowledge()

    algorithm = kb.algorithms[algorithm_id]
    assert algorithm.classification is Classification.HYBRID
    assert algorithm.standard == standard
    assert algorithm.components == components


def test_every_hybrid_is_a_witness() -> None:
    # Un nouvel hybride doit rejoindre la liste ci-dessus, avec ses composantes vérifiées.
    kb = load_knowledge()

    hybrids = {a.id for a in kb.algorithms.values() if a.classification is Classification.HYBRID}
    assert hybrids == {algorithm_id for algorithm_id, _, _ in HYBRIDS_BY_CONSTRUCTION}


def test_families_follow_cyclonedx_registry() -> None:
    # Règle : `family` prend la valeur du registre officiel quand elle existe.
    kb = load_knowledge()

    families = {algorithm.family for algorithm in kb.algorithms.values()}
    assert families - registry_families() - FAMILIES_OUTSIDE_REGISTRY == set()


def test_exceptions_are_really_outside_registry() -> None:
    # Si le registre ajoute un jour une de nos familles, il faudra l'adopter.
    assert FAMILIES_OUTSIDE_REGISTRY & registry_families() == set()


def test_every_algorithm_is_used_by_a_crate() -> None:
    # Le catalogue se déduit des crates : un algorithme qu'aucune crate ne cite est une entrée
    # spéculative, à retirer (ou il manque la crate qui l'implémente).
    kb = load_knowledge()

    used = {algorithm_id for crate in kb.crates.values() for algorithm_id in crate.algorithms}
    assert set(kb.algorithms) - used == set()


# --- Symboles N2 -----------------------------------------------------------------------------
# Chaque symbole a été relevé dans le code source de la crate, à la version notée dans
# crates.yaml. Les cas témoins viennent de vrais `use` (fixture demo-signer, crates du corpus)
# et couvrent les deux sens : ce qui doit être détecté, et ce qui ne doit pas l'être.

# Crates encore sans symboles, et pourquoi. Toute autre crate doit en avoir.
CRATES_WITHOUT_SYMBOLS = {
    # Protocoles TLS et SSH : les algorithmes sont négociés à l'exécution, pas nommés dans le
    # code de l'utilisateur. À reprendre avec une analyse dédiée.
    "rustls",
    "russh",
    # API très large (liaisons C) : à faire dans un second temps.
    "oqs",
    # Liaisons PQClean et implémentation libcrux : sources pas encore relevées.
    "pqcrypto-mlkem",
    "pqcrypto-mldsa",
    "libcrux-ml-kem",
}


def test_crates_have_symbols_unless_listed() -> None:
    kb = load_knowledge()

    without = {name for name, crate in kb.crates.items() if not crate.symbols}
    assert without == CRATES_WITHOUT_SYMBOLS


SYMBOL_WITNESSES = [
    # Fixture demo-signer
    ("rsa::pkcs1v15::SigningKey", {"rsa-signature"}),
    ("rsa::pkcs1v15::VerifyingKey", {"rsa-signature"}),
    ("rsa::PrivateKey", {"rsa-signature", "rsa-encryption"}),  # signer ou déchiffrer
    ("sha2::Sha256", {"sha-256"}),
    # age
    ("rsa::Oaep", {"rsa-encryption"}),
    ("x25519_dalek::StaticSecret", {"x25519"}),
    ("chacha20poly1305::ChaCha20Poly1305", {"chacha20-poly1305"}),
    ("hmac::Hmac", {"hmac"}),
    ("hkdf::Hkdf", {"hkdf"}),
    ("aes::Aes128", {"aes-128"}),
    ("aes_gcm::Aes256Gcm", {"aes-256-gcm"}),
    ("p256::PublicKey", {"ecdsa", "ecdh"}),  # la clé seule ne dit pas l'usage
    # jsonwebtoken
    ("rsa::pkcs1v15", {"rsa-signature", "rsa-encryption"}),  # le module fait les deux
    ("rsa::Pss", {"rsa-signature"}),
    ("rsa::Pkcs1v15Sign", {"rsa-signature"}),
    ("p384::ecdsa::SigningKey", {"ecdsa"}),
    ("ed25519_dalek::SigningKey", {"ed25519"}),
    # Un nom composé désigne tous ses algorithmes à la fois
    ("aws_lc_rs::signature::ECDSA_P256_SHA256_FIXED_SIGNING", {"ecdsa", "sha-256"}),
    ("aws_lc_rs::signature::ECDSA_P521_SHA512_ASN1_SIGNING", {"ecdsa", "sha-512"}),
    ("aws_lc_rs::signature::ECDSA_P384_SHA3_384_FIXED", {"ecdsa", "sha3-384"}),
    ("aws_lc_rs::signature::ECDSA_P256K1_SHA3_256_ASN1", {"ecdsa", "sha3-256"}),
    ("ring::signature::RSA_PSS_SHA256", {"rsa-signature", "sha-256"}),
    ("ring::signature::RSA_PKCS1_2048_8192_SHA384", {"rsa-signature", "sha-384"}),
    (
        "ring::signature::RSA_PKCS1_2048_8192_SHA1_FOR_LEGACY_USE_ONLY",
        {"rsa-signature", "sha-1"},
    ),
    ("ring::hmac::HMAC_SHA256", {"hmac", "sha-256"}),
    ("ring::hkdf::HKDF_SHA384", {"hkdf", "sha-384"}),
    ("ring::hkdf::HKDF_SHA1_FOR_LEGACY_USE_ONLY", {"hkdf", "sha-1"}),
    ("ring::pbkdf2::PBKDF2_HMAC_SHA512", {"pbkdf2", "hmac", "sha-512"}),
    ("hpke::kem::X25519HkdfSha256", {"x25519", "hkdf", "sha-256"}),
    ("hpke::kdf::HkdfSha512", {"hkdf", "sha-512"}),
    ("x_wing::DecapsulationKey", {"x-wing"}),
    ("x_wing::SharedKey", set()),  # simple tableau d'octets
    ("aws_lc_rs::signature::Ed25519KeyPair", {"ed25519"}),
    ("aws_lc_rs::hmac", {"hmac"}),  # module dédié à HMAC
    # ml-kem
    ("sha3::Sha3_512", {"sha3-512"}),
    # postgres-protocol : le paquet `md-5` déclare une bibliothèque nommée `md5` (`lib`)
    ("md5::Md5", {"md5"}),
    # Variantes proches à ne pas confondre (motifs exacts, pas des préfixes)
    ("sha2::Sha512_256", {"sha-512-256"}),
    ("hpke::kem::MlKem768P256", {"mlkem768-p256"}),
    ("hpke::kem::MlKem768", {"ml-kem"}),
    ("ring::digest::SHA512_256", {"sha-512-256"}),
    # age : dérivation de clé par phrase de passe
    ("scrypt::Params", {"scrypt"}),
    ("scrypt::scrypt", {"scrypt"}),
    # rustls : protection des en-têtes QUIC et chiffrement des tickets
    ("ring::aead::quic::AES_128", {"aes-128"}),
    ("ring::aead::quic::CHACHA20", {"chacha20"}),
    ("aws_lc_rs::aead::quic::AES_256", {"aes-256"}),
    ("aws_lc_rs::cipher::AES_256", {"aes-256"}),
    ("aws_lc_rs::cipher::AES_192", {"aes-192"}),
    # russh : variante OpenSSH de ChaCha20-Poly1305
    ("aws_lc_rs::aead::chacha20_poly1305_openssh::SealingKey", {"chacha20-poly1305"}),
    ("ring::aead::chacha20_poly1305_openssh", {"chacha20-poly1305"}),
    # ml-dsa : SHAKE de la crate shake
    ("shake::Shake128", {"shake128"}),
    ("shake::Shake256Reader", {"shake256"}),
    # p256 : ECDSA générique sur la courbe, sous un nom renommé (ecdsa-core)
    ("ecdsa::SigningKey", {"ecdsa"}),
    ("ecdsa::EcdsaCurve", {"ecdsa"}),
    ("ecdsa::der::Signature", {"ecdsa"}),
    # native-tls et autres utilisateurs d'openssl
    ("openssl::hash::MessageDigest::sha256", {"sha-256"}),
    ("openssl::hash::MessageDigest::sha3_256", {"sha3-256"}),
    ("openssl::hash::MessageDigest::shake_128", {"shake128"}),
    ("openssl::sha::sha1", {"sha-1"}),
    ("openssl::symm::Cipher::aes_256_gcm", {"aes-256-gcm"}),
    ("openssl::symm::Cipher::aes_128_cbc", {"aes-128"}),  # mode CBC : le bloc seul compte
    ("openssl::symm::Cipher::chacha20_poly1305", {"chacha20-poly1305"}),
    ("openssl::symm::Cipher::chacha20", {"chacha20"}),
    ("openssl::symm::Cipher::des_ede3_cbc", {"3des"}),  # pas « des » : motif plus précis d'abord
    ("openssl::symm::Cipher::des_cbc", {"des"}),
    ("openssl::pkey::Id::ED25519", {"ed25519"}),
    ("openssl::pkey::PKey::generate_x25519", {"x25519"}),
    ("openssl::pkey::PKey::hmac", {"hmac"}),
    ("openssl::rsa::Rsa", {"rsa-signature", "rsa-encryption"}),
    ("openssl::ec::EcKey", {"ecdsa", "ecdh"}),
    ("openssl::pkcs5::pbkdf2_hmac", {"pbkdf2"}),
    ("openssl::pkey::KeyType::ML_DSA_65", {"ml-dsa"}),
    # rand et proptest : un générateur fondé sur ChaCha exécute bien ChaCha
    ("chacha20::ChaCha12Rng", {"chacha20"}),
    ("rand_chacha::ChaCha20Rng", {"chacha20"}),
    ("rand_chacha::ChaChaRng", {"chacha20"}),
    ("nanorand::ChaCha8", {"chacha20"}),
    # Paquets différents, même nom dans le code : `md5` et `md-5`, `sha-1` et `sha1`
    ("md5::compute", {"md5"}),
    ("md5::Context", {"md5"}),
    ("sha1::Sha1", {"sha-1"}),
    # Crates ratées en décembre 2026
    ("sha1_smol::Sha1", {"sha-1"}),
    ("sha1_checked::Sha1", {"sha-1"}),
    ("tiny_keccak::Shake::v256", {"shake256"}),
    ("tiny_keccak::Sha3::v256", {"sha3-256"}),
    ("tiny_keccak::Keccak::v256", {"keccak-256"}),
    ("blake2b_simd::blake2b", {"blake2b"}),
    ("des::Des", {"des"}),
    ("des::TdesEde3", {"3des"}),
    ("cmac::Cmac", {"cmac"}),
    ("aes_gcm_siv::Aes256GcmSiv", {"aes-256-gcm-siv"}),
    ("secp256k1::ecdsa::Signature", {"ecdsa"}),
    ("secp256k1::schnorr::sign", {"schnorr-bip340"}),
    ("secp256k1::ecdh::SharedSecret", {"ecdh"}),
    ("secp256k1::SecretKey", {"ecdsa", "ecdh", "schnorr-bip340"}),
    ("bitcoin_hashes::sha256::Hash", {"sha-256"}),
    ("bitcoin_hashes::Sha256d", {"sha-256"}),  # SHA-256 appliqué deux fois
    ("bitcoin_hashes::Sha512_256", {"sha-512-256"}),
    ("bitcoin_hashes::HmacSha256", {"hmac"}),
    # Ne désignent aucun algorithme précis : traits génériques, encodages, modules fourre-tout
    ("sha2::Digest", set()),
    ("hmac::Mac", set()),
    ("rsa::traits::PublicKeyParts", set()),
    ("rsa::pkcs1::DecodeRsaPrivateKey", set()),
    ("p256::elliptic_curve::sec1::ToSec1Point", set()),
    ("aws_lc_rs::signature", set()),
    ("aws_lc_rs::digest", set()),
    ("hpke::Kem", set()),
    ("openssl::hash::MessageDigest", set()),  # le constructeur choisit l'algorithme
    ("openssl::hash::MessageDigest::from_nid", set()),  # choisi à l'exécution
    ("openssl::pkey::PKey", set()),
    ("openssl::sign::Signer", set()),
    ("openssl::symm::Cipher::camellia_128_cbc", set()),  # absent du catalogue
    ("scrypt::errors::InvalidParams", set()),
    ("shake::Shake", set()),  # générique sur le débit : l'alias choisit la variante
    ("ecdsa::elliptic_curve", set()),  # réexport générique des courbes
    ("ecdsa::Error", set()),
    ("tiny_keccak::Shake", set()),  # le constructeur choisit la variante
    ("tiny_keccak::Hasher", set()),  # trait
    ("nanorand::WyRand", set()),  # générateur non cryptographique
    ("secp256k1::Message", set()),
    ("bitcoin_hashes::Ripemd160", set()),  # absent du catalogue
    ("openssl::pkey::KeyType::ML_KEM_768", set()),  # clé chargeable, encapsulation absente
]


@pytest.mark.parametrize(("path", "expected"), SYMBOL_WITNESSES)
def test_symbol_witnesses(path: str, expected: set[str]) -> None:
    kb = load_knowledge()

    found = {d.algorithm for d in detect_from_uses([UsePath(path, 1)], kb)}
    assert found == expected


def test_sha3_no_longer_provides_shake() -> None:
    # SHAKE a quitté `sha3` pour la crate `shake` (sha3 0.12) : le garder ici annoncerait
    # SHAKE128, « affaibli », pour toute crate qui dépend de sha3.
    kb = load_knowledge()

    assert not {"shake128", "shake256"} & set(kb.crates["sha3"].algorithms)
    assert set(kb.crates["shake"].algorithms) == {"shake128", "shake256"}
