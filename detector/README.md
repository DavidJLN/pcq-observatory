# pqcobs

Détecte la cryptographie utilisée par un projet (Rust pour commencer) et produit son **CBOM**
(Cryptographic Bill of Materials) au format CycloneDX, avec la classification post-quantique de
chaque algorithme.

```sh
pip install -e ./detector
pqcobs scan chemin/vers/ma-crate -o ma-crate.cbom.json
```

Fait partie du projet [pqc-observatory](../README.md). En construction.
