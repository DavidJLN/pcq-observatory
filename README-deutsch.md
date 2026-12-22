[Français](README.md) · [English](README-english.md) · **Deutsch**

# pqc-observatory

> Ein Observatorium für die Post-Quanten-Bereitschaft des Open-Source-Ökosystems.

*Dies ist eine Übersetzung der französischen [README](README.md), die maßgeblich bleibt. Die
übrige Dokumentation des Repositorys (Unter-READMEs, Code-Kommentare, `RESULTS.md`) ist auf
Französisch verfasst.*

**Erster Bericht: [Zustand von crates.io, Dezember 2026](reports/2026-12-etat-crates-io-deutsch.md).
Von den 2.000 meistheruntergeladenen Crates enthalten 77 Kryptographie in ihrem Rust-Code, und 6
davon Post-Quanten-Algorithmen. Der Übergang entscheidet sich vor allem in `rustls`.**

**Status: Die fünf geplanten Phasen sind abgeschlossen.** Die Pipeline scannt die 2.000
meistheruntergeladenen Crates, danach bei jeder wöchentlichen Aktualisierung nur noch ihre neuen
Versionen, und das Warehouse speichert die Historie ihres Post-Quanten-Status, Dump für Dump. Der
Detektor ist auf PyPI veröffentlicht, die GitHub Action ist verfügbar, und das Dashboard ist auf
Französisch, Englisch und Deutsch online:
[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/). Nächster
Schritt: die indirekten Abhängigkeiten (Ebene N3) verfolgen, für den nächsten Bericht.

Die Migration zur Post-Quanten-Kryptographie beginnt mit einer **Bestandsaufnahme**: Welche
Algorithmen werden wo verwendet, und welche davon wird ein Quantencomputer brechen (RSA, ECDSA,
ECDH…)? Dieses Projekt automatisiert diese Bestandsaufnahme für das Rust-Ökosystem (crates.io):
Es erzeugt für jedes Projekt eine **CBOM** (Cryptographic Bill of Materials) im
Standardformat CycloneDX und fasst die Ergebnisse dann zusammen, um die Entwicklung des
Ökosystems über die Zeit zu verfolgen.

## Hintergrund

### Die Bedrohung durch Quantencomputer

Die heutige Public-Key-Kryptographie beruht auf zwei schweren mathematischen Problemen: dem
Faktorisieren großer Zahlen (RSA) und der Berechnung diskreter Logarithmen (Diffie-Hellman,
elliptische Kurven: ECDSA, ECDH, Ed25519, X25519). Ein ausreichend großer Quantencomputer
könnte sie mit dem **Shor-Algorithmus** (1994) in vertretbarer Zeit lösen: Diese Algorithmen
wären dann gebrochen, unabhängig von der Schlüssellänge.

Symmetrische Kryptographie (AES, ChaCha20) und Hashfunktionen (SHA-2, SHA-3) sind weniger
betroffen: Der **Grover-Algorithmus** halbiert ihre Sicherheit nur ungefähr. AES-256 behält
damit einen komfortablen Spielraum, AES-128 wird knapp.

Einen solchen Computer gibt es noch nicht, doch die Bedrohung ist bereits real: Ein Angreifer
kann verschlüsselte Kommunikation **heute aufzeichnen** und **später entschlüsseln** (*harvest
now, decrypt later*). Alle Daten, die mehrere Jahre vertraulich bleiben müssen, sind also schon
jetzt gefährdet.

### Die Antwort: neue Standards und eine Migration

Das NIST (die US-amerikanische Normungsbehörde) hat im August 2024 die ersten
Post-Quanten-Standards veröffentlicht. Sie beruhen auf Problemen, die ein Quantencomputer nicht
effizient lösen kann:

- **ML-KEM** (FIPS 203, vormals Kyber): Schlüsselaustausch;
- **ML-DSA** (FIPS 204, vormals Dilithium) und **SLH-DSA** (FIPS 205, vormals SPHINCS+):
  Signaturen.

HQC wurde 2025 als zweiter Schlüsselaustauschmechanismus mit anderem Aufbau ausgewählt. Die
Behörden (NIST, ANSSI in Frankreich, die Europäische Union) legen
Migrationszeitpläne mit Zielhorizont 2030–2035 fest und empfehlen für die Übergangszeit häufig
**hybride** Verfahren, die einen klassischen mit einem Post-Quanten-Algorithmus kombinieren
(zum Beispiel X25519MLKEM768 in TLS).

### Warum das schon heute ein Thema der Cybersicherheit ist

*Stand: Dezember 2026. Die Zeitpläne ändern sich, maßgeblich sind die
[zitierten Texte](#zitierte-texte).*

- **Moscas Ungleichung.** Müssen Daten *x* Jahre vertraulich bleiben und dauert eine Migration
  *y* Jahre, dann ist es bereits zu spät, sobald *x + y* die Zeit *z* bis zum Eintreffen eines
  Quantencomputers übersteigt, der RSA und elliptische Kurven brechen kann. Niemand kennt *z*;
  aber *y* bemisst sich für eine große Organisation in Jahren, und *x* liegt bei Gesundheits-,
  Verteidigungs- oder Geschäftsgeheimnisdaten über zehn Jahren. *Harvest now, decrypt later*
  macht die Frage zu einer gegenwärtigen, nicht zu einer zukünftigen.
- **Auch Signaturen leben lange.** Ein Schlüssel, der Firmware, Updates oder
  Root-Zertifikate signiert, ist oft jahrelang im Einsatz. Eine morgen fälschbare Signatur
  bedeutet ein bösartiges Update, das als echt akzeptiert wird: Auch die Migration der
  Signaturen muss also vorausgeplant werden.
- **Die Behörden haben Fristen gesetzt.** In den USA kündigt das NIST (Bericht NIST IR 8547,
  im Oktober 2026 finalisiert) RSA und elliptische Kurven nach 2030 ab und verbietet sie nach
  2035 in seinen Standards. Bundesbehörden inventarisieren ihre Kryptographie seit 2023
  jährlich (OMB-Memorandum M-23-02) und müssen seit Juni 2026 bis Ende 2030 für den
  Schlüsselaustausch ihrer sensibelsten Systeme, dann 2031 für ihre Signaturen auf
  Post-Quanten-Kryptographie umstellen (OMB-Memorandum M-26-15). Für Systeme der nationalen
  Sicherheit gelten die eigenen Vorgaben der NSA (CNSA 2.0). Die Europäische Union hat 2025 einen koordinierten
  Fahrplan verabschiedet: erste Schritte bis Ende 2026, Migration der Hochrisikosysteme bis
  2030, so weit wie möglich bis 2035. In Frankreich empfiehlt die ANSSI einen schrittweisen
  Übergang mit hybriden Verfahren.
- **Kryptographie versteckt sich in der Software-Lieferkette.** Eine moderne Anwendung bringt
  Hunderte von Open-Source-Abhängigkeiten mit, und oft ist es eine davon, manchmal eine
  indirekte, die verschlüsselt oder signiert. Die Transparenzpflichten nehmen zu: Der
  europäische *Cyber Resilience Act* verpflichtet Hersteller digitaler Produkte, ihre
  Komponenten zu dokumentieren (SBOM). Eine Bestandsaufnahme der Open-Source-Kryptographie ist
  die natürliche Fortsetzung dieser Bemühungen.
- **Krypto-Agilität ist Pflicht.** Die erste Migration wird nicht die letzte sein: Neue
  Standards kommen (HQC), andere werden vielleicht geschwächt. Jederzeit zu wissen, welcher
  Algorithmus wo verwendet wird, ist die Voraussetzung, um ihn schnell austauschen zu können.
- **Das klassische Risiko ist nicht verschwunden.** MD5 und SHA-1 sind seit Langem gebrochen,
  ganz ohne Quantencomputer, und dennoch weiterhin im Umlauf. Die Bestandsaufnahme macht auch
  sie sichtbar: Die Klasse `classically-broken` hat Vorrang vor allen anderen, da sie das
  unmittelbarste Risiko darstellt.

### Das Problem: Man kann nur migrieren, was man kennt

Jede Migration beginnt mit einer **kryptographischen Bestandsaufnahme**: Welche Algorithmen
werden wo und mit welchen Parametern verwendet? Das Format **CBOM** (*Cryptographic Bill of
Materials*), 2024 in CycloneDX aufgenommen, standardisiert diese Bestandsaufnahme. Sie von Hand
zu erstellen ist jedoch aufwendig, und Kryptographie verbirgt sich oft in Abhängigkeiten.

### Was dieses Projekt leistet

pqc-observatory automatisiert diese Bestandsaufnahme für das Rust-Ökosystem. Es wurde gewählt,
weil crates.io seine Metadaten und seinen Abhängigkeitsgraphen veröffentlicht und weil Rust für
Infrastruktur und Kryptographie viel genutzt wird. Für jede Crate erzeugt der Detektor eine
CBOM; zusammengefasst beantworten diese CBOMs die Frage: **Welcher Anteil des Ökosystems ist
bereit für Post-Quanten-Kryptographie, und wie entwickelt sich das?**

Das Hauptrisiko eines solchen Werkzeugs ist das **falsch Positive**: Kryptographie zu melden,
wo keine ist, verfälscht jede Statistik. Daher ein Grundsatz: Jede Erkennung trägt ihre Ebene
und eine Konfidenz, und die Präzision wird auf einem von Hand annotierten Korpus gemessen und
veröffentlicht.

### Zitierte Texte

- NIST, [Genehmigung von FIPS 203, 204 und 205](https://csrc.nist.gov/news/2024/postquantum-cryptography-fips-approved) (August 2024) und
  [Auswahl von HQC](https://www.nist.gov/news-events/news/2025/03/nist-selects-hqc-fifth-algorithm-post-quantum-encryption) (März 2025).
- NIST, [IR 8547, *Transition to Post-Quantum Cryptography Standards*](https://csrc.nist.gov/pubs/ir/8547/final)
  (endgültige Fassung, Oktober 2026).
- OMB, Memoranden [M-23-02, *Migrating to Post-Quantum Cryptography*](https://bidenwhitehouse.archives.gov/wp-content/uploads/2022/11/M-23-02-M-Memo-on-Migrating-to-Post-Quantum-Cryptography.pdf)
  (November 2022) und [M-26-15, *Execution of the Migration to Post-Quantum
  Cryptography*](https://www.whitehouse.gov/wp-content/uploads/2026/06/M-26-15-Execution-of-the-Migration-to-Post-Quantum-Cryptography.pdf) (Juni 2026).
- NSA, [Ankündigung von CNSA 2.0](https://www.nsa.gov/Press-Room/News-Highlights/Article/Article/3148990/nsa-releases-future-quantum-resistant-qr-algorithm-requirements-for-national-se/) (September 2022).
- Europäische Union, [*A Coordinated Implementation Roadmap for the Transition to Post-Quantum
  Cryptography*](https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography) (Juni 2025).
- ANSSI, [*ANSSI views on the Post-Quantum Cryptography transition (2023 follow up)*](https://messervices.cyber.gouv.fr/guides/en-follow-position-paper-post-quantum-cryptography)
  (Dezember 2023, auf Englisch).
- Europäische Union, [Verordnung (EU) 2024/2847, *Cyber Resilience Act*](https://eur-lex.europa.eu/eli/reg/2024/2847/oj).
- M. Mosca, [*Cybersecurity in an era with quantum computers: will we be ready?*](https://ia.cr/2015/1075)
  (2015), Ursprung von Moscas Ungleichung.

## Fortschritt

| Phase | Inhalt | Stand |
|---|---|---|
| 0 | Konzeption: Wissensbasis, CBOM-Schema, Testkorpus | fertig |
| 1 | Detektor N1 + N2 + CBOM-Ausgabe + CLI | fertig |
| 2 | Pipeline: Scan von ~2.000 Crates von crates.io | fertig |
| 3 | Data Warehouse und Historie | fertig |
| 4 | Dashboard, GitHub Action, Veröffentlichung auf PyPI | fertig |
| 5 | Erster Bericht „Zustand von crates.io“ | fertig |

Was der Detektor bereits kann:

- **Wissensbasis**: 51 Crates, 71 Algorithmen, jeder klassifiziert (`quantum-vulnerable`,
  `quantum-resistant`, `quantum-weakened`, `quantum-safe-symmetric`, `hybrid`,
  `classically-broken`);
- **N1, Manifest**: liest `Cargo.toml` (Standard-Features, optionale, umbenannte und
  plattformspezifische Abhängigkeiten) und `Cargo.lock` (exakte Versionen) und leitet daraus
  die möglichen Algorithmen ab; eine Crate, die selbst in der Wissensbasis steht (`ml-kem`…),
  implementiert ihre eigenen;
- **N2, Quellcode**: analysiert Rust-Code mit tree-sitter (`use`-Deklarationen und direkt
  geschriebene Pfade wie `md5::Md5::new()`) und ordnet Symbole Algorithmen zu, mit Datei und
  Zeile. Wie der Compiler liest er nur den Code eines Standard-Builds (von `src/lib.rs` aus
  erreichte Module; Testcode, optionale `#[cfg(…)]`-Features und das nicht ausgelieferte
  Build-Skript `build.rs` ausgeschlossen; `include!("…")` wird verfolgt) und löst Pfade über die Importe und Re-Exporte der Crate auf
  (`use crate::backend::signature;`, wenn `backend` `ring` re-exportiert);
- **CBOM**: setzt die Erkennungen zu einem gültigen und reproduzierbaren CycloneDX-1.7-Dokument
  zusammen (gleicher analysierter Code, gleiches Dokument, Byte für Byte);
- **CLI**: `pqcobs scan <Ordner>` schreibt die CBOM einer Crate; `pqcobs summary <cbom.json>`
  (Phase 4) macht daraus eine lesbare Markdown-Tabelle, eine Zeile pro Algorithmus;
- **Messung der Präzision**: auf einem Korpus von Hand annotierter Crates, mit den in
  [`detector/tests/corpus/RESULTS.md`](detector/tests/corpus/RESULTS.md) veröffentlichten
  Zahlen.

Aktuelle Messung auf dem Korpus (51 Crates): Präzision 0,37 und Recall 0,97 für N1,
Präzision 0,96 und Recall 0,75 für N2, mit ihren Konfidenzintervallen in
[`RESULTS.md`](detector/tests/corpus/RESULTS.md). Diese Zahlen sind optimistisch: Der Detektor
wurde anhand eines Teils dieser Crates korrigiert. Für eine ehrliche Schätzung werden
Stichproben zufällig gezogen und **vor** jeder Korrektur gemessen: unter den 2.000
meistheruntergeladenen Crates (10 von 10 Crates ohne falsch Positives) und unter denen, die von
einer Crate der Wissensbasis abhängen (bei 10 Crates: N1, Präzision 0,11, Intervall
0,05–0,24; N2, Präzision 0,57 und Recall 0,80).

In der Praxis ist **N2 die verlässliche Ebene** (wenige falsch Positive); N1 dient als weites
Netz (fast nichts entgeht ihm, aber es meldet viel zu viel).

### Bekannte Einschränkungen

Bewusst in Kauf genommen, um Phase 1 abzuschließen; jede ist in den Zahlen von
[`RESULTS.md`](detector/tests/corpus/RESULTS.md) sichtbar.

- **N1 überschätzt prinzipbedingt**: Von einer Crate abzuhängen heißt nicht, alle ihre
  Algorithmen zu verwenden. Eine Abhängigkeit von `rustls` meldet rund fünfzehn Algorithmen,
  eine von `sha2` alle SHA-2-Varianten. Das macht den Großteil der falsch Positiven von N1 aus.
- **Konfidenz von N1 nicht kalibriert**: `1/n` (n = Anzahl der Algorithmen der Crate) ist eine
  Konvention, keine gemessene Wahrscheinlichkeit.
- **N1 ignoriert die Features der Abhängigkeiten**: Die Wissensbasis ordnet einer Crate alle
  ihre Algorithmen zu, auch solche, die ein nicht aktiviertes Feature entfernt.
- **Mehrdeutige Symbole in N2**: Manche Symbole stehen für mehrere Algorithmen
  (`p256::PublicKey` dient ECDSA wie ECDH); der Detektor meldet alle, mit geteilter Konfidenz.
- **Was eine Crate selbst implementiert, entgeht N2**: N2 erkennt Aufrufe von Bibliotheken,
  nicht den Code, der sie implementiert (Recall von 0,50 bei kryptographischen Bibliotheken).
  Von Hand nachprogrammierte Algorithmen ohne Bibliothek entgehen N1 wie N2.
- **Zur Laufzeit ausgehandelte Protokolle**: Bei `rustls` und `russh` werden die Algorithmen
  während der Aushandlung gewählt und nicht im Code genannt; N2 sieht sie nicht. `oqs` und die
  PQClean/libcrux-Crates haben noch keine Symbole.
- **Begrenzte Auflösung von Glob-Re-Exporten**: N2 folgt den Re-Exporten der Crate
  (`pub use ring::*;`), um die externe Crate hinter einem lokalen Pfad zu finden. In Rust
  verdeckt ein lokales Element (Enum, Struct) Globs; N2 kennt diese Elemente nicht und kann
  einen Glob dann in einer Schleife anwenden (`use crate::EitherOrBoth::*;` in itertools: Der
  Pfad wird mit jeder Runde länger). Beim ersten Durchlauf auf crates.io ließ das den Scan bei
  einigen Crates (cexpr, itertools, rcgen…) endlos laufen. Die Auflösung ist jetzt begrenzt:
  Ein Pfad wächst um höchstens 8 Segmente, und es werden höchstens 1.000 Pfade besucht. Eine
  abgebrochene Auflösung hinterlässt einen lokalen Pfad, der auf nichts verweist: schlimmstenfalls
  ein falsch Negatives, nie ein falsch Positives (keine messbare Auswirkung auf den Korpus).
- **Abdeckung der Wissensbasis**: 51 Crates. Eine fehlende Crate wird nicht erkannt, ebenso
  wenig, was von ihr abhängt. Es fehlen zum Beispiel `ssh-key`, `pkcs5` und Bausteine wie
  `curve25519-dalek` oder `keccak`, die keinem bestimmten Algorithmus des Katalogs
  entsprechen. Im Dezember 2026 fand eine
  [gezielte Suche](detector/tests/corpus/README.md#crates-ratées) (auf Französisch) unter den
  Top-2.000-Crates ohne Erkennung 15 zu Unrecht übersehene; 12 davon werden seither erkannt.
- **Kleine Stichproben**: Die Erstkontakt-Stichproben umfassen je 10 Crates, daher breite
  Konfidenzintervalle (N2: Präzision zwischen 0,25 und 0,84 bei der geschichteten Stichprobe).
  Und selbst diese sind zu eng: Beide Stichproben wurden festgeschrieben, bevor die Details
  pro Crate gespeichert wurden, und ihr Intervall (Wilson) setzt unabhängige Erkennungen
  voraus. Auf dem Korpus, wo diese Details vorliegen, verbreitert der Bootstrap pro Crate das
  Intervall der N1-Präzision von 0,31–0,42 auf 0,23–0,50.
- **Noch kein N3**: Die transitive Weitergabe über den Abhängigkeitsgraphen kommt später.

## Aufbau des Repositorys

Das Projekt ist eine Verarbeitungskette: Der **Detektor** analysiert eine Crate, die
**Pipeline** wendet ihn auf die meistheruntergeladenen Crates von crates.io an, das
**Warehouse** modelliert die Ergebnisse, dann veröffentlichen **Dashboard** und **Berichte**
sie.

```
crates.io ──► pipeline/ ──ruft auf──► detector/ ──► data/ ──► warehouse/ ──► dashboard/, reports/
              (Dagster)               (pqcobs)      (roh)     (dbt+DuckDB)
```

| Ordner | Rolle | Phase | Stand |
|---|---|---|---|
| `detector/` | Python-Paket `pqcobs`: analysiert eine Crate und erzeugt ihre CBOM | 1 | fertig |
| `pipeline/` | Python-Paket `pqcobs_pipeline`: inkrementeller Scan von crates.io, orchestriert mit Dagster | 2 | fertig |
| `warehouse/` | Modellierung der Ergebnisse (dbt + DuckDB), Historie | 3 | fertig |
| `dashboard/` | Öffentliches Dashboard (statische Website, dreisprachig) und lokale Konsole | 4 | fertig |
| `action/` | GitHub Action: die CBOM einer Crate bei jedem Workflow-Lauf | 4 | fertig |
| `reports/` | Veröffentlichte Berichte („Zustand von crates.io“) in drei Sprachen und ihre Zahlen | 5 | fertig |
| `data/` | Heruntergeladene und erzeugte Daten, **von git ignoriert** | — | — |

### `detector/` — der Detektor (`pqcobs`)

Bibliothek und Kommandozeilenwerkzeug, eigenständig auf PyPI veröffentlicht
([`pqcobs`](https://pypi.org/project/pqcobs/)). Sie *liest* die
Quellen nur: Nichts wird kompiliert oder ausgeführt.

```
detector/
├── pyproject.toml          Paketkonfiguration (Abhängigkeiten, pytest, ruff)
├── src/pqcobs/
│   ├── knowledge/          Wissensbasis
│   │   ├── crates.yaml       Crates ↔ Algorithmen, und Code-Symbole (N2)
│   │   └── algorithms.yaml   Katalog der Algorithmen und ihre Klassifizierung
│   ├── manifest.py         N1: Lesen von Cargo.toml / Cargo.lock, abgeleitete Algorithmen
│   ├── source.py           N2: Analyse des Rust-Codes mit tree-sitter
│   ├── cfg.py              Auswertung der #[cfg(…)]-Bedingungen (Code kompiliert oder nicht)
│   ├── detection.py        gemeinsames Modell: eine Erkennung (Algorithmus, Ebene, Konfidenz…)
│   ├── cbom.py             vollständige Analyse einer Crate und Zusammenbau der CycloneDX-CBOM
│   ├── fetch.py            Herunterladen und Prüfen der Quellen von crates.io
│   ├── summary.py          Markdown-Zusammenfassung einer CBOM
│   └── cli.py              Befehle `pqcobs scan` und `pqcobs summary`
└── tests/
    ├── corpus/             von Hand annotierte Crates, Zufallsstichproben, RESULTS.md und .json
    ├── fixtures/           Demo-Crate, ihre erwartete CBOM und Zusammenfassung
    ├── schemas/            offizielles CycloneDX-1.7-Schema zur Validierung der CBOMs
    └── support/            Messwerkzeuge (Annotationen, Scores, Ziehungen, RESULTS.md)
```

### `pipeline/` — der Scan von crates.io (`pqcobs_pipeline`)

Ein eigenes Paket, das vom Detektor abhängt: `pqcobs` bleibt so schlank, ohne Dagster. Die
Pipeline ist ein Graph aus vier Dagster-*Assets*:

1. **`crates_io_dump`**: lädt den täglichen Dump von crates.io herunter (~2,5 GB) und behält
   nur die nützlichen Spalten;
2. **`population`**: die 2.000 in den letzten 90 Tagen meistheruntergeladenen Crates, in ihrer
   Standardversion; legt eine Scan-Partition pro Crate an;
3. **`crate_scan`**: eine Partition pro Crate (`name@version`): Quellen heruntergeladen und
   geprüft, Analyse N1 + N2, Ergebnisdateien. Jede Partition wird pro Detektorversion nur
   einmal verarbeitet (inkrementelle Verarbeitung);
4. **`knowledge_base`**: exportiert die Wissensbasis des Detektors als JSON Lines für das
   Warehouse (DuckDB liest kein YAML).

Das Warehouse (`warehouse/`, dbt) ist über `dagster-dbt` angebunden: Jedes dbt-Modell ist ein
Asset desselben Graphen, den ersten vier nachgelagert, und jeder dbt-Test eine Prüfung (*asset
check*) seines Modells. So lässt sich in der Oberfläche ein Indikator bis zum Dump und zu den
Scans zurückverfolgen, aus denen er stammt.

Drei *Sensoren* lassen sie selbstständig laufen: Der erste berechnet den Dump, die Population
und den Export der Wissensbasis neu, sobald der letzte Dump eine Woche alt ist, der zweite
startet den Scan der Crates, die mit dem aktuellen Detektor noch keinen haben, und der dritte
baut das Warehouse neu, sobald die Scans abgeschlossen sind (siehe „Die Pipeline starten“).

```
pipeline/
├── pyproject.toml          Paketkonfiguration; [tool.dagster] für `dagster dev`
├── dagster.yaml            Konfiguration der Dagster-Instanz, nach DAGSTER_HOME zu kopieren
├── src/pqcobs_pipeline/
│   ├── crates_io.py        Dump von crates.io: Extraktion, Population, datierter Snapshot
│   ├── scan.py             Scan einer Crate, Fingerabdruck des Detektors, noch zu scannende Crates
│   ├── automation.py       Entscheidungen der Sensoren: aktualisieren, scannen, neu bauen; Schutzmechanismen
│   ├── knowledge_export.py Export der Wissensbasis für das Warehouse
│   ├── warehouse.py        Aktualität des dbt-Manifests (neu erzeugt, wenn sich das Projekt geändert hat) und der Daten
│   ├── pass_report.py      Zahlen eines Durchlaufs außerhalb des Warehouse: Dauern, Abhängigkeiten außerhalb der Basis
│   ├── report_export.py    Zahlen eines Berichts: Warehouse, verknüpft mit den von Hand überprüften Crates
│   └── definitions.py      Assets (inklusive dbt), Jobs, Sensoren, Ressourcen
└── tests/
    └── support/fakes.py    gefälschtes crates.io (Mini-Dump, .crate-Archive), über file:// bereitgestellt
```

### `warehouse/` — das Warehouse (dbt + DuckDB)

Ein dbt-Projekt, das die Dateien der Pipeline direkt an Ort und Stelle liest und daraus in einer
DuckDB-Datenbank (`data/warehouse.duckdb`) Analysetabellen aufbaut:

- **Staging**: Populationen, Scans, Erkennungen und Wissensbasis, typisiert;
- **Dimensionen**: Dumps (die Zeitachse), Crates, Detektorversionen, Algorithmen;
- **Fakten**: die Population jedes Dumps (der Nenner, gescannt oder nicht), die Erkennungen,
  der **Post-Quanten-Status** jeder Crate pro Ebene (N1 und N2 nie zusammengeführt, die
  dringlichste Klasse hat Vorrang, ohne Konfidenzschwelle und ohne „bereit“-Urteil) sowie die
  **Historie** dieses Status von einem Dump zum nächsten (Eintritte in die Top-Liste und
  Austritte daraus getrennt von echten Änderungen, bei unverändertem Detektor).

Die Qualität wird bei jedem Build geprüft: Konsistenztests zwischen Quellen, Datentests,
Unit-Tests jeder Geschäftsregel (erprobt, indem die Modelle absichtlich verfälscht wurden). Das
Warehouse ist an Dagster angebunden: Jedes Modell ist dort ein Asset, dem Dump und den Scans
nachgelagert, jeder Test eine Prüfung, und es wird nach jeder Scan-Serie neu gebaut. Details,
Entscheidungen und erste Befunde: [`warehouse/README.md`](warehouse/README.md) (auf
Französisch).

### `dashboard/` — das Dashboard (React + TypeScript)

Eine React-+-TypeScript-Anwendung (Vite, Diagramme mit Observable Plot), in zwei Teilen:

- **das öffentliche Dashboard**, online unter
  [davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/), auf
  Französisch, Englisch und Deutsch: der Stand des letzten Durchlaufs (N1 und N2
  nebeneinander, jeweils mit ihrer gemessenen Präzision, danach die Messungen des
  Erstkontakts) und die erkannten Algorithmen, nach Klasse, samt denen der Wissensbasis, die
  nie erkannt werden. Es ist eine statische Website: Sie liest JSON-Dateien, die durch
  versionierte SQL-Abfragen aus dem Warehouse exportiert werden, und wird bei jedem Push, der
  `dashboard/` berührt, neu veröffentlicht;
- **die Betriebskonsole**, nur lokal: der Zustand der Pipeline und das Starten der manuellen
  Jobs über die GraphQL-API von Dagster. Sie wird nie veröffentlicht (Dagster hat keine
  Authentifizierung), was der Build der Website prüft.

Bekannte Einschränkungen, bewusst gewählt, um Phase 4 abzuschließen: noch keine Seite
„Entwicklung“ (zu wenige Dumps für eine aussagekräftige Kurve; auf einen späteren Bericht verschoben),
keine Seite pro Crate, keine Seite „Methode“; die veröffentlichten Zahlen ändern sich erst,
wenn der Export committet ist. Details: [`dashboard/README.md`](dashboard/README.md) (auf
Französisch).

### `data/` — die Daten (außerhalb von git)

Hier wird nichts versioniert: Alles wird heruntergeladen oder neu berechnet.

```
data/
├── corpus/                 Quellen der Korpus-Crates (Cache der Messung)
├── crates-io-dump/         Dump-Archiv und verschlankte Tabellen (bei jedem Dump ersetzt)
├── populations/            ein Snapshot pro Dump: JJJJ-MM-TT.jsonl
├── sources/                Quellen der gescannten Crates (Cache)
├── scans/<detektor>/<crate>@<version>/
│                           cbom.json, detections.jsonl, scan.json
├── knowledge/<detektor>/   algorithms.jsonl: die Wissensbasis dieses Detektors
├── warehouse.duckdb        das Warehouse, neu gebaut von `dbt build` (oder von Dagster)
└── dagster/                Dagster-Instanz (DAGSTER_HOME): Ausführungshistorie
```

`<detektor>` ist die Version des Detektors, gefolgt von einem Fingerabdruck seines Codes, seiner
Wissensbasis und der installierten Versionen seiner Abhängigkeiten (tree-sitter,
Rust-Grammatik, PyYAML) (z. B. `0.0.1-8c4a5a1e9ab0`): Ein geänderter Detektor schreibt in einen
neuen Ordner, ohne frühere Ergebnisse zu löschen, die so vergleichbar bleiben.

## Schnellstart

Python 3.12 oder neuer ist erforderlich.

macOS (zsh): Das mit dem System ausgelieferte Python ist zu alt; 3.12 mit Homebrew installieren.

```zsh
brew install python@3.12
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./detector[dev]"
pytest detector
```

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./detector[dev]"
pytest detector
```

## Eine CBOM erzeugen

Der Detektor ist auf PyPI veröffentlicht: Um ihn ohne Klonen des Repositorys zu nutzen, genügt
`pip install pqcobs` (Python 3.12 oder neuer). Sobald das Paket installiert ist, von PyPI oder
aus dem Repository (siehe oben), analysiert der Befehl `pqcobs` den Ordner einer Crate, also
den, der ihre `Cargo.toml` enthält:

```sh
pqcobs scan detector/tests/fixtures/demo-signer                 # CBOM auf der Standardausgabe
pqcobs scan pfad/zu/meiner-crate -o meine-crate.cbom.json       # CBOM in einer Datei
pqcobs summary meine-crate.cbom.json                            # Markdown-Zusammenfassung der CBOM
pqcobs --help
```

Jeder gefundene Algorithmus erscheint darin mit seiner Post-Quanten-Klassifizierung, der Art
seiner Erkennung (Abhängigkeit, Quellcode) und einer Konfidenz zwischen 0 und 1.

### In einer GitHub-CI

Die GitHub Action im Ordner [`action/`](action/README.md) tut dasselbe bei jedem Workflow-Lauf,
unter Linux, macOS oder Windows: Sie installiert pqcobs von PyPI, fügt die Zusammenfassung der
Seite des Laufs hinzu und lädt die CBOM als Artefakt hoch. Sie informiert, ohne zu urteilen:
Sie lässt den Job nie wegen ihrer Funde fehlschlagen.

```yaml
steps:
  - uses: actions/checkout@v4
  - uses: DavidJLN/pcq-observatory/action@action-v1
    with:
      path: .            # Ordner der Crate, der mit ihrer Cargo.toml
```

## Die Pipeline starten

Beide Pakete installieren (venv aktiviert, vom Wurzelverzeichnis des Repositorys aus):

```sh
pip install -e ./detector -e "./pipeline[dev]"
pytest pipeline
```

Dagster speichert die Ausführungshistorie (welche Partitionen fertig sind, mit welchem
Detektor) in dem Ordner, auf den die Variable `DAGSTER_HOME` zeigt: Wir legen ihn in `data/` an.
Ohne sie verwendet Dagster einen temporären Ordner und vergisst beim Beenden alles.

Die Instanz liest ihre Konfiguration aus `DAGSTER_HOME/dagster.yaml`. Da dieser Ordner
außerhalb von git liegt, wird die Konfiguration in `pipeline/dagster.yaml` versioniert und beim
Start kopiert (nach jeder Änderung der Datei zu wiederholen):
- höchstens 4 Ausführungen parallel;
- Überwachung der Ausführungen: Eine Ausführung, deren Prozess verschwunden ist (Rechner neu
  gestartet, Prozess beendet), wird nach einer Wartezeit als fehlgeschlagen oder abgebrochen
  markiert, statt die Warteschlange zu blockieren.

```zsh
export DAGSTER_HOME="$PWD/data/dagster"    # absoluter Pfad erforderlich
mkdir -p "$DAGSTER_HOME"
cp pipeline/dagster.yaml "$DAGSTER_HOME/"
cd pipeline && dagster dev                 # Oberfläche unter http://localhost:3000
```

Unter Windows (PowerShell):

```powershell
$env:DAGSTER_HOME = "$PWD\data\dagster"
New-Item -ItemType Directory -Force $env:DAGSTER_HOME
Copy-Item pipeline\dagster.yaml $env:DAGSTER_HOME
cd pipeline; dagster dev
```

Jeder Scan ist außerdem auf 60 s Analyse begrenzt (`SCAN_TIMEOUT` in `scan.py`): Darüber hinaus
wird die Analyse abgebrochen und die Partition schlägt fehl, sichtbar und erneut startbar. Ein
Fehler bei den Quellen (Download, Prüfsumme, Archiv) wird zweimal im Abstand von 30 s
wiederholt: Er kann von einer fehlgeschlagenen Übertragung herrühren.

### Was von selbst läuft

Solange `dagster dev` läuft, drei Sensoren (Reiter *Automation*, standardmäßig aktiv). Keiner
hängt von der Uhrzeit ab: Sie prüfen, ob die Daten überfällig sind, und holen den Rückstand
gleich beim Start auf, wenn der Rechner ausgeschaltet war. Tut ein Sensor nichts, zeigt die
Oberfläche den Grund an.

- **`refresh_sensor`**: lädt den neuen Dump herunter (~2,5 GB), sobald der letzte 7 Tage alt
  ist, und berechnet die Population neu. Ihre Metadaten geben die Zahl der Crates an, die mit
  dem aktuellen Detektor noch zu scannen sind (`pending`). Nach einem Fehlschlag folgt am
  nächsten Tag ein neuer Versuch.
- **`scan_sensor`**: startet jede Minute den Scan der Crates der neuesten Population, die mit
  dem aktuellen Detektor kein Ergebnis haben. Das ist die inkrementelle Verarbeitung: nach
  einem neuen Dump die neuen Versionen, nach einer Änderung des Detektors die gesamte
  Population, der der Export seiner Wissensbasis vorausgeht (Job `export_knowledge_base`).
  Maßgeblich sind die Ergebnisse auf der Festplatte, nicht die Historie von Dagster.
- **`warehouse_sensor`**: baut das Warehouse neu (`dbt build`: Modelle, Historie und Tests),
  wenn sich die Daten seit dem letzten erfolgreichen Build geändert haben und alle Scans
  abgeschlossen sind. Eine Crate, deren Scan fehlgeschlagen ist, erscheint dort als
  `not-scanned`. Sind die Tests bestanden, exportiert derselbe Job anschließend die Daten des
  Dashboards (Asset `dashboard_data`, nach `dashboard/public/data/`), die geprüft und dann
  committet werden. Schlägt der Build fehl, wird er mit denselben Daten nicht wiederholt:
  Problem beheben, dann `build_warehouse` von Hand starten.

Schutzmechanismen von `scan_sensor` (`automation.py`):
- **keine Duplikate**: Eine für den aktuellen Detektor bereits angeforderte Crate wird nicht
  erneut angefordert, auch nicht nach einem Fehlschlag; ein Fehlschlag wird von Hand über die
  Seite der Partition neu gestartet;
- **begrenzte Warteschlange**: höchstens 100 wartende oder laufende Scans;
- **Schutzschalter**: Ab 10 Fehlschlägen unter den letzten 20 Scans pausiert der Sensor und
  zeigt dies an (crates.io ausgefallen, Detektor defekt…). Er läuft wieder an, sobald die
  fehlgeschlagenen Partitionen von Hand erfolgreich neu gestartet wurden.

Der erste Start erfolgt von Hand, um nicht ungefragt ~2,5 GB herunterzuladen: den Job
`refresh_population` in der Oberfläche starten, und die Sensoren übernehmen.

## Das Dashboard nutzen

### Die Website ansehen

Das öffentliche Dashboard ist online, ohne Konto und ohne Installation:
**[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/)**.

- **Sprache**: Französisch, Englisch oder Deutsch, über die Flaggen oben rechts. Beim ersten
  Besuch übernimmt die Website die Sprache des Browsers (Englisch, wenn es keine der drei
  ist); eine mit den Flaggen getroffene Wahl wird für spätere Besuche gespeichert.
- **Seiten**, über die Reiter unter dem Titel:
  - **Stand des letzten Durchlaufs**: die Anzahl der Crates pro Post-Quanten-Status, N1 und
    N2 nebeneinander, danach die Messungen des Erstkontakts (die ehrliche Schätzung der
    Präzision des Detektors);
  - **Algorithmen** ([direkter Link](https://davidjln.github.io/pcq-observatory/#algorithms)):
    in wie vielen Crates jeder Algorithmus erkannt wird, nach Klasse, für die gewählte Ebene
    (N1 oder N2), mit der Liste der Algorithmen der Wissensbasis, die nie erkannt werden.
- **Die Zahlen lesen**: Beim Überfahren eines Balkens erscheinen seine Anzahl und sein
  Anteil; „Zahlen anzeigen“ öffnet die vollständige Tabelle. Jede Ebene wird mit ihrer
  gemessenen Präzision angezeigt: N1 überschätzt konstruktionsbedingt, N2 ist die
  Referenzmethode. Die beiden werden nicht addiert, und kein Status ist ein Urteil „bereit“
  oder „nicht bereit“.

### Die Betriebskonsole (lokal)

Eine zweite Seite, die nur auf dem Rechner existiert, auf dem die Pipeline läuft: Sie zeigt
den Zustand der Pipeline (letzter Dump, noch zu scannende Crates, letzte Läufe) und startet
die Jobs `refresh_population` und `build_warehouse` nach einer Bestätigung. Sie wird nie
veröffentlicht: Dagster hat keine Authentifizierung.

```sh
cd pipeline && dagster dev          # zuerst Dagster (siehe „Die Pipeline starten“)
cd dashboard && npm ci              # in einem anderen Terminal; einmalig (Node.js ≥ 26)
npm run console                     # öffnet http://localhost:5173/console.html
```

### Die veröffentlichten Zahlen aktualisieren

Die Website liest nicht das Warehouse, sondern die JSON-Dateien in
`dashboard/public/data/`, die committet werden. Um einen neuen Durchlauf zu veröffentlichen:

1. `warehouse_sensor` nach den Scans `build_warehouse` starten lassen oder den Job von Hand
   starten (aus der Konsole oder aus Dagster): Er baut das Warehouse neu und schreibt danach
   diese Dateien neu, wenn die Tests bestehen. Ohne Dagster, nach einem `dbt build`:
   `python -m pqcobs_pipeline.dashboard_export`;
2. den Diff von `dashboard/public/data/` prüfen, dann committen und nach `main` pushen;
3. der Workflow „Tableau de bord“ (Reiter *Actions*) prüft, baut und veröffentlicht die
   Website innerhalb weniger Minuten neu.

### Die Website lokal starten (Entwicklung)

```sh
cd dashboard
npm ci              # einmalig
npm run dev         # http://localhost:5173, bei jeder Änderung neu geladen
npm test            # Tests
```

Details (Seiten, Übersetzungen, Daten, Veröffentlichung):
[`dashboard/README.md`](dashboard/README.md) (auf Französisch).

## Glossar

### Kryptographie

| Begriff | Definition |
|---|---|
| **AEAD** | *Authenticated Encryption with Associated Data*: Verschlüsselung, die zusätzlich die Integrität garantiert (AES-GCM, ChaCha20-Poly1305). |
| **Asymmetrisch (Public Key)** | Kryptographie mit einem Schlüsselpaar aus öffentlichem und privatem Schlüssel: Signatur, Schlüsselaustausch, Verschlüsselung (RSA, ECDSA, ML-KEM…). |
| **FIPS 203 / 204 / 205** | Post-Quanten-Standards des NIST (August 2024): ML-KEM, ML-DSA, SLH-DSA. |
| **Grover-Algorithmus** | Quantensuchalgorithmus: halbiert ungefähr die Sicherheit symmetrischer Kryptographie und von Hashfunktionen. |
| **Harvest now, decrypt later** | Verschlüsselte Daten heute aufzeichnen, um sie zu entschlüsseln, sobald es einen Quantencomputer gibt. |
| **Hashfunktion** | Funktion, die einen Fingerabdruck fester Länge erzeugt (SHA-256, SHA-3). |
| **Hybrid** | Kombination eines klassischen und eines Post-Quanten-Algorithmus (X25519MLKEM768): sicher, solange einer der beiden hält. |
| **KDF** | *Key Derivation Function*: leitet Schlüssel aus einem Geheimnis oder Passwort ab (HKDF, PBKDF2, scrypt, Argon2). |
| **MAC** | *Message Authentication Code*: belegt Integrität und Herkunft einer Nachricht mit einem gemeinsamen Schlüssel (HMAC, CMAC). |
| **Post-Quanten-Kryptographie (PQC)** | Klassische Kryptographie, die auf gewöhnlichen Computern läuft, aber gegen die bekannten Quantenangriffe resistent ist. |
| **Schlüsselaustausch / KEM** | Verfahren, mit dem zwei Parteien ein gemeinsames Geheimnis erhalten (ECDH, X25519, ML-KEM). Ein KEM (*Key Encapsulation Mechanism*) ist seine standardisierte Post-Quanten-Form. |
| **Shor-Algorithmus** | Quantenalgorithmus, der effizient faktorisiert und diskrete Logarithmen berechnet: Er bricht RSA, DH und elliptische Kurven. |
| **Signatur** | Mit dem öffentlichen Schlüssel überprüfbarer Nachweis, dass eine Nachricht vom Inhaber des privaten Schlüssels stammt (RSA, ECDSA, Ed25519, ML-DSA). |
| **Symmetrisch** | Kryptographie mit einem gemeinsamen geheimen Schlüssel: Verschlüsselung (AES, ChaCha20) und MAC. |

### Bestandsaufnahme und Formate

| Begriff | Definition |
|---|---|
| **CBOM** | *Cryptographic Bill of Materials*: Verzeichnis der kryptographischen Algorithmen, Schlüssel und Protokolle einer Software. |
| **CycloneDX** | OWASP-Standard für Software-Stücklisten (SBOM); beschreibt seit Version 1.6 auch kryptographische Assets (CBOM). |
| **purl** | *Package URL*: normierte Kennung eines Pakets (`pkg:cargo/rsa@0.9.8`). |
| **SBOM** | *Software Bill of Materials*: Liste der Komponenten (Abhängigkeiten) einer Software. |

### Rust

| Begriff | Definition |
|---|---|
| **Cargo.lock** | Datei, die die exakte Version jeder Abhängigkeit festschreibt. |
| **Cargo.toml** | Manifest einer Crate: Name, Version, Abhängigkeiten, Features. |
| **`#[cfg(…)]`** | Attribut für bedingte Kompilierung: Der Code wird nur kompiliert, wenn die Bedingung (Feature, Plattform, Test…) erfüllt ist. |
| **Crate** | Rust-Paket (Bibliothek oder Programm). |
| **crates.io** | Öffentliche Registry der Rust-Crates. |
| **Feature** | Kompilieroption einer Crate, die Code oder optionale Abhängigkeiten aktiviert. |
| **Re-Export** | `pub use andere_crate::…;`: Ein Modul macht ein Element von anderswo unter seinem eigenen Namen zugänglich. |
| **`use`** | Deklaration, die ein Element importiert (`use rsa::pss::SigningKey;`). |

### Erkennung und Messung

| Begriff | Definition |
|---|---|
| **Annotierter Korpus** | Crates, deren tatsächlich verwendete Algorithmen von Hand erfasst wurden, um den Detektor zu messen. |
| **Falsch Negatives** | Verwendeter, aber nicht erkannter Algorithmus. |
| **Falsch Positives** | Erkannter, aber nicht verwendeter Algorithmus. |
| **Konfidenz** | Zahl zwischen 0 und 1, die einer Erkennung beigefügt ist: 1, wenn nur ein Algorithmus möglich ist, 1/n, wenn es n sind. |
| **N1 / N2 / N3** | Erkennungsebenen: Manifest (Abhängigkeiten), Quellcode, transitive Weitergabe über den Abhängigkeitsgraphen. |
| **Präzision** | Anteil der richtigen Erkennungen: RP / (RP + FP). |
| **Recall** | Anteil der verwendeten Algorithmen, die erkannt werden: RP / (RP + FN). |
| **Toolkit** | Bibliothek, die viele Algorithmen bereitstellt (`ring`, `openssl`): Eine Abhängigkeit davon sagt wenig darüber aus, welche genutzt werden. |
| **tree-sitter** | Parser, der Quellcode in einen Baum umwandelt, der sich ohne Kompilieren abfragen lässt. |
| **Wissensbasis** | YAML-Dateien, die Crates und Symbole Algorithmen zuordnen und jeden Algorithmus klassifizieren. |

### Daten und Orchestrierung

| Begriff | Definition |
|---|---|
| **Asset** | In Dagster ein von der Pipeline erzeugtes Datenobjekt (Datei, Tabelle, Wert), beschrieben durch die Funktion, die es berechnet, und die Assets, von denen es abhängt. |
| **Asset Check** | In Dagster eine Qualitätsprüfung, die an ein Asset gebunden ist und neben ihm angezeigt wird. Hier wird jeder dbt-Test zur Prüfung des Modells, das er testet. |
| **code_version** | In Dagster die Version des Codes, der ein Asset erzeugt. Hier der Fingerabdruck des Detektors: Eine mit einem anderen Detektor gescannte Partition wird als veraltet markiert. |
| **Dagster** | In Python geschriebener Open-Source-Orchestrator. Er beschreibt die Pipeline als Graphen aus *Assets* statt aus Aufgaben, merkt sich, was wann und woraus erzeugt wurde, und bietet eine Weboberfläche, um Ausführungen zu starten und zu verfolgen. |
| **Data Warehouse** | Datenbank, die für Analysen statt für den laufenden Betrieb organisiert ist: Die Rohdaten werden bereinigt und dann als Fakten und Dimensionen modelliert, und die Historie wird aufbewahrt, um eine Entwicklung über die Zeit zu verfolgen. |
| **dbt** | *data build tool*: Werkzeug, das die Transformationen eines Warehouse als versionierte SQL-Abfragen beschreibt (eine Datei pro Tabelle), sie in der Reihenfolge ihrer Abhängigkeiten ausführt und mit Tests prüft (Datentests auf den erzeugten Tabellen, Unit-Tests auf konstruierten Eingaben). |
| **Dimension** | In einem Warehouse eine Tabelle, die den Kontext der Fakten beschreibt (eine Crate, ein Algorithmus und seine Klassifizierung, eine Detektorversion, ein Dump-Datum): Nach ihr wird gefiltert und gruppiert. |
| **DuckDB** | *Eingebettete* analytische Datenbank: eine Bibliothek ohne Server, deren Datenbank in eine einzige Datei passt. Sie speichert die Daten spaltenweise, was Aggregationen über viele Zeilen schnell macht, und liest JSON Lines, CSV und Parquet direkt. Sie ist das lokale Gegenstück zu einem Cloud-Warehouse (Snowflake, BigQuery). |
| **Dump** | Vollständige Kopie einer Datenbank, als Dateien veröffentlicht. crates.io veröffentlicht jede Nacht den öffentlichen Teil seiner Datenbank (eine CSV-Datei pro Tabelle). |
| **Fakt** | In einem Warehouse eine Tabelle von Ereignissen oder Messwerten mit genauer *Granularität* (eine Zeile = eine Crate in einem Dump, eine Erkennung…): Sie wird gezählt und aggregiert. |
| **Inkrementell** | Verarbeitung, die nur wiederholt, was sich geändert hat (hier: neue Version einer Crate, des Detektors oder der Wissensbasis), statt alles neu zu berechnen. |
| **JSON Lines** | Textformat mit einem JSON-Objekt pro Zeile (`.jsonl`): einfach fortlaufend zu schreiben, direkt von DuckDB lesbar. |
| **Manifest (dbt)** | Die Datei `target/manifest.json`, erzeugt von `dbt parse`: die kompilierte Beschreibung des Projekts (Modelle, Quellen, Tests und ihre Abhängigkeiten). Dagster liest diese Datei, nicht die SQL-Dateien, um seine Assets aufzubauen; daher wird sie neu erzeugt, sobald sie veraltet ist. |
| **OLAP / OLTP** | Die beiden Familien von Datenbanken. OLTP (transaktional, z. B. PostgreSQL): wenige Zeilen auf einmal lesen oder ändern, zeilenweise Speicherung. OLAP (analytisch, z. B. DuckDB): wenige Spalten über alle Zeilen aggregieren, spaltenweise Speicherung. |
| **Orchestrator** | Werkzeug, das die Schritte einer Datenpipeline in der richtigen Reihenfolge verkettet, sie einplant, Fehlgeschlagenes erneut startet und die Ausführungshistorie aufbewahrt. |
| **Partition** | In Dagster ein Teil eines Assets, der separat verfolgt wird: hier der Scan einer Crate (`ring@0.17.14`). Jede Partition lässt sich einzeln starten, neu starten oder nachholen. |
| **Ressource** | In Dagster ein Objekt, das den Assets bereitgestellt wird (URL eines Dienstes, Speicherordner): In Tests lässt es sich ersetzen, ohne die Assets anzufassen. |
| **Run Key** | Schlüssel, den ein Sensor einer angeforderten Ausführung beifügt: Dagster startet nie zwei Anforderungen mit demselben Schlüssel. |
| **Schedule** | In Dagster das Auslösen eines *Jobs* (Menge zu erzeugender Assets) zu einer festen Zeit, beschrieben durch einen Cron-Ausdruck (`0 4 * * 1`: montags um 04:00 Uhr). Das Projekt verwendet keine: Seine Sensoren holen den Rückstand auf, wenn der Rechner ausgeschaltet war. |
| **Seed** | In dbt eine kleine, von Hand als CSV geschriebene Referenztabelle, die mit dem Code versioniert wird (hier der Katalog der Status und ihrer Dringlichkeitsreihenfolge): eine Entscheidung des Projekts, keine Messung. |
| **Sensor** | In Dagster eine Funktion, die in regelmäßigen Abständen aufgerufen wird, den Zustand der Welt betrachtet (Dateien, vergangene Ausführungen) und entscheidet, welche Ausführungen angefordert werden. |
| **Staging** | Erste Schicht eines Warehouse: eine Tabelle (oder View) pro Rohquelle, umbenannt, typisiert und bereinigt, ohne Geschäftsregeln. Die folgenden Schichten lesen die Rohdaten nie direkt. |

## Lizenz

[MIT](LICENSE). Das veröffentlichte Paket `pqcobs` enthält denselben Text (`detector/LICENSE`,
identische Kopie, von den Tests geprüft).
