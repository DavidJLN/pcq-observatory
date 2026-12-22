# pqcobs

<!-- Page d'accueil du paquet sur PyPI, en anglais (public international, par exception à la
règle « docs en français » du dépôt). Liens absolus uniquement (un lien relatif y serait
cassé), et chiffres repris de detector/tests/corpus/RESULTS.md, à tenir à jour avec lui. -->

Detects the cryptography used by a Rust crate and produces its **CBOM** (*Cryptographic Bill
of Materials*, an inventory of its cryptography) in the
[CycloneDX 1.7](https://cyclonedx.org/) format, with the post-quantum classification of each
algorithm: vulnerable to a quantum computer (RSA, ECDSA, X25519…), quantum-resistant (ML-KEM,
ML-DSA…), hybrid, weakened or safe symmetric, already broken (MD5, SHA-1).

It is the detector of [pqc-observatory](https://github.com/DavidJLN/pcq-observatory), an
observatory of the post-quantum readiness of crates.io.

> **Alpha release.** The command-line interface and the details of the CBOM may still
> change. Precision is measured and published (see below): read it before relying on a
> result.

## Installation

Python 3.12 or later.

```sh
pip install pqcobs
```

## Usage

The command analyses a crate's folder, the one that contains its `Cargo.toml`:

```sh
pqcobs scan path/to/my-crate                     # CBOM on standard output
pqcobs scan path/to/my-crate -o my-crate.cbom.json
pqcobs --version
```

Each algorithm found becomes a component of the CBOM, with its classification, how it was
detected and a confidence between 0 and 1. Excerpt (the free-text evidence values are
currently written in French):

```json
{
  "type": "cryptographic-asset",
  "name": "RSA (signature)",
  "evidence": {
    "identity": [{
      "field": "name",
      "confidence": 1.0,
      "methods": [
        { "technique": "manifest-analysis", "confidence": 0.5, "value": "dépendance rsa 0.10.0" },
        { "technique": "source-code-analysis", "confidence": 1.0, "value": "rsa::pkcs1v15::Signature" }
      ]
    }],
    "occurrences": [{ "location": "src/lib.rs", "line": 5, "symbol": "rsa::pkcs1v15::Signature" }]
  },
  "properties": [{ "name": "pqcobs:classification", "value": "quantum-vulnerable" }]
}
```

The CBOM is reproducible: the same analysed code gives the same document, byte for byte.

### Human-readable summary

Since 0.2.0, `pqcobs summary` turns a CBOM into a Markdown table, one row per algorithm, with
its classification and the confidence of each detection level. Rows are sorted by urgency
(already broken first, then quantum-vulnerable, and so on). It reports, it does not judge:
no threshold, no pass/fail.

```sh
pqcobs summary my-crate.cbom.json                    # Markdown on standard output
pqcobs summary my-crate.cbom.json >> "$GITHUB_STEP_SUMMARY"   # GitHub Actions job summary
```

```markdown
| Algorithm | Classification | N1 (manifest) | N2 (source code) |
|---|---|---|---|
| rsa-signature | quantum-vulnerable | 0.5 | 1.0 |
| ml-kem | quantum-resistant | 1.0 | — |
| sha-256 | quantum-safe-symmetric | 0.17 | 1.0 |
```

The summary reads the CBOM, not the code: it works on any CBOM written by `pqcobs scan`, and
falls back to the algorithm name and an `unknown` classification for CBOMs from other tools.

## Two detection levels

- **N1, manifest**: the declared dependencies (`Cargo.toml`, `Cargo.lock`), linked to
  algorithms by a knowledge base (50 crates, 71 algorithms). Fast, but depending on a crate
  does not mean using all of its algorithms: N1 overestimates.
- **N2, source code**: the Rust code actually compiled by a default install, parsed with
  [tree-sitter](https://tree-sitter.github.io/) (`use` statements, paths such as
  `md5::Md5::new()`), with file and line. Test code, disabled features and the build script
  (`build.rs`) are excluded.

## Measured precision

On a corpus of 51 hand-labelled crates
([detailed figures](https://github.com/DavidJLN/pcq-observatory/blob/main/detector/tests/corpus/RESULTS.md)):

| Level | Precision | Recall |
|---|---:|---:|
| N1, manifest | 0.37 (95% CI 0.23–0.50) | 0.97 |
| N2, source code | 0.96 | 0.74 |

In practice, **N2 is the reliable level**; N1 is a wide net (almost nothing escapes it, but
it reports far too much). These figures are optimistic, since the detector was tuned on part
of these crates; on randomly drawn batches measured before any correction, N1 precision drops
to 0.11 among crates that depend on a cryptographic library.

Main limitations: what a crate implements itself, without a library, escapes both levels;
algorithms negotiated at runtime (`rustls`, `russh`) escape N2; transitive propagation
through the dependency graph is not done yet. The full list is in the
[known limitations](https://github.com/DavidJLN/pcq-observatory/blob/main/README-english.md#known-limitations).

## License

[MIT](https://github.com/DavidJLN/pcq-observatory/blob/main/LICENSE).
