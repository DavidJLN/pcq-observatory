[Français](README.md) · **English** · [Deutsch](README-deutsch.md)

# pqc-observatory

> An observatory of the open source ecosystem's post-quantum readiness.

*This is a translation of the French [README](README.md), which remains the reference. The
rest of the repository's documentation (sub-READMEs, code comments, `RESULTS.md`) is written
in French.*

**First report: [State of crates.io, December 2026](reports/2026-12-etat-crates-io-english.md).
Of the 2,000 most downloaded crates, 77 contain cryptography in their Rust code, and 6 of those
have post-quantum algorithms. The transition is mostly being decided in `rustls`.**

**Status: the five planned phases are done.** The pipeline scans the 2,000 most downloaded
crates, then only their new versions at each weekly refresh, and the warehouse keeps the history
of their post-quantum status, dump after dump. The detector is published on PyPI, the GitHub
Action is available, and the dashboard is online in French, English and German:
[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/). Next step:
following indirect dependencies (level N3), for the next report.

Migrating to post-quantum cryptography starts with an **inventory**: knowing which algorithms
are used, where, and which ones a quantum computer will break (RSA, ECDSA, ECDH…). This project
automates that inventory for the Rust ecosystem (crates.io): it produces a **CBOM**
(Cryptographic Bill of Materials) for each project in the standard CycloneDX format, then
aggregates the results to track how the ecosystem evolves over time.

## Background

### The quantum threat

Today's public-key cryptography rests on two hard mathematical problems: factoring large
numbers (RSA) and computing discrete logarithms (Diffie-Hellman, elliptic curves: ECDSA, ECDH,
Ed25519, X25519). A large enough quantum computer would solve them in reasonable time using
**Shor's algorithm** (1994): these algorithms would then be broken, whatever the key size.

Symmetric cryptography (AES, ChaCha20) and hash functions (SHA-2, SHA-3) are less affected:
**Grover's algorithm** only roughly halves their security. AES-256 thus keeps a comfortable
margin, while AES-128 becomes borderline.

No such computer exists yet, but the threat is already real: an attacker can **record
encrypted traffic today** and **decrypt it later** (*harvest now, decrypt later*). Any data
that must stay confidential for several years is therefore exposed right now.

### The response: new standards and a migration

NIST (the US standards body) published the first post-quantum standards in August 2024. They
rest on problems that a quantum computer cannot solve efficiently:

- **ML-KEM** (FIPS 203, formerly Kyber): key exchange;
- **ML-DSA** (FIPS 204, formerly Dilithium) and **SLH-DSA** (FIPS 205, formerly SPHINCS+):
  signatures.

HQC was selected in 2025 as a second key-exchange mechanism, based on a different design.
Authorities (NIST, ANSSI in France, the European Union) are setting migration timelines around
2030–2035 and often recommend, during the transition, **hybrid** schemes that combine a
classical algorithm with a post-quantum one (X25519MLKEM768 in TLS, for instance).

### Why it is a cybersecurity issue today

*State of affairs as of December 2026: timelines change, refer to the
[cited texts](#cited-texts).*

- **Mosca's inequality.** If data must stay confidential for *x* years, and a migration takes
  *y* years, then it is already too late as soon as *x + y* exceeds the time *z* before a
  quantum computer able to break RSA and elliptic curves arrives. Nobody knows *z*; but *y* is
  counted in years for a large organization, and *x* exceeds ten years for health, defense or
  intellectual property data. *Harvest now, decrypt later* makes this a present question, not
  a future one.
- **Signatures live long too.** A key that signs firmware, updates or root certificates often
  stays in service for years. A signature that can be forged tomorrow means a malicious update
  accepted as genuine: migrating signatures also has to be planned ahead.
- **Authorities have set deadlines.** In the United States, NIST (report NIST IR 8547,
  finalized in October 2026) deprecates RSA and elliptic curves after 2030 and disallows them
  after 2035 in its standards. Federal agencies have inventoried their cryptography every year
  since 2023 (OMB memorandum M-23-02) and, since June 2026, must move to post-quantum by the
  end of 2030 for key establishment in their most sensitive systems, then in 2031 for their
  signatures (OMB memorandum M-26-15). National security systems fall under the NSA's own
  requirements (CNSA 2.0). The European Union adopted a coordinated roadmap in
  2025: first steps by the end of 2026, high-risk systems migrated by 2030, as much as possible
  by 2035. In France, ANSSI recommends a gradual transition, with hybrid schemes.
- **Cryptography hides in the software supply chain.** A modern application ships hundreds of
  open source dependencies, and it is often one of them, sometimes an indirect one, that
  encrypts or signs. Transparency obligations are growing: the European *Cyber Resilience Act*
  requires manufacturers of digital products to document their components (SBOM). An
  inventory of open source cryptography is the natural extension of that effort.
- **Crypto-agility is a must.** The first migration will not be the last: new standards are
  coming (HQC), others may be weakened. Knowing at any time which algorithm is used, and where,
  is the precondition for being able to change it quickly.
- **Classical risk has not gone away.** MD5 and SHA-1 have long been broken, without any
  quantum computer, and are still in circulation. The inventory surfaces them too: the
  `classically-broken` class takes precedence over all others, since it is the most immediate
  risk.

### The problem: you can only migrate what you know about

Every migration starts with a **cryptographic inventory**: which algorithms are used, where,
with which parameters. The **CBOM** format (*Cryptographic Bill of Materials*), added to
CycloneDX in 2024, standardizes this inventory. But building it by hand is slow, and
cryptography often hides in dependencies.

### What this project does

pqc-observatory automates this inventory for the Rust ecosystem, chosen because crates.io
publishes its metadata and dependency graph, and because Rust is widely used for
infrastructure and cryptography. For each crate, the detector produces a CBOM; aggregated,
these CBOMs answer the question: **what share of the ecosystem is ready for post-quantum, and
how is that changing?**

The main risk of such a tool is the **false positive**: reporting cryptography where there is
none skews every statistic. Hence a principle: every detection carries its level and a
confidence, and precision is measured and published on a hand-labeled corpus.

### Cited texts

- NIST, [approval of FIPS 203, 204 and 205](https://csrc.nist.gov/news/2024/postquantum-cryptography-fips-approved) (August 2024) and
  [selection of HQC](https://www.nist.gov/news-events/news/2025/03/nist-selects-hqc-fifth-algorithm-post-quantum-encryption) (March 2025).
- NIST, [IR 8547, *Transition to Post-Quantum Cryptography Standards*](https://csrc.nist.gov/pubs/ir/8547/final) (final
  version, October 2026).
- OMB, memoranda [M-23-02, *Migrating to Post-Quantum Cryptography*](https://bidenwhitehouse.archives.gov/wp-content/uploads/2022/11/M-23-02-M-Memo-on-Migrating-to-Post-Quantum-Cryptography.pdf)
  (November 2022) and [M-26-15, *Execution of the Migration to Post-Quantum
  Cryptography*](https://www.whitehouse.gov/wp-content/uploads/2026/06/M-26-15-Execution-of-the-Migration-to-Post-Quantum-Cryptography.pdf) (June 2026).
- NSA, [announcement of CNSA 2.0](https://www.nsa.gov/Press-Room/News-Highlights/Article/Article/3148990/nsa-releases-future-quantum-resistant-qr-algorithm-requirements-for-national-se/) (September 2022).
- European Union, [*A Coordinated Implementation Roadmap for the Transition to Post-Quantum
  Cryptography*](https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography) (June 2025).
- ANSSI, [*ANSSI views on the Post-Quantum Cryptography transition (2023 follow up)*](https://messervices.cyber.gouv.fr/guides/en-follow-position-paper-post-quantum-cryptography)
  (December 2023).
- European Union, [Regulation (EU) 2024/2847, *Cyber Resilience Act*](https://eur-lex.europa.eu/eli/reg/2024/2847/oj).
- M. Mosca, [*Cybersecurity in an era with quantum computers: will we be ready?*](https://ia.cr/2015/1075)
  (2015), origin of Mosca's inequality.

## Progress

| Phase | Content | Status |
|---|---|---|
| 0 | Scoping: knowledge base, CBOM schema, test corpus | done |
| 1 | N1 + N2 detector + CBOM output + CLI | done |
| 2 | Pipeline: scanning ~2,000 crates from crates.io | done |
| 3 | Data warehouse and history | done |
| 4 | Dashboard, GitHub Action, PyPI release | done |
| 5 | First "State of crates.io" report | done |

What the detector can already do:

- **knowledge base**: 51 crates, 71 algorithms, each one classified (`quantum-vulnerable`,
  `quantum-resistant`, `quantum-weakened`, `quantum-safe-symmetric`, `hybrid`,
  `classically-broken`);
- **N1, manifest**: reads `Cargo.toml` (default features, optional, renamed and
  platform-specific dependencies) and `Cargo.lock` (exact versions), and infers the possible
  algorithms; a crate that is itself in the knowledge base (`ml-kem`…) implements its own;
- **N2, source code**: parses Rust code with tree-sitter (`use` declarations and paths written
  inline, such as `md5::Md5::new()`) and maps symbols to algorithms, with file and line. Like
  the compiler, it only reads the code of a default build (modules reached from `src/lib.rs`;
  test code, optional `#[cfg(…)]` features and the `build.rs` build script, which is not
  shipped, excluded; `include!("…")` followed) and resolves paths through the crate's
  imports and re-exports (`use crate::backend::signature;` when `backend` re-exports
  `ring`);
- **CBOM**: assembles detections into a valid and reproducible CycloneDX 1.7 document (same
  code analyzed, same document, byte for byte);
- **CLI**: `pqcobs scan <folder>` writes a crate's CBOM; `pqcobs summary <cbom.json>`
  (phase 4) turns it into a readable Markdown table, one row per algorithm;
- **precision measurement**: on a corpus of hand-labeled crates, with the figures published in
  [`detector/tests/corpus/RESULTS.md`](detector/tests/corpus/RESULTS.md).

Current measurement on the corpus (51 crates): precision 0.37 and recall 0.97 for N1,
precision 0.96 and recall 0.75 for N2, with their confidence intervals in
[`RESULTS.md`](detector/tests/corpus/RESULTS.md). These figures are optimistic: the detector
was fixed based on some of these crates. For an honest estimate, batches are drawn at random
and measured **before** any fix: among the 2,000 most downloaded crates (10 out of 10 crates
without a false positive), and among those that depend on a crate from the knowledge base
(on 10 crates: N1, precision 0.11, interval 0.05–0.24; N2, precision 0.57 and recall 0.80).

In practice, **N2 is the reliable level** (few false positives); N1 serves as a wide net
(almost nothing escapes it, but it reports far too much).

### Known limitations

Chosen deliberately to close phase 1; each one is visible in the figures of
[`RESULTS.md`](detector/tests/corpus/RESULTS.md).

- **N1 overestimates by design**: depending on a crate does not mean using all of its
  algorithms. Depending on `rustls` reports some fifteen algorithms, depending on `sha2` all
  SHA-2 variants. This accounts for most of N1's false positives.
- **N1 confidence is not calibrated**: `1/n` (n = number of algorithms of the crate) is a
  convention, not a measured probability.
- **N1 ignores dependency features**: the knowledge base maps a crate to all of its
  algorithms, even those that a disabled feature removes.
- **Ambiguous symbols in N2**: some symbols refer to several algorithms (`p256::PublicKey`
  serves ECDSA as well as ECDH); the detector reports all of them, with shared confidence.
- **What a crate implements itself escapes N2**: N2 recognizes calls to libraries, not the
  code that implements them (recall of 0.50 on cryptographic libraries). Algorithms coded by
  hand, without a library, escape both N1 and N2.
- **Protocols negotiated at runtime**: for `rustls` and `russh`, algorithms are chosen during
  negotiation, not named in the code; N2 does not see them. `oqs` and the PQClean/libcrux
  crates have no symbols yet.
- **Bounded resolution of glob re-exports**: N2 follows the crate's re-exports
  (`pub use ring::*;`) to find the external crate behind a local path. In Rust, a local item
  (enum, struct) shadows globs; N2 does not know these items and may then apply a glob in a
  loop (`use crate::EitherOrBoth::*;` in itertools: the path grows at each round). During the
  first run on crates.io, this made the scan run forever on a few crates (cexpr, itertools,
  rcgen…). Resolution is now bounded: a path cannot grow by more than 8 segments, and at most
  1,000 paths are visited. An abandoned resolution leaves a local path that refers to nothing:
  at worst a false negative, never a false positive (no measured effect on the corpus).
- **Knowledge base coverage**: 51 crates. A missing crate is not seen, nor is what depends on
  it. Examples are `ssh-key`, `pkcs5`, and building blocks such as `curve25519-dalek` or
  `keccak`, which match no specific algorithm in the catalogue. In December 2026, a
  [targeted search](detector/tests/corpus/README.md#crates-ratées) (in French) through the
  top 2,000 crates without detections found 15 wrongly missed; 12 are now detected.
- **Small samples**: first-contact batches have 10 crates each, hence wide confidence
  intervals (N2: precision between 0.25 and 0.84 on the stratified batch). Even so, both
  batches were frozen before per-crate details were kept: their interval (Wilson) assumes
  independent detections, so it is too narrow. On the corpus, where these details exist,
  the per-crate bootstrap widens the N1 precision interval from 0.31–0.42 to 0.23–0.50.
- **No N3 yet**: transitive propagation through the dependency graph will come later.

## Repository layout

The project is a processing chain: the **detector** analyzes a crate, the **pipeline** applies
it to the most downloaded crates on crates.io, the **warehouse** models the results, then the
**dashboard** and the **reports** publish them.

```
crates.io ──► pipeline/ ──calls──► detector/ ──► data/ ──► warehouse/ ──► dashboard/, reports/
              (Dagster)            (pqcobs)      (raw)     (dbt+DuckDB)
```

| Folder | Role | Phase | Status |
|---|---|---|---|
| `detector/` | Python package `pqcobs`: analyzes a crate and produces its CBOM | 1 | done |
| `pipeline/` | Python package `pqcobs_pipeline`: incremental scan of crates.io, orchestrated by Dagster | 2 | done |
| `warehouse/` | Modeling of the results (dbt + DuckDB), history | 3 | done |
| `dashboard/` | Public dashboard (static site, trilingual) and local console | 4 | done |
| `action/` | GitHub Action: a crate's CBOM on every workflow run | 4 | done |
| `reports/` | Published reports ("State of crates.io"), in three languages, and their figures | 5 | done |
| `data/` | Downloaded and produced data, **ignored by git** | — | — |

### `detector/` — the detector (`pqcobs`)

Library and command-line tool, published on its own on PyPI
([`pqcobs`](https://pypi.org/project/pqcobs/)). It only *reads* the sources:
nothing is compiled or executed.

```
detector/
├── pyproject.toml          package configuration (dependencies, pytest, ruff)
├── src/pqcobs/
│   ├── knowledge/          knowledge base
│   │   ├── crates.yaml       crates ↔ algorithms, and code symbols (N2)
│   │   └── algorithms.yaml   catalog of algorithms and their classification
│   ├── manifest.py         N1: reading Cargo.toml / Cargo.lock, inferred algorithms
│   ├── source.py           N2: Rust code analysis with tree-sitter
│   ├── cfg.py              evaluation of #[cfg(…)] conditions (code compiled or not)
│   ├── detection.py        shared model: a detection (algorithm, level, confidence…)
│   ├── cbom.py             full analysis of a crate and assembly of the CycloneDX CBOM
│   ├── fetch.py            downloading and verifying sources from crates.io
│   ├── summary.py          Markdown summary of a CBOM
│   └── cli.py              `pqcobs scan` and `pqcobs summary` commands
└── tests/
    ├── corpus/             hand-labeled crates, random batches, RESULTS.md and .json
    ├── fixtures/           demo crate, its expected CBOM and summary
    ├── schemas/            official CycloneDX 1.7 schema, to validate CBOMs
    └── support/            measurement tooling (labels, scores, draws, RESULTS.md)
```

### `pipeline/` — the crates.io scan (`pqcobs_pipeline`)

A separate package that depends on the detector: `pqcobs` thus stays lightweight, without
Dagster. The pipeline is a graph of four Dagster *assets*:

1. **`crates_io_dump`**: downloads the daily crates.io dump (~2.5 GB) and keeps only the
   useful columns;
2. **`population`**: the 2,000 most downloaded crates over 90 days, at their default version;
   registers one scan partition per crate;
3. **`crate_scan`**: one partition per crate (`name@version`): sources downloaded and
   verified, N1 + N2 analysis, result files. Each partition is done only once per detector
   version (incremental processing);
4. **`knowledge_base`**: exports the detector's knowledge base as JSON Lines, for the
   warehouse (DuckDB does not read YAML).

The warehouse (`warehouse/`, dbt) is plugged in through `dagster-dbt`: each dbt model is an
asset of the same graph, downstream of the first four, and each dbt test is a check (*asset
check*) of its model. In the UI, you can thus trace an indicator back to the dump and the
scans it comes from.

Three *sensors* run it unattended: one recomputes the dump, the population and the knowledge
base export as soon as the latest dump is a week old, the second launches the scan of crates
that do not yet have one with the current detector, and the third rebuilds the warehouse once
the scans are finished (see "Running the pipeline").

```
pipeline/
├── pyproject.toml          package configuration; [tool.dagster] for `dagster dev`
├── dagster.yaml            Dagster instance configuration, to copy into DAGSTER_HOME
├── src/pqcobs_pipeline/
│   ├── crates_io.py        crates.io dump: extraction, population, dated snapshot
│   ├── scan.py             scanning a crate, detector fingerprint, crates left to scan
│   ├── automation.py       sensor decisions: refresh, scan, rebuild; safeguards
│   ├── knowledge_export.py knowledge base export for the warehouse
│   ├── warehouse.py        freshness of the dbt manifest (regenerated if the project changed) and of the data
│   ├── pass_report.py      run figures outside the warehouse: durations, dependencies not in the base
│   ├── report_export.py    report figures: the warehouse combined with the hand-verified crates
│   └── definitions.py      assets (dbt included), jobs, sensors, resources
└── tests/
    └── support/fakes.py    fake crates.io (mini dump, .crate archives) served over file://
```

### `warehouse/` — the warehouse (dbt + DuckDB)

A dbt project that reads the pipeline's files in place and builds analysis tables in a DuckDB
database (`data/warehouse.duckdb`):

- **staging**: populations, scans, detections and knowledge base, typed;
- **dimensions**: dumps (the time axis), crates, detector versions, algorithms;
- **facts**: the population of each dump (the denominator, scanned or not), the detections,
  the **post-quantum status** of each crate per level (N1 and N2 never merged, the most urgent
  class taking precedence, with no confidence threshold and no "ready" verdict), and the
  **history** of that status from one dump to the next (entries into and exits from the top
  distinguished from real changes, with the detector held constant).

Quality is checked at every build: consistency tests between sources, data tests, unit tests
of each business rule (proven by deliberately breaking the models). The warehouse is plugged
into Dagster: each model is an asset there, downstream of the dump and the scans, each test a
check, and it is rebuilt after each series of scans. Details, choices and first findings:
[`warehouse/README.md`](warehouse/README.md) (in French).

### `dashboard/` — the dashboard (React + TypeScript)

A React + TypeScript application (Vite, Observable Plot charts), in two parts:

- **the public dashboard**, online at
  [davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/), in
  French, English and German: the state of the latest pass (N1 and N2 side by side, each with
  its measured precision, then the first-encounter measurements) and the detected algorithms,
  by class, along with those in the knowledge base that are never detected. It is a static
  site: it reads JSON files exported from the warehouse by versioned SQL queries, and it is
  republished on every push that touches `dashboard/`;
- **the operations console**, local only: the state of the pipeline and the launch of the
  manual jobs, through Dagster's GraphQL API. It is never published (Dagster has no
  authentication), which the site build checks.

Known limitations, chosen to close phase 4: no "Evolution" page yet (too few dumps for a
meaningful curve; postponed to a future report), no per-crate page, no "Method" page; the
published figures only change once the export is committed. Details:
[`dashboard/README.md`](dashboard/README.md) (in French).

### `data/` — the data (outside git)

Nothing here is versioned: everything is downloaded or recomputed.

```
data/
├── corpus/                 sources of the corpus crates (measurement cache)
├── crates-io-dump/         dump archive and slimmed-down tables (replaced at each dump)
├── populations/            one snapshot per dump: YYYY-MM-DD.jsonl
├── sources/                sources of the scanned crates (cache)
├── scans/<detector>/<crate>@<version>/
│                           cbom.json, detections.jsonl, scan.json
├── knowledge/<detector>/   algorithms.jsonl: this detector's knowledge base
├── warehouse.duckdb        the warehouse, rebuilt by `dbt build` (or by Dagster)
└── dagster/                Dagster instance (DAGSTER_HOME): run history
```

`<detector>` is the detector version followed by a fingerprint of its code, its knowledge base
and the installed versions of its dependencies (tree-sitter, Rust grammar, PyYAML)
(e.g. `0.0.1-8c4a5a1e9ab0`): a modified detector writes to a new folder, without erasing
previous results, which remain comparable.

## Quick start

Python 3.12 or newer is required.

macOS (zsh): the Python shipped with the system is too old; install 3.12 with Homebrew.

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

## Producing a CBOM

The detector is published on PyPI: to use it without cloning the repository, `pip install pqcobs`
(Python 3.12 or later) is enough. Once the package is installed, from PyPI or from the
repository (see above), the `pqcobs` command analyzes a crate's folder, the one that contains
its `Cargo.toml`:

```sh
pqcobs scan detector/tests/fixtures/demo-signer                 # CBOM on standard output
pqcobs scan path/to/my-crate -o my-crate.cbom.json              # CBOM in a file
pqcobs summary my-crate.cbom.json                               # Markdown summary of the CBOM
pqcobs --help
```

Each algorithm found appears with its post-quantum classification, the way it was detected
(dependency, source code) and a confidence between 0 and 1.

### In a GitHub CI

The GitHub Action in the [`action/`](action/README.md) folder does the same on every workflow
run, on Linux, macOS or Windows: it installs pqcobs from PyPI, adds the summary to the run
page and uploads the CBOM as an artifact. It reports without judging: it never fails the job
because of what it finds.

```yaml
steps:
  - uses: actions/checkout@v4
  - uses: DavidJLN/pcq-observatory/action@action-v1
    with:
      path: .            # the crate's folder, the one with its Cargo.toml
```

## Running the pipeline

Install both packages (venv activated, from the repository root):

```sh
pip install -e ./detector -e "./pipeline[dev]"
pytest pipeline
```

Dagster keeps the run history (which partitions are done, with which detector) in the folder
pointed to by the `DAGSTER_HOME` variable: we put it in `data/`. Without it, Dagster uses a
temporary folder and forgets everything when it stops.

The instance reads its configuration from `DAGSTER_HOME/dagster.yaml`. Since that folder is
outside git, the configuration is versioned in `pipeline/dagster.yaml` and copied at launch
(to be redone after each change to the file):
- at most 4 runs in parallel;
- run monitoring: a run whose process has disappeared (machine rebooted, process killed) is
  marked as failed or canceled after a delay, instead of blocking the queue.

```zsh
export DAGSTER_HOME="$PWD/data/dagster"    # absolute path required
mkdir -p "$DAGSTER_HOME"
cp pipeline/dagster.yaml "$DAGSTER_HOME/"
cd pipeline && dagster dev                 # UI at http://localhost:3000
```

On Windows (PowerShell):

```powershell
$env:DAGSTER_HOME = "$PWD\data\dagster"
New-Item -ItemType Directory -Force $env:DAGSTER_HOME
Copy-Item pipeline\dagster.yaml $env:DAGSTER_HOME
cd pipeline; dagster dev
```

Each scan is also limited to 60 s of analysis (`SCAN_TIMEOUT` in `scan.py`): beyond that, the
analysis is killed and the partition fails, visibly and retryably. A source error (download,
checksum, archive) is retried twice, 30 s apart: it may come from a failed transfer.

### What runs on its own

As long as `dagster dev` is running, three sensors (*Automation* tab, enabled by default). None
depends on the time of day: they check whether the data is overdue, and catch up as soon as
Dagster starts if the machine was off. When a sensor does nothing, the UI shows why.

- **`refresh_sensor`**: as soon as the latest dump is 7 days old, downloads the new one
  (~2.5 GB) and recomputes the population. Its metadata gives the number of crates still to be
  scanned with the current detector (`pending`). After a failure, it tries again the next day.
- **`scan_sensor`**: every minute, launches the scan of the crates in the latest population that
  have no result with the current detector. This is the incremental part: after a new dump, the
  new versions; after a change to the detector, the whole population, preceded by the export of
  its knowledge base (`export_knowledge_base` job). The results on disk are the source of
  truth, not Dagster's history.
- **`warehouse_sensor`**: when the data has changed since the last successful build and all scans
  are finished, rebuilds the warehouse (`dbt build`: models, history and tests). A crate whose
  scan failed appears there as `not-scanned`. If the tests pass, the same job then exports the
  dashboard data (`dashboard_data` asset, into `dashboard/public/data/`), to be reviewed and
  then committed. If the build fails, it is not retried on the same data: fix the problem, then
  launch `build_warehouse` by hand.

`scan_sensor` safeguards (`automation.py`):
- **no duplicates**: a crate already requested for the current detector is not requested
  again, even if it failed; a failure is retried by hand, from the partition's page;
- **bounded queue**: at most 100 scans queued or in progress;
- **circuit breaker**: from 10 failures among the last 20 scans, the sensor pauses itself and
  says so (crates.io down, broken detector…). It resumes once the failed partitions have been
  successfully retried by hand.

The first launch is manual, so as not to download ~2.5 GB without being asked: launch the
`refresh_population` job in the UI, and the sensors take over.

## Using the dashboard

### Viewing the site

The public dashboard is online, with no account or installation needed:
**[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/)**.

- **Language**: French, English or German, with the flags at the top right. On a first visit,
  the site uses the browser's language (English if it is none of the three); a choice made
  with the flags is remembered for later visits.
- **Pages**, through the tabs under the title:
  - **Latest pass**: the number of crates per post-quantum status, N1 and N2 side by side,
    then the first-encounter measurements (the honest estimate of the detector's precision);
  - **Algorithms** ([direct link](https://davidjln.github.io/pcq-observatory/#algorithms)):
    in how many crates each algorithm is detected, by class, for the chosen level (N1 or N2),
    with the list of knowledge-base algorithms never detected.
- **Reading the figures**: hovering over a bar shows its count and share; "Show the figures"
  opens the full table. Each level is shown with its measured precision: N1 overestimates by
  construction, N2 is the reference method. The two are not added up, and no status is a
  "ready" or "not ready" verdict.

### The operations console (local)

A second page, which only exists on the machine running the pipeline: it shows the state of
the pipeline (latest dump, crates left to scan, latest runs) and launches the
`refresh_population` and `build_warehouse` jobs, after confirmation. It is never published:
Dagster has no authentication.

```sh
cd pipeline && dagster dev          # Dagster first (see "Running the pipeline")
cd dashboard && npm ci              # in another terminal; once (Node.js ≥ 26)
npm run console                     # opens http://localhost:5173/console.html
```

### Updating the published figures

The site does not read the warehouse: it reads the JSON files in `dashboard/public/data/`,
which are committed. To publish a new pass:

1. let `warehouse_sensor` launch `build_warehouse` after the scans, or launch it by hand
   (from the console or Dagster): it rebuilds the warehouse, then rewrites these files if the
   tests pass. Without Dagster, after a `dbt build`:
   `python -m pqcobs_pipeline.dashboard_export`;
2. review the diff of `dashboard/public/data/`, then commit and push to `main`;
3. the "Tableau de bord" workflow (*Actions* tab) checks, builds and republishes the site within
   a few minutes.

### Running the site locally (development)

```sh
cd dashboard
npm ci              # once
npm run dev         # http://localhost:5173, reloaded on every change
npm test            # tests
```

Details (pages, translations, data, publishing):
[`dashboard/README.md`](dashboard/README.md) (in French).

## Glossary

### Cryptography

| Term | Definition |
|---|---|
| **AEAD** | *Authenticated Encryption with Associated Data*: encryption that also guarantees integrity (AES-GCM, ChaCha20-Poly1305). |
| **Asymmetric (public-key)** | Cryptography with a public/private key pair: signatures, key exchange, encryption (RSA, ECDSA, ML-KEM…). |
| **FIPS 203 / 204 / 205** | NIST post-quantum standards (August 2024): ML-KEM, ML-DSA, SLH-DSA. |
| **Grover's algorithm** | Quantum search algorithm: roughly halves the security of symmetric cryptography and hashing. |
| **Harvest now, decrypt later** | Recording encrypted data today in order to decrypt it once a quantum computer exists. |
| **Hash** | Function that produces a fixed-size digest (SHA-256, SHA-3). |
| **Hybrid** | Combination of a classical and a post-quantum algorithm (X25519MLKEM768): secure as long as either of the two holds. |
| **KDF** | *Key Derivation Function*: derives keys from a secret or a password (HKDF, PBKDF2, scrypt, Argon2). |
| **Key exchange / KEM** | Mechanism by which two parties obtain a shared secret (ECDH, X25519, ML-KEM). A KEM (*Key Encapsulation Mechanism*) is its standardized post-quantum form. |
| **MAC** | *Message Authentication Code*: proves the integrity and origin of a message with a shared key (HMAC, CMAC). |
| **Post-quantum (PQC)** | Classical cryptography, run on ordinary computers, but resistant to known quantum attacks. |
| **Shor's algorithm** | Quantum algorithm that factors and computes discrete logarithms efficiently: it breaks RSA, DH and elliptic curves. |
| **Signature** | Proof, verifiable with the public key, that a message comes from the holder of the private key (RSA, ECDSA, Ed25519, ML-DSA). |
| **Symmetric** | Cryptography with a shared secret key: encryption (AES, ChaCha20) and MACs. |

### Inventory and formats

| Term | Definition |
|---|---|
| **CBOM** | *Cryptographic Bill of Materials*: inventory of a piece of software's cryptographic algorithms, keys and protocols. |
| **CycloneDX** | OWASP standard for software bills of materials (SBOM); since version 1.6 it also describes cryptographic assets (CBOM). |
| **purl** | *Package URL*: standardized identifier of a package (`pkg:cargo/rsa@0.9.8`). |
| **SBOM** | *Software Bill of Materials*: list of a piece of software's components (dependencies). |

### Rust

| Term | Definition |
|---|---|
| **Cargo.lock** | File that pins the exact version of each dependency. |
| **Cargo.toml** | A crate's manifest: name, version, dependencies, features. |
| **`#[cfg(…)]`** | Conditional compilation attribute: the code is only compiled if the condition (feature, platform, test…) is true. |
| **Crate** | Rust package (library or program). |
| **crates.io** | Public registry of Rust crates. |
| **Feature** | Compilation option of a crate, which enables code or optional dependencies. |
| **Re-export** | `pub use other_crate::…;`: a module makes an item from elsewhere available under its own name. |
| **`use`** | Declaration that imports an item (`use rsa::pss::SigningKey;`). |

### Detection and measurement

| Term | Definition |
|---|---|
| **Confidence** | Number between 0 and 1 attached to a detection: 1 if only one algorithm is possible, 1/n if there are n. |
| **False negative** | Algorithm used but not detected. |
| **False positive** | Algorithm detected but not used. |
| **Knowledge base** | YAML files that map crates and symbols to algorithms, and classify each algorithm. |
| **Labeled corpus** | Crates whose actually used algorithms have been recorded by hand, to measure the detector. |
| **N1 / N2 / N3** | Detection levels: manifest (dependencies), source code, transitive propagation through the dependency graph. |
| **Precision** | Share of detections that are correct: TP / (TP + FP). |
| **Recall** | Share of the algorithms used that are detected: TP / (TP + FN). |
| **Toolkit** | Library that provides many algorithms (`ring`, `openssl`): depending on it says little about which ones are used. |
| **tree-sitter** | Parser that turns source code into a tree, queryable without compiling. |

### Data and orchestration

| Term | Definition |
|---|---|
| **Asset** | In Dagster, a piece of data produced by the pipeline (file, table, value), described by the function that computes it and the assets it depends on. |
| **Asset check** | In Dagster, a quality check attached to an asset and displayed next to it. Here, each dbt test becomes the check of the model it verifies. |
| **code_version** | In Dagster, the version of the code that produces an asset. Here, the detector's fingerprint: a partition scanned with another detector is flagged as stale. |
| **Dagster** | Open source orchestrator written in Python. It describes the pipeline as a graph of *assets* rather than tasks, remembers what was produced, when and from what, and provides a web UI to launch and monitor runs. |
| **Data warehouse** | Database organized for analysis rather than day-to-day operations: raw data is cleaned then modeled as facts and dimensions, and history is kept to track changes over time. |
| **dbt** | *data build tool*: tool that describes a warehouse's transformations as versioned SQL queries (one file per table), runs them in dependency order, and checks them with tests (data tests on the produced tables, unit tests on crafted inputs). |
| **Dimension** | In a warehouse, a table that describes the context of facts (a crate, an algorithm and its classification, a detector version, a dump date): it is what you filter and group by. |
| **DuckDB** | *Embedded* analytical database: a library, with no server, whose database fits in a single file. It stores data by column, which makes aggregations over many rows fast, and reads JSON Lines, CSV and Parquet directly. It is the local equivalent of a cloud warehouse (Snowflake, BigQuery). |
| **Dump** | Full copy of a database, published as files. crates.io publishes the public part of its own every night (one CSV per table). |
| **Fact** | In a warehouse, a table of events or measurements, at a precise *grain* (one row = one crate in one dump, one detection…): it is what you count and aggregate. |
| **Incremental** | Processing that only redoes what has changed (here: new version of a crate, of the detector or of the knowledge base), instead of recomputing everything. |
| **JSON Lines** | Text format with one JSON object per line (`.jsonl`): easy to write incrementally, read directly by DuckDB. |
| **Manifest (dbt)** | The `target/manifest.json` file, produced by `dbt parse`: the compiled description of the project (models, sources, tests and their dependencies). It is this file, not the SQL files, that Dagster reads to build its assets; hence its regeneration as soon as it is stale. |
| **OLAP / OLTP** | The two families of databases. OLTP (transactional, e.g. PostgreSQL): read or modify a few rows at a time, row-oriented storage. OLAP (analytical, e.g. DuckDB): aggregate a few columns over all rows, column-oriented storage. |
| **Orchestrator** | Tool that chains the steps of a data pipeline in the right order, schedules them, retries what failed and keeps the run history. |
| **Partition** | In Dagster, a slice of an asset tracked separately: here, the scan of one crate (`ring@0.17.14`). Each partition can be launched, retried or backfilled on its own. |
| **Resource** | In Dagster, an object provided to assets (a service URL, a storage folder): it can be swapped in tests without touching the assets. |
| **Run key** | Key attached by a sensor to a requested run: Dagster never launches two requests with the same key. |
| **Schedule** | In Dagster, triggering of a *job* (set of assets to produce) at a fixed time, described by a cron expression (`0 4 * * 1`: Mondays at 04:00). The project uses none: its sensors catch up when the machine was off. |
| **Seed** | In dbt, a small reference table written by hand as CSV and versioned with the code (here, the catalog of statuses and their order of urgency): a project decision, not a measurement. |
| **Sensor** | In Dagster, a function called at regular intervals that looks at the state of the world (files, past runs) and decides which runs to request. |
| **Staging** | First layer of a warehouse: one table (or view) per raw source, renamed, typed and cleaned, with no business rules. Subsequent layers never read the raw data directly. |

## License

[MIT](LICENSE). The published `pqcobs` package ships the same text (`detector/LICENSE`, an
identical copy, checked by the tests).
