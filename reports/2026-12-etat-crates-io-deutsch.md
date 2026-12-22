# Zustand von crates.io, Dezember 2026

[Français](2026-12-etat-crates-io.md) · [English](2026-12-etat-crates-io-english.md) · **Deutsch**

**Wo steckt die Kryptografie in den 2.000 meistgeladenen Rust-Crates, und wie weit ist ihr
Übergang zur Post-Quanten-Kryptografie?**

Daten: crates.io-Dump vom 22. Dezember 2026, die 2.000 meistgeladenen Crates über 90 Tage.

## Das Wichtigste

- **Die Kryptografie ist konzentriert.** Unter 2.000 Crates haben wir 77 gefunden, deren Rust-Code
  Kryptografie enthält: 40 stellen sie bereit, 37 verwenden sie. Mindestens 9 weitere betten eine
  Bibliothek in C oder Assembler ein.
- **Der Post-Quanten-Übergang hat begonnen, vor allem an einer Stelle.** 6 der 77 Crates enthalten
  Post-Quanten-Algorithmen. Die einflussreichste ist `rustls`, das standardmäßig einen hybriden
  Schlüsselaustausch anbietet. Sehr verbreitete HTTP-Clients wie `reqwest` erben ihn, ohne selbst
  etwas auszuwählen.
- **12 Crates haben quantenverwundbare Algorithmen und keinerlei Post-Quanten-Algorithmen**, von 17
  Crates mit verwundbaren Algorithmen.
- **Bereits gebrochene Algorithmen sind häufiger als quantenverwundbare.** 24 Crates enthalten MD5,
  SHA-1, RC4 oder DES, meist weil ein Format oder ein Protokoll es vorschreibt.

**Wichtigste Einschränkung**: Wir betrachten, was jede Crate selbst enthält. Wie viele Crates
`rustls` oder `ring` über ihre Abhängigkeiten erben, können wir noch nicht sagen.

## Worum geht es?

Ein ausreichend leistungsfähiger Quantencomputer würde die heutige Public-Key-Kryptografie brechen:
RSA, ECDSA, Ed25519, X25519… **„Quantenverwundbar“ bedeutet also nicht „heute gebrochen“**: Eine
solche Maschine gibt es noch nicht. Eine in diesem Bericht genannte Crate hat deshalb noch keine
Sicherheitslücke.

Warum sich jetzt darum kümmern? Weil nicht alles gleich dringend ist:

- **Zuerst der Schlüsselaustausch.** Eine verschlüsselte Verbindung kann heute aufgezeichnet und
  später entschlüsselt werden.
- **Dann die Signaturen.** Um eine Signatur zu fälschen, braucht man die Maschine in dem Moment, in
  dem die Signatur geprüft wird.

Die Nachfolger sind seit August 2024 standardisiert:
[ML-KEM](https://csrc.nist.gov/pubs/fips/203/final) für den Schlüsselaustausch,
[ML-DSA](https://csrc.nist.gov/pubs/fips/204/final) und
[SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final) für Signaturen. Oft werden sie mit einem
klassischen Algorithmus kombiniert: Man spricht von einem **Hybrid**, der sicher bleibt, solange
einer der beiden hält.

Symmetrische Algorithmen und Hashfunktionen wie AES-256 oder SHA-256 behalten eine ausreichende
Sicherheitsmarge.

## Wo die Kryptografie steckt

Unser Detektor hat 72 Crates gemeldet. Eine gezielte Suche ergab 15 weitere, die er übersehen
hatte. Jede dieser 87 Crates wurde anschließend in ihrem Quellcode überprüft:

| | Crates |
|---|---:|
| **Stellen** Kryptografie **bereit** (`sha2`, `ring`, `aws-lc-rs`…) | 40 |
| **Verwenden** Kryptografie (`rustls`, `zip`, `redis`…) | 37 |
| Enthalten standardmäßig selbst keine | 10 |

Zur letzten Zeile gehören `reqwest`, `ureq`, `quinn`, `hyper-rustls` und `tokio-rustls`. Ihre
Verbindungen sind durchaus verschlüsselt, aber sie geben diese Aufgabe ab: Keine wählt ihre
Algorithmen selbst. **Die Wahl der Kryptografie fällt also in sehr wenigen Crates**, und genau dort
entscheidet sich der Übergang.

Hinzu kommen mindestens 9 Crates, die C- oder Assemblercode einbetten, den unser Detektor nicht
liest: `openssl-src`, `aws-lc-sys`, `secp256k1-sys`, `blst`, `sha2-asm`, `libgit2-sys`, `lzma-sys`,
`liblzma-sys` und `libfuzzer-sys`.

## Wie weit der Post-Quanten-Übergang ist

| | Stellen bereit (40) | Verwenden (37) | Gesamt (77) |
|---|---:|---:|---:|
| Haben quantenverwundbare Algorithmen | 11 | 6 | 17 |
| davon ohne jeden Post-Quanten-Algorithmus | 9 | 3 | 12 |
| Haben Post-Quanten-Algorithmen | 3 | 3 | 6 |

### Die sechs Crates mit Post-Quanten-Algorithmen

| Crate | Rolle | Was sie enthält |
|---|---|---|
| `aws-lc-rs` | stellt bereit | ML-KEM, ML-DSA |
| `openssl` | stellt bereit | ML-DSA, mit OpenSSL 3.5 |
| `ml-kem` | stellt bereit | ML-KEM |
| `rustls` | verwendet | hybrider Schlüsselaustausch (X25519 und P-256 mit ML-KEM), ML-DSA-Signaturen |
| `hpke` | verwendet | ML-KEM und der Hybrid X-Wing |
| `minisign-verify` | verwendet | Prüfung von SLH-DSA-Signaturen |

### Die Hebelwirkung von `rustls`

`rustls` implementiert TLS, das Protokoll hinter HTTPS. Standardmäßig stützt es sich auf `aws-lc-rs`
und bietet den hybriden Schlüsselaustausch X25519MLKEM768 als ersten an. Darauf aufbauende Crates
erben ihn, aber **alles hängt vom gewählten kryptografischen Backend ab**:

```mermaid
flowchart LR
    reqwest --> A["rustls<br>mit aws-lc-rs"]
    ureq --> A
    A --> H["Hybrid X25519MLKEM768<br>zuerst angeboten"]
    quinn --> R["rustls<br>mit ring"]
    R --> N["kein Post-Quanten-Algorithmus"]
```

- `reqwest` und `ureq` bieten den Hybrid standardmäßig an. Er wird genutzt, wenn auch der Server ihn
  akzeptiert.
- `quinn`, das QUIC implementiert, wählt standardmäßig `ring`. `ring` hat keinen
  Post-Quanten-Algorithmus.

Dieselbe TLS-Bibliothek führt also zu zwei verschiedenen Ergebnissen, je nach einer
Standardeinstellung, die für die Anwendung nicht unbedingt sichtbar ist.

Belege: In `rustls` 0.23.49 ist der Hybrid die erste Gruppe in `DEFAULT_KX_GROUPS`
(`src/crypto/aws_lc_rs/mod.rs:256`), unabhängig von den aktivierten Features. `reqwest` 0.13.5 und
`ureq` 3.6.0 aktivieren standardmäßig `aws-lc-rs`, `quinn` 0.11.12 aktiviert `rustls-ring`.

### Was noch fehlt

Von den 12 Crates ohne jeden Post-Quanten-Algorithmus sind 9 Bibliotheken: `ring`, `rsa`,
`ed25519-dalek`, `x25519-dalek`, `secp256k1`, `k256`, `p256`, `p384` und `p521`. Abgesehen von
`ring`, einem Werkzeugkasten, implementiert jede einen bestimmten Algorithmus oder eine bestimmte
Kurve. Von ihnen wird keine Änderung erwartet: Ihre Nutzer werden etwas anderes hinzufügen müssen.

Die 3 übrigen verwenden **Signaturen**:

- `rcgen` erzeugt Zertifikate. ML-DSA gibt es dort bereits, hinter einem Feature, das standardmäßig
  nicht aktiviert ist;
- `sct` prüft die Nachweise, dass TLS-Zertifikate veröffentlicht wurden;
- `google-cloud-auth` signiert Tokens mit RSA, um sich bei Google Cloud anzumelden.

Bei den beiden letzten kann die Crate nicht allein entscheiden: Sie folgt einem Format, das andere
festgelegt haben.

## Die andere Altlast: bereits gebrochene Algorithmen

24 der 77 Crates enthalten einen Algorithmus, der auch ohne Quantencomputer gebrochen ist: 11
stellen ihn bereit, 13 verwenden ihn. An erster Stelle steht SHA-1 (16 Crates), dann MD5 (8). Ein
Fund von SHA-1 beweist aber noch keine Sicherheitslücke. Alles hängt von seiner Rolle ab, die für
jede der 13 verwendenden Crates untersucht wurde.

**In 8 davon schützt er nichts.** Er dient als Kennung, als Prüfsumme oder als Schritt, den ein
Protokoll vorschreibt:

- `redis`: ein bereits an den Server gesendetes Skript bezeichnen;
- `tungstenite` und `headers`: eine WebSocket-Verbindung öffnen;
- `windows-core`: die Kennung eines Windows-Typs berechnen;
- `aws-config`: eine Cache-Datei benennen;
- `aws-smithy-checksums`, `google-cloud-storage` und `symphonia-core`: Fehler in Daten erkennen.

**In den 5 übrigen spielt er eine Sicherheitsrolle**, geerbt von einem alten Format oder Protokoll:

- `postgres-protocol` und `sqlx-postgres`: die alte Passwortanmeldung von PostgreSQL mit MD5. Beide
  unterstützen auch den Nachfolger SCRAM-SHA-256;
- `sqlx-mysql`: die Anmeldung `mysql_native_password` mit SHA-1;
- `lopdf`: die Verschlüsselung alter PDF-Dokumente mit RC4 und MD5;
- `zip`: das Format WinZip AES mit SHA-1 innerhalb von HMAC, eine Verwendung, die durch die
  bekannten SHA-1-Kollisionen nicht gebrochen wird.

Dasselbe Hindernis erwartet die Post-Quanten-Kryptografie: **Ein Algorithmus, der in einem Format
oder Protokoll festgeschrieben ist, überlebt sein Verfallsdatum lange**, selbst wenn die
Bibliotheken einen Nachfolger haben.

## Methode

1. **Population**: die 2.000 meistgeladenen Crates über 90 Tage, jeweils in ihrer Standardversion
   auf crates.io.
2. **Erkennung** mit unserem Werkzeug [pqcobs](../detector/README.md) 0.2.0 (README auf Englisch),
   das erst die deklarierten Abhängigkeiten und dann den Quellcode liest: 72 Crates gemeldet.
3. **Gezielte Suche** in den übrigen 1.928 (bekannte Konstanten, Typnamen, Schlüsselwörter): 15
   weitere Rust-Crates und 9, die C oder Assembler einbetten.
4. **Überprüfung** der 87 Crates in ihrem Quellcode, nach
   [schriftlichen Regeln](../detector/tests/corpus/README.md) (auf Französisch). Zu jedem
   festgehaltenen Algorithmus sind Datei und Zeile angegeben, die ihn belegen. Die Annotationen wurden
   mit einem KI-Assistenten vorbereitet und dann vom Autor bestätigt, der die Zweifelsfälle
   entschieden hat.

**Die Zahlen dieses Berichts stammen aus dieser Überprüfung, nicht aus den Rohdaten des Detektors.**

### Wie gut das Werkzeug war

Dies sind seine Ergebnisse vor jeder Korrektur, für die 57 Crates, die für diesen Bericht
annotiert wurden (die 15 anderen erkannten Crates waren es bereits). In Klammern steht das
95-%-Konfidenzintervall.

| Ebene | Richtige Meldungen (Präzision) | Gefundene Algorithmen (Recall) |
|---|---:|---:|
| Deklarierte Abhängigkeiten | 40 % (26–54 %) | 97 % (93–99 %) |
| Quellcode | 100 % (96–100 %) | 39 % (21–66 %) |

Das Lesen der Abhängigkeiten überschätzt: Von einer Bibliothek abzuhängen, sagt nicht, was davon
verwendet wird. Das Lesen des Codes erfindet fast nichts, übersieht aber, was eine Crate selbst
implementiert. Dieser Recall bezieht sich nur auf Crates, in denen das Werkzeug etwas gesehen hatte,
und ist daher optimistisch. Anhand der 15 übersehenen Crates wurde die Version 0.3.0 korrigiert, die
12 davon findet. Alle Messungen stehen in [RESULTS.md](../detector/tests/corpus/RESULTS.md) (auf
Französisch).

## Einschränkungen

- **Keine indirekten Abhängigkeiten.** Das ist die wichtigste Einschränkung: Diese Zahlen sagen, wo
  die Kryptografie steckt, nicht, wie viele Crates von ihr abhängen.
- **Mindestwerte.** Wir haben außerdem 60 Crates zufällig aus denen ohne Erkennung gezogen: Nur eine
  enthielt Kryptografie, `openssl-src`, in C. Das ist beruhigend, reicht aber nicht, um Lücken
  auszuschließen: Der tatsächliche Anteil kann zwischen 0,3 % und 9 % liegen.
- **Nur Standardeinstellungen.** Ein Algorithmus hinter einem nicht aktivierten Feature zählt nicht.
  Eine Anwendung kann andere Entscheidungen treffen.
- **Vorhanden heißt nicht verwendet.** Eine Crate kann einen Algorithmus enthalten, den Ihre
  Anwendung nie aufruft.
- **Ein endlicher Katalog.** Werkzeug und Annotationen decken 71 Algorithmen ab. Einige, etwa Blowfish
  oder RIPEMD-160, fehlen.
- **Eine Momentaufnahme, kein Film.** Dieser erste Bericht sagt nichts über die Entwicklung aus.

## Wie es weitergeht

Der nächste Bericht wird die indirekten Abhängigkeiten verfolgen, um die offene Frage zu
beantworten: Welcher Teil des Ökosystems erbt die Post-Quanten-Kryptografie von `rustls`, und
welcher Teil bleibt bei `ring`? Bis dahin zeigt das
[Dashboard](https://davidjln.github.io/pcq-observatory/) die Rohdaten des Detektors, die daher von
den überprüften Zahlen dieses Berichts abweichen.

## Anhang: die 87 überprüften Crates

Ein Sternchen kennzeichnet eine Crate, die das Werkzeug übersehen hatte. Eine Zeile ohne Punkt
enthält nur symmetrische Algorithmen oder Hashfunktionen, die nicht gebrochen sind. Die Einzelheiten
je Algorithmus stehen in [crates.json](data/2026-12/crates.json), die Belege in den
[Annotationen](../detector/tests/corpus/) (auf Französisch).

### Stellen Kryptografie bereit (40)

| Crate | Version | Quantenverwundbar | Post-Quanten | Bereits gebrochen |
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

### Verwenden Kryptografie (37)

| Crate | Version | Quantenverwundbar | Post-Quanten | Bereits gebrochen |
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

### Enthalten standardmäßig selbst keine (10)

`ecdsa` 0.17.1, `hyper-rustls` 0.27.11, `jsonschema` 0.67.0, `metrics-exporter-prometheus` 0.19.0, `quinn` 0.11.12, `reqwest` 0.13.5, `rustls-platform-verifier` 0.7.1, `sqlx-macros-core` 0.9.1, `tokio-rustls` 0.26.6, `ureq` 3.6.0.

## Die Zahlen nachrechnen

Die Crate-Zahlen stammen aus den Dateien in [`data/2026-12/`](data/2026-12/), die von versionierten
Abfragen erzeugt werden. Der Befehl ist in der [README dieses Ordners](README.md) beschrieben (auf
Französisch).
