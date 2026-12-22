# State of crates.io, December 2026

[Français](2026-12-etat-crates-io.md) · **English** · [Deutsch](2026-12-etat-crates-io-deutsch.md)

**Where is the cryptography in the 2,000 most downloaded Rust crates, and how far along is its
post-quantum transition?**

Data: crates.io dump of 22 December 2026, the 2,000 most downloaded crates over 90 days.

## Key findings

- **Cryptography is concentrated.** Out of 2,000 crates, we found 77 whose Rust code contains
  cryptography: 40 provide it, 37 use it. At least 9 others embed a library written in C or
  assembly.
- **The post-quantum transition has begun, mostly in one place.** 6 of the 77 crates have
  post-quantum algorithms. The most influential is `rustls`, which offers a hybrid key exchange by
  default. Very widely used HTTP clients, such as `reqwest`, inherit it without choosing anything.
- **12 crates have quantum-vulnerable algorithms and no post-quantum ones**, out of the 17 that
  have vulnerable algorithms.
- **Algorithms that are already broken are more common than quantum-vulnerable ones.** 24 crates
  contain MD5, SHA-1, RC4 or DES, most often because a format or a protocol requires it.

**Main limitation**: we look at what each crate contains itself. We cannot yet say how many crates
inherit `rustls` or `ring` through their dependencies.

## What are we talking about?

A sufficiently powerful quantum computer would break today's public-key cryptography: RSA, ECDSA,
Ed25519, X25519… **"Quantum-vulnerable" therefore does not mean "broken today"**: no such machine
exists yet. A crate named in this report does not have a security flaw for that reason.

Why care now? Because not everything is equally urgent:

- **Key exchange first.** An encrypted conversation can be recorded today and decrypted later.
- **Signatures next.** To forge a signature, you need the machine at the moment the signature is
  verified.

The replacements have been standardized since August 2024:
[ML-KEM](https://csrc.nist.gov/pubs/fips/203/final) for key exchange,
[ML-DSA](https://csrc.nist.gov/pubs/fips/204/final) and
[SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final) for signatures. They are often combined with
a classical algorithm: this is called a **hybrid**, which stays secure as long as one of the two
holds.

Symmetric and hash algorithms, such as AES-256 or SHA-256, keep a sufficient margin.

## Where the cryptography is

Our detector flagged 72 crates. A targeted search added 15 that it had missed. Each of these 87
crates was then checked in its source code:

| | Crates |
|---|---:|
| **Provide** cryptography (`sha2`, `ring`, `aws-lc-rs`…) | 40 |
| **Use** cryptography (`rustls`, `zip`, `redis`…) | 37 |
| Contain none themselves by default | 10 |

The last row includes `reqwest`, `ureq`, `quinn`, `hyper-rustls` and `tokio-rustls`. Their
connections are indeed encrypted, but they delegate that work: none of them chooses its algorithms.
**The choice of cryptography is therefore made in very few crates**, and that is where the
transition will be decided.

To these we must add at least 9 crates that embed C or assembly code, which our detector does not
read: `openssl-src`, `aws-lc-sys`, `secp256k1-sys`, `blst`, `sha2-asm`, `libgit2-sys`, `lzma-sys`,
`liblzma-sys` and `libfuzzer-sys`.

## How far along the post-quantum transition is

| | Provide (40) | Use (37) | Total (77) |
|---|---:|---:|---:|
| Have quantum-vulnerable algorithms | 11 | 6 | 17 |
| of which without any post-quantum | 9 | 3 | 12 |
| Have post-quantum algorithms | 3 | 3 | 6 |

### The six crates with post-quantum algorithms

| Crate | Role | What it contains |
|---|---|---|
| `aws-lc-rs` | provides | ML-KEM, ML-DSA |
| `openssl` | provides | ML-DSA, with OpenSSL 3.5 |
| `ml-kem` | provides | ML-KEM |
| `rustls` | uses | hybrid key exchange (X25519 and P-256 with ML-KEM), ML-DSA signatures |
| `hpke` | uses | ML-KEM, and the X-Wing hybrid |
| `minisign-verify` | uses | SLH-DSA signature verification |

### The leverage of `rustls`

`rustls` implements TLS, the protocol behind HTTPS. By default, it relies on `aws-lc-rs` and offers
the X25519MLKEM768 hybrid key exchange first. Crates built on top of it inherit this, but
**everything depends on the cryptographic backend chosen**:

```mermaid
flowchart LR
    reqwest --> A["rustls<br>with aws-lc-rs"]
    ureq --> A
    A --> H["X25519MLKEM768 hybrid<br>offered first"]
    quinn --> R["rustls<br>with ring"]
    R --> N["no post-quantum"]
```

- `reqwest` and `ureq` offer the hybrid by default. It is used if the server accepts it too.
- `quinn`, which implements QUIC, chooses `ring` by default. `ring` has no post-quantum algorithm.

The same TLS library therefore gives two different results, depending on a default setting that the
application does not necessarily see.

Evidence: in `rustls` 0.23.49, the hybrid is the first group in `DEFAULT_KX_GROUPS`
(`src/crypto/aws_lc_rs/mod.rs:256`), whatever features are enabled. `reqwest` 0.13.5 and `ureq`
3.6.0 enable `aws-lc-rs` by default, `quinn` 0.11.12 enables `rustls-ring`.

### What remains

Of the 12 crates without any post-quantum algorithm, 9 are libraries: `ring`, `rsa`,
`ed25519-dalek`, `x25519-dalek`, `secp256k1`, `k256`, `p256`, `p384` and `p521`. Apart from `ring`,
which is a toolbox, each implements one specific algorithm or curve. They are not expected to
change: it is their users who will have to add something else.

The other 3 use **signatures**:

- `rcgen` creates certificates. ML-DSA already exists there, behind a feature that is not enabled by
  default;
- `sct` verifies the proofs that TLS certificates have been published;
- `google-cloud-auth` signs tokens with RSA, to authenticate to Google Cloud.

For the last two, the crate cannot decide alone: it follows a format set by others.

## The other debt: algorithms that are already broken

24 of the 77 crates contain an algorithm that is broken without a quantum computer: 11 provide it
and 13 use it. SHA-1 comes first (16 crates), then MD5 (8). Yet finding SHA-1 does not prove there
is a flaw. Everything depends on its role, which was examined for each of the 13 crates that use
one.

**In 8 of them, it protects nothing.** It serves as an identifier, a checksum or a step required by
a protocol:

- `redis`: referring to a script already sent to the server;
- `tungstenite` and `headers`: opening a WebSocket connection;
- `windows-core`: computing the identifier of a Windows type;
- `aws-config`: naming a cache file;
- `aws-smithy-checksums`, `google-cloud-storage` and `symphonia-core`: detecting errors in data.

**In the other 5, it plays a security role**, inherited from an old format or protocol:

- `postgres-protocol` and `sqlx-postgres`: PostgreSQL's old password login, with MD5. Both also
  support its replacement, SCRAM-SHA-256;
- `sqlx-mysql`: the `mysql_native_password` login, with SHA-1;
- `lopdf`: the encryption of old PDF documents, with RC4 and MD5;
- `zip`: the WinZip AES format, with SHA-1 inside HMAC, a use that the known SHA-1 collisions do not
  break.

The same obstacle awaits post-quantum cryptography: **an algorithm written into a format or a
protocol long outlives its expiry date**, even when libraries have a replacement.

## Method

1. **Population**: the 2,000 most downloaded crates over 90 days, each in its default version on
   crates.io.
2. **Detection** with our tool, [pqcobs](../detector/README.md) 0.2.0, which reads the declared
   dependencies and then the source code: 72 crates flagged.
3. **Targeted search** in the other 1,928 (known constants, type names, keywords): 15 more Rust
   crates, and 9 that embed C or assembly.
4. **Verification** of the 87 crates in their source code, following
   [written rules](../detector/tests/corpus/README.md) (in French). Each algorithm kept cites the
   file and line that prove it. The labels were prepared with an AI assistant, then approved by the
   author, who settled the doubtful cases.

**The figures in this report come from this verification, not from raw detections.**

### How good the tool was

These are its results before any correction, on the 57 crates labeled for this report (the other
15 detected crates already were). The 95% confidence interval is in brackets.

| Level | Correct findings (precision) | Algorithms found (recall) |
|---|---:|---:|
| Declared dependencies | 40% (26–54%) | 97% (93–99%) |
| Source code | 100% (96–100%) | 39% (21–66%) |

Reading dependencies overestimates: depending on a library does not tell which parts of it are
used. Reading the code invents almost nothing, but misses what a crate implements itself. This
recall only covers crates where the tool had seen something, so it is optimistic. The 15 missed
crates were used to correct version 0.3.0, which finds 12 of them. All measurements are in
[RESULTS.md](../detector/tests/corpus/RESULTS.md) (in French).

## Limitations

- **No indirect dependencies.** This is the main limitation: these figures say where the
  cryptography is, not how many crates depend on it.
- **Minimums.** We also drew 60 crates at random from those without any detection: only one
  contained cryptography, `openssl-src`, in C. This is reassuring, but too little to rule out
  omissions: the actual proportion may range from 0.3% to 9%.
- **Default settings only.** An algorithm behind a feature that is not enabled does not count. An
  application may make other choices.
- **Presence is not use.** A crate may contain an algorithm that your application never calls.
- **A finite catalog.** The tool and the labels cover 71 algorithms. A few, such as Blowfish or
  RIPEMD-160, are not included.
- **A snapshot, not a film.** This first report says nothing about how things are changing.

## What comes next

The next report will follow indirect dependencies, to answer the question left open: what share of
the ecosystem inherits post-quantum cryptography from `rustls`, and what share stays on `ring`?
Until then, the [dashboard](https://davidjln.github.io/pcq-observatory/) shows the tool's raw
detections, which therefore differ from the verified figures in this report.

## Appendix: the 87 verified crates

An asterisk marks a crate that the tool had missed. A row without a dot contains only symmetric or
hash algorithms that are not broken. The details by algorithm are in
[crates.json](data/2026-12/crates.json), and the evidence in the
[labels](../detector/tests/corpus/) (in French).

### Provide cryptography (40)

| Crate | Version | Quantum-vulnerable | Post-quantum | Already broken |
|---|---|:---:|:---:|:---:|
| `aes` | 0.9.4 |  |  |  |
| `aes-gcm` | 0.11.1 |  |  |  |
| `aes-gcm-siv` | 0.12.1 |  |  |  |
| `argon2` | 0.6.0 |  |  |  |
| `aws-lc-rs` | 1.20.0 | ● | ● | ● |
| `bitcoin_hashes` * | 1.2.0 |  |  | ● |
| `blake2` | 0.11.0 |  |  |  |
| `blake2b_simd` * | 1.0.5 |  |  |  |
| `blake3` | 1.8.9 |  |  |  |
| `chacha20` | 0.10.2 |  |  |  |
| `chacha20poly1305` | 0.11.0 |  |  |  |
| `cmac` * | 0.8.0 |  |  |  |
| `des` * | 0.9.0 |  |  | ● |
| `ed25519-dalek` | 3.0.0 | ● |  |  |
| `hkdf` | 0.13.0 |  |  |  |
| `hmac` | 0.13.0 |  |  |  |
| `k256` | 0.14.0 | ● |  |  |
| `md-5` | 0.11.0 |  |  | ● |
| `md5` * | 0.8.1 |  |  | ● |
| `ml-kem` | 0.3.8 |  | ● |  |
| `nanorand` * | 0.8.0 |  |  |  |
| `openssl` | 0.10.83 | ● | ● | ● |
| `p256` | 0.14.0 | ● |  |  |
| `p384` | 0.14.0 | ● |  |  |
| `p521` | 0.14.1 | ● |  |  |
| `pbkdf2` | 0.13.0 |  |  |  |
| `rand_chacha` * | 0.10.1 |  |  |  |
| `rfc6979` | 0.6.0 |  |  |  |
| `ring` | 0.17.14 | ● |  | ● |
| `rsa` | 0.10.0 | ● |  |  |
| `scrypt` | 0.12.0 |  |  |  |
| `secp256k1` * | 0.33.1 | ● |  |  |
| `sha-1` * | 0.10.1 |  |  | ● |
| `sha1` | 0.11.0 |  |  | ● |
| `sha1-checked` | 0.10.0 |  |  | ● |
| `sha1_smol` * | 1.0.1 |  |  | ● |
| `sha2` | 0.11.3 |  |  |  |
| `sha3` | 0.12.0 |  |  |  |
| `shake` | 0.1.0 |  |  |  |
| `x25519-dalek` | 3.0.0 | ● |  |  |

### Use cryptography (37)

| Crate | Version | Quantum-vulnerable | Post-quantum | Already broken |
|---|---|:---:|:---:|:---:|
| `aws-config` | 1.15.0 |  |  | ● |
| `aws-sdk-s3` | 1.166.0 |  |  |  |
| `aws-sigv4` | 1.7.1 |  |  |  |
| `aws-smithy-checksums` | 0.65.2 |  |  | ● |
| `const-random-macro` * | 0.1.18 |  |  |  |
| `google-cloud-auth` | 1.20.0 | ● |  |  |
| `google-cloud-storage` | 1.23.0 |  |  | ● |
| `headers` | 0.4.2 |  |  | ● |
| `hpke` | 0.15.3 | ● | ● |  |
| `lalrpop` | 0.23.2 |  |  |  |
| `lopdf` | 0.48.0 |  |  | ● |
| `lzma-rust2` | 0.27.0 |  |  |  |
| `minisign-verify` * | 0.3.2 | ● | ● |  |
| `native-tls` | 0.2.18 |  |  |  |
| `oauth2` | 5.0.0 |  |  |  |
| `postgres-protocol` | 0.6.13 |  |  | ● |
| `proptest` | 1.12.0 |  |  |  |
| `quinn-proto` | 0.11.19 |  |  |  |
| `rand` | 0.10.5 |  |  |  |
| `rcgen` | 0.14.12 | ● |  |  |
| `redis` * | 1.8.5 |  |  | ● |
| `rmcp` | 3.16.0 |  |  |  |
| `rust-embed-utils` | 8.14.0 |  |  |  |
| `rustls` | 0.23.49 | ● | ● |  |
| `sct` | 0.7.1 | ● |  |  |
| `sqlx-mysql` | 0.9.1 |  |  | ● |
| `sqlx-postgres` | 0.9.1 |  |  | ● |
| `ssh-key` | 0.7.1 |  |  |  |
| `symphonia-core` * | 0.6.1 |  |  | ● |
| `tauri-codegen` | 2.8.1 |  |  |  |
| `termwiz` | 0.23.3 |  |  |  |
| `tokio-postgres-rustls` | 0.14.0 |  |  |  |
| `tungstenite` | 0.30.0 |  |  | ● |
| `wezterm-blob-leases` | 0.1.1 |  |  |  |
| `windows-core` * | 0.101.0 |  |  | ● |
| `wry` | 0.58.2 |  |  |  |
| `zip` | 9.10.0 |  |  | ● |

### Contain none themselves by default (10)

`ecdsa` 0.17.1, `hyper-rustls` 0.27.11, `jsonschema` 0.67.0, `metrics-exporter-prometheus` 0.19.0, `quinn` 0.11.12, `reqwest` 0.13.5, `rustls-platform-verifier` 0.7.1, `sqlx-macros-core` 0.9.1, `tokio-rustls` 0.26.6, `ureq` 3.6.0.

## Reproducing the figures

The crate counts come from the files in [`data/2026-12/`](data/2026-12/), produced by versioned
queries. The command is described in [this folder's README](README.md) (in French).
