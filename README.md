# pqc-observatory

> Observatoire de la préparation post-quantique de l'écosystème open source.

**Statut : en construction (phase 0).**

La migration vers la cryptographie post-quantique commence par un **inventaire** : savoir quels
algorithmes sont utilisés, où, et lesquels seront cassés par un ordinateur quantique (RSA, ECDSA,
ECDH…). Ce projet automatise cet inventaire pour l'écosystème Rust (crates.io), en produisant pour
chaque projet un **CBOM** (Cryptographic Bill of Materials) au format standard CycloneDX, puis en
agrégeant les résultats pour suivre l'évolution de l'écosystème dans le temps.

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

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./detector[dev]"
pytest detector
```

## Licence

À définir (MIT ou Apache-2.0, comme l'écosystème Rust).
