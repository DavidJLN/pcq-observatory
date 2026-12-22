## pqcobs — demo-signer 0.1.0

Cryptographic algorithms detected by pqcobs 0.3.0, with the confidence (0 to 1) of each detection level:

- **N1 (manifest)**: a declared dependency provides the algorithm. It overestimates: depending on a crate does not mean using the algorithm.
- **N2 (source code)**: the algorithm's types or functions appear in the code.

| Algorithm | Classification | N1 (manifest) | N2 (source code) |
|---|---|---|---|
| rsa-encryption | quantum-vulnerable | 0.5 | 0.5 |
| rsa-signature | quantum-vulnerable | 0.5 | 1.0 |
| sha-224 | quantum-weakened | 0.17 | — |
| sha-512-224 | quantum-weakened | 0.17 | — |
| ml-kem | quantum-resistant | 1.0 | — |
| sha-256 | quantum-safe-symmetric | 0.17 | 1.0 |
| sha-384 | quantum-safe-symmetric | 0.17 | — |
| sha-512 | quantum-safe-symmetric | 0.17 | — |
| sha-512-256 | quantum-safe-symmetric | 0.17 | — |

The precision of each level is measured on a hand-labelled corpus: [results](https://github.com/DavidJLN/pcq-observatory/blob/main/detector/tests/corpus/RESULTS.md).
