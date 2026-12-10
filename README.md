# pqc-observatory

> Observatoire de la préparation post-quantique de l'écosystème open source.

**Statut : en construction (phase 1 : le détecteur).**

La migration vers la cryptographie post-quantique commence par un **inventaire** : savoir quels
algorithmes sont utilisés, où, et lesquels seront cassés par un ordinateur quantique (RSA, ECDSA,
ECDH…). Ce projet automatise cet inventaire pour l'écosystème Rust (crates.io), en produisant pour
chaque projet un **CBOM** (Cryptographic Bill of Materials) au format standard CycloneDX, puis en
agrégeant les résultats pour suivre l'évolution de l'écosystème dans le temps.

## Avancement

| Phase | Contenu | État |
|---|---|---|
| 0 | Cadrage : base de connaissances, schéma CBOM, corpus de test | terminé |
| 1 | Détecteur N1 + N2 + sortie CBOM + CLI | **en cours** |
| 2 | Pipeline : scan de ~2 000 crates de crates.io | à faire |
| 3 | Entrepôt de données et historique | à faire |
| 4 | Tableau de bord, GitHub Action, publication PyPI | à faire |
| 5 | Premier rapport « État de crates.io » | à faire |

Ce que le détecteur sait déjà faire :

- **base de connaissances** : 32 crates, 65 algorithmes, chacun classé (`quantum-vulnerable`,
  `quantum-resistant`, `quantum-weakened`, `quantum-safe-symmetric`, `hybrid`,
  `classically-broken`) ;
- **N1, manifeste** : lit `Cargo.toml` (features par défaut, dépendances optionnelles,
  renommées, propres à une plateforme) et `Cargo.lock` (versions exactes), et en déduit les
  algorithmes possibles ; une crate présente dans la base (`ml-kem`…) implémente les siens ;
- **N2, code source** : analyse le code Rust avec tree-sitter (`use` et chemins écrits
  directement, comme `md5::Md5::new()`) et relie les symboles aux algorithmes, avec fichier
  et ligne. Comme le compilateur, il ne lit que le code
  d'une installation par défaut : modules atteints depuis `src/lib.rs`, code de test et
  features optionnelles (`#[cfg(…)]`) exclus ;
- **CBOM** : assemble les détections en un document CycloneDX 1.7 valide et reproductible
  (même code analysé, même document, octet pour octet) ;
- **CLI** : `pqcobs scan <dossier>` écrit le CBOM d'une crate ;
- **mesure de la précision** : sur un corpus de crates étiquetées à la main, avec les chiffres
  publiés dans [`detector/tests/corpus/RESULTS.md`](detector/tests/corpus/RESULTS.md).

Mesure actuelle sur le corpus (14 crates) : précision 0,30 et rappel 0,89 pour N1,
précision 0,92 et rappel 0,61 pour N2. Reste à faire en phase 1 : un meilleur rappel de N2
(réexports locaux, algorithmes recodés à la main) et l'agrandissement du corpus.

## Composants

| Dossier | Rôle |
|---|---|
| `detector/` | Bibliothèque + CLI Python : analyse un projet, produit son CBOM |
| `pipeline/` | Ingestion et scan continu de crates.io (Dagster) |
| `warehouse/` | Modélisation des résultats (dbt + DuckDB) |
| `dashboard/` | Tableau de bord public (site statique) |
| `action/` | GitHub Action : le CBOM de votre dépôt à chaque push |
| `reports/` | Rapports publiés |

## Démarrage rapide

Python 3.12 ou plus récent est requis.

macOS (zsh) : le Python livré avec le système est trop ancien, on installe 3.12 avec Homebrew.

```zsh
brew install python@3.12
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./detector[dev]"
pytest detector
```

Windows (PowerShell) :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./detector[dev]"
pytest detector
```

## Produire un CBOM

Une fois le paquet installé (voir ci-dessus), la commande `pqcobs` analyse le dossier d'une
crate, celui qui contient son `Cargo.toml` :

```sh
pqcobs scan detector/tests/fixtures/demo-signer                 # CBOM sur la sortie standard
pqcobs scan chemin/vers/ma-crate -o ma-crate.cbom.json          # CBOM dans un fichier
pqcobs --help
```

Chaque algorithme trouvé y apparaît avec sa classification post-quantique, la façon dont il a
été détecté (dépendance, code source) et une confiance entre 0 et 1.

## Licence

À définir (MIT ou Apache-2.0, comme l'écosystème Rust).
