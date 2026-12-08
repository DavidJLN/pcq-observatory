"""Tests de la *vraie* base de connaissances, embarquée dans le paquet (phase 0, étape 2).

`test_knowledge.py` vérifie le chargeur sur de petites bases fabriquées. Ici, on vérifie les
données elles-mêmes : qu'elles se chargent (donc qu'elles respectent toutes les règles du
chargeur), qu'elles couvrent le périmètre décidé, et qu'elles ne contiennent rien de superflu.
"""

import pytest

from pqcobs.knowledge import Classification, CrateKind, load_knowledge

# Périmètre validé en phase 0. Ajouter une crate ici *avant* de l'ajouter à la base.
EXPECTED_CRATES = {
    # Asymétrique classique
    "rsa", "p256", "p384", "k256", "ed25519-dalek", "x25519-dalek", "dsa",
    # Symétrique
    "aes", "aes-gcm", "chacha20", "chacha20poly1305",
    # Hachage
    "sha2", "sha3", "blake2", "blake3", "sha1", "md-5",
    # MAC / dérivation de clé
    "hmac", "hkdf", "pbkdf2", "argon2",
    # Boîtes à outils
    "ring", "openssl", "aws-lc-rs", "rustls",
    # Post-quantique
    "ml-kem", "ml-dsa", "slh-dsa", "pqcrypto-mlkem", "pqcrypto-mldsa", "oqs", "libcrux-ml-kem",
}  # fmt: skip

# `oqs` propose une quinzaine de schémas post-quantiques : en dépendre ne dit pas lequel.
TOOLKITS = {"ring", "openssl", "aws-lc-rs", "rustls", "oqs"}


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


def test_every_algorithm_is_used_by_a_crate() -> None:
    # Le catalogue se déduit des crates : un algorithme qu'aucune crate ne cite est une entrée
    # spéculative, à retirer (ou il manque la crate qui l'implémente).
    kb = load_knowledge()

    used = {algorithm_id for crate in kb.crates.values() for algorithm_id in crate.algorithms}
    assert set(kb.algorithms) - used == set()
