# CLAUDE.md — pqc-observatory

Instructions pour Claude Code sur ce dépôt.

## Le projet en une phrase

Un **observatoire de la préparation post-quantique** : on détecte la cryptographie utilisée par des
projets open source (d'abord les crates Rust de crates.io), on produit un **CBOM** (Cryptographic Bill
of Materials, format CycloneDX) par projet, puis on agrège tout dans un entrepôt de données pour
répondre à « quelle part de l'écosystème est prête pour le post-quantique, et comment ça évolue ? ».

Objectif secondaire assumé : projet de portfolio (Data Engineering + sécurité). La qualité, la
reproductibilité et la mesure de la précision priment sur l'étendue fonctionnelle.

## Règles de travail (à respecter impérativement)

- **Langue** : échanges, commentaires de code, docs et messages de commit **en français**.
  Les identifiants (noms de fonctions, variables, fichiers) restent en anglais.
  Exception : ce qui s'affiche sur PyPI (`detector/README.md`, `description` du
  `detector/pyproject.toml`) ou dans la CI des utilisateurs (le résumé de `pqcobs summary`)
  est en anglais, pour un public international. Le tableau de bord public est trilingue
  (français, anglais, allemand, au choix du visiteur) : le français fait référence, et tout
  texte ajouté l'est dans les trois langues dans la même passe.
- **Code pédagogique** : l'utilisateur apprend. Commenter le *pourquoi* et les notions non évidentes
  (formats, standards, choix d'outils), pas paraphraser le code ligne par ligne.
- **TDD** : écrire les tests **avant** le code. Un test rouge, puis le code minimal qui le fait passer.
- **Petits pas** : une phase à la fois (voir la feuille de route), ne pas anticiper les phases suivantes.
- **Pas de secrets** dans le dépôt (tokens GitHub, clés API) : variables d'environnement uniquement.
- Ne jamais mentionner dans ce dépôt de travaux de sécurité non encore divulgués publiquement.
- **README traduits** : le `README.md` racine (français) fait référence ; `README-english.md` et
  `README-deutsch.md` en sont les traductions. Toute modification du README français est
  reportée dans la même passe dans les deux traductions (mêmes sections, mêmes chiffres), en
  gardant le sélecteur de langue en tête des trois fichiers.
- Jamais de commit ou de push (seul l'utilisateur s'en occupe), simplement donner des noms pour les commit à sa demande.

## Structure

```
detector/    paquet Python `pqcobs` (publiable sur PyPI) : analyse un projet → CBOM
  src/pqcobs/
    knowledge/   base de connaissances YAML : crates/bibliothèques ↔ algorithmes
    manifest.py  N1 : dépendances (Cargo.toml / Cargo.lock)        [phase 1]
    source.py    N2 : analyse du code source via tree-sitter       [phase 1]
    graph.py     N3 : propagation transitive                       [plus tard]
    cbom.py      sortie CycloneDX CBOM                             [phase 1]
    cli.py       interface en ligne de commande                    [phase 1]
    summary.py   résumé markdown d'un CBOM (`pqcobs summary`)      [phase 4]
  tests/       tests pytest + corpus de crates étiquetées à la main
pipeline/    orchestration Dagster : dump crates.io, scan du top 2 000, incrémental    [phase 2]
             (enrichissement RustSec/OSV reporté : à reprendre si un rapport en a besoin)
warehouse/   projet dbt sur DuckDB : staging → faits/dimensions, historique            [phase 3]
             (historique à détecteur constant ; statut par niveau, sans seuil ni verdict :
             voir le cadrage dans warehouse/README.md)
dashboard/   application React + TypeScript (Vite), graphiques Observable Plot          [phase 4]
             - tableau de bord : site statique en lecture seule, publiable (GitHub Pages),
               construit à partir de données exportées par des requêtes versionnées ;
             - console d'exploitation : en local seulement (construction locale), déclenche
               et suit le pipeline via l'API GraphQL de Dagster. Jamais publiée : Dagster
               open source n'a pas d'authentification.
action/      GitHub Action composite qui produit le CBOM d'un dépôt                    [phase 4]
             (installe pqcobs depuis PyPI dans un venv dédié ; CBOM en artefact, résumé
             dans le job summary ; pas de `fail-on` en v1 ; tags `action-vX`, distincts des
             tags `vX.Y.Z` de PyPI ; pas de Marketplace)
reports/     rapports publiés (« État de crates.io, <mois> <année> »)                 [phase 5]
             (trilingues, le français fait référence ; une édition est figée sur son dump ;
             chiffres dans reports/data/<édition>/, tirés des crates vérifiées à la main)
```

## Niveaux de détection

- **N1 — manifeste** : une crate dépend de `rsa`, `p256`, `ml-kem`… → algorithmes déduits via la
  base de connaissances (confiance 1/n). Rapide, mais surestime (dépendre ≠ utiliser). Si la
  crate analysée figure elle-même dans la base, elle implémente ses algorithmes (confiance 1,0).
- **N2 — code source** : `use rsa::...`, types et constantes réellement utilisés, tailles de clés.
- **N3 — transitif** : quelle crate hérite de quelle crypto via le graphe de dépendances.

Chaque détection porte son niveau et une **confiance**, pour pouvoir mesurer la précision.

## Classification des algorithmes

Chaque algorithme de la base de connaissances est classé :
- `quantum-vulnerable` : RSA, ECDSA, ECDH, Ed25519, X25519, DH, DSA… (cassés par Shor)
- `quantum-resistant` : ML-KEM, ML-DSA, SLH-DSA, HQC, FrodoKEM… (post-quantiques)
- `quantum-weakened` : symétrique / hachage dont la sécurité restante après Grover est
  < 128 bits (AES-128, AES-192, SHA-224…) — à surveiller
- `quantum-safe-symmetric` : sécurité restante après Grover ≥ 128 bits (AES-256, ChaCha20,
  SHA-256, SHA-384/512, SHA3-256…) — marge suffisante
- `hybrid` : combinaisons classique + post-quantique (ex. X25519MLKEM768)
- `classically-broken` : déjà cassé sans ordinateur quantique (MD5, SHA-1…) ; prime sur les
  autres classes, car c'est le risque le plus urgent

## Mesure de la précision (non négociable)

Le risque principal du projet est le faux positif. On maintient un **corpus étiqueté à la main**
(objectif : ~50 crates) dans `detector/tests/corpus/` et on publie précision et rappel par niveau.
Toute modification de la base de connaissances ou des détecteurs doit garder ces chiffres à jour.

## Commandes

Python ≥ 3.12 requis, pas de `uv` : on utilise `venv` + `pip`. Le venv se crée à la racine du dépôt.

### macOS (zsh)

Le Python livré avec macOS (`/usr/bin/python3`, 3.9) est trop ancien : il faut installer 3.12
via Homebrew et créer le venv **avec cet interpréteur**. Une fois le venv activé, `python` pointe
sur le bon interpréteur.

```zsh
brew install python@3.12                 # une seule fois
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./detector[dev]"
pip install -e ./detector -e "./pipeline[dev]"   # pipeline (phase 2) : Dagster
pip install -r warehouse/requirements.txt         # entrepôt (phase 3) : dbt seul, comme en CI
```

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./detector[dev]"
pip install -e ./detector -e "./pipeline[dev]"   # pipeline (phase 2) : Dagster
pip install -r warehouse/requirements.txt         # entrepôt (phase 3) : dbt seul, comme en CI
```

### Commandes courantes (venv activé, depuis la racine du dépôt)

```sh
pytest detector                # tests
pytest detector -m corpus      # mesure sur le corpus (télécharge les crates au 1er passage)
python detector/tests/support/measure.py   # régénère les chiffres publiés (corpus/RESULTS.md et RESULTS.json)
python detector/tests/support/sample.py draw random-AAAA-MM-JJ -k 10   # tire un lot au hasard
python detector/tests/support/measure.py --first-contact random-AAAA-MM-JJ  # fige sa mesure
ruff check detector            # lint
ruff format detector           # formatage
ruff format --check detector   # vérification du formatage, comme en CI
pytest pipeline                # tests du pipeline (ruff s'utilise de même sur pipeline)
export DAGSTER_HOME="$PWD/data/dagster" && mkdir -p "$DAGSTER_HOME"  # historique Dagster
cp pipeline/dagster.yaml "$DAGSTER_HOME/"   # config versionnée de l'instance (concurrence, surveillance)
(cd pipeline && dagster dev)   # interface Dagster locale sur http://localhost:3000
(cd warehouse && dbt build)    # entrepôt : construit les modèles et lance tous les tests
(cd warehouse && dbt test --select test_type:unit)   # tests unitaires seuls, comme en CI
python -m pqcobs_pipeline.dashboard_export   # entrepôt → dashboard/public/data/ (à commiter)
python -m pqcobs_pipeline.report_export 2026-12   # chiffres du rapport → reports/data/2026-12/ (à commiter)
(cd dashboard && npm ci)       # tableau de bord (phase 4) : Node.js ≥ 26
(cd dashboard && npm test && npm run typecheck)   # tests et types, comme en CI
(cd dashboard && npm run dev)  # serveur de développement sur http://localhost:5173
(cd dashboard && npm run console)   # console d'exploitation locale (dagster dev doit tourner)
```

dbt se lance toujours depuis `warehouse/` : il y trouve `profiles.yml`, et les chemins vers
`data/` sont relatifs à ce dossier (`PQCOBS_DATA_DIR` pour en changer).

## Conventions

- Layout `src/`, build `hatchling`, configuration dans `detector/pyproject.toml` et
  `pipeline/pyproject.toml` (paquet séparé `pqcobs_pipeline`, qui dépend de `pqcobs`).
- Typage : annotations de type partout, `dataclasses` pour les modèles.
- Lecture de TOML via `tomllib` (bibliothèque standard), YAML via `PyYAML`.
- Dépendances ajoutées seulement quand une phase en a besoin (pas d'installation anticipée).

## Feuille de route & état

| Phase | Contenu | État |
|---|---|---|
| 0 | Cadrage : base de connaissances (~30 crates), schéma CBOM, corpus de test | terminé |
| 1 | Détecteur N1 + N2 + sortie CBOM + CLI (TDD) | terminé (limites connues : README) |
| 2 | Pipeline Dagster : dump crates.io, scan ~2 000 crates, incrémental | terminé |
| 3 | Entrepôt dbt/DuckDB, tests de qualité, historique | terminé |
| 4 | Dashboard (tableau de bord public + console locale) + GitHub Action + publication PyPI | terminé le 2026-12-17 (PyPI : 0.1.0 le 2026-12-14, 0.2.0 avec `pqcobs summary` le 2026-12-15, 0.3.0 avec la base élargie le 2026-12-22 ; GitHub Action composite le 2026-12-15 ; tableau de bord trilingue en ligne sur GitHub Pages, pages « État du dernier passage » et « Algorithmes », et console locale le 2026-12-17 ; limites connues : dashboard/README.md) |
| 5 | Premier rapport « État de crates.io » | terminé le 2026-12-22 (édition de décembre 2026, en français, anglais et allemand : `reports/2026-12-etat-crates-io*.md` ; 87 crates vérifiées à la main ; chiffres produits par `pqcobs_pipeline.report_export` ; reportés : dépendances indirectes N3, annoncées pour le prochain rapport, et page « Évolution » du tableau de bord) |

Mettre à jour ce tableau à la fin de chaque phase.
