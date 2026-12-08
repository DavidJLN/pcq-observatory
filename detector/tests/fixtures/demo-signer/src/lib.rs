//! Signe et vérifie des messages avec RSA PKCS#1 v1.5 et SHA-256.
//!
//! Crate de démonstration pour les tests de pqcobs : voir Cargo.toml.

use rsa::pkcs1v15::{Signature, SigningKey, VerifyingKey};
use rsa::signature::{SignatureEncoding, Signer, Verifier};
use rsa::{PrivateKey, PublicKey};
use sha2::Sha256;

/// Signe `message` (signature déterministe : PKCS#1 v1.5 n'utilise pas d'aléa).
pub fn sign(private_key: PrivateKey, message: &[u8]) -> Vec<u8> {
    let signing_key = SigningKey::<Sha256>::new(private_key);
    signing_key.sign(message).to_vec()
}

/// Vérifie qu'une signature produite par [`sign`] correspond bien à `message`.
pub fn verify(public_key: PublicKey, message: &[u8], signature: &[u8]) -> bool {
    let verifying_key = VerifyingKey::<Sha256>::new(public_key);
    match Signature::try_from(signature) {
        Ok(signature) => verifying_key.verify(message, &signature).is_ok(),
        Err(_) => false,
    }
}
