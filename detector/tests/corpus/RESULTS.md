# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). Un « — » signale un ratio indéfini (division par zéro).

## N1 — dépendances

Algorithmes déduits des dépendances compilées par défaut, via la base de connaissances.
Sur `crypto-library`, N1 rate par construction les algorithmes que la crate implémente
elle-même : il ne voit que ce que ses dépendances fournissent.

| Catégorie | Crates | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|
| crypto-library | 2 | 5 | 8 | 2 | 0.38 | 0.71 |
| crypto-user | 6 | 26 | 37 | 4 | 0.41 | 0.87 |
| false-positive-trap | 3 | 1 | 35 | 0 | 0.03 | 1.00 |
| no-crypto | 3 | 0 | 0 | 0 | — | — |
| **total** | 14 | 32 | 80 | 6 | 0.29 | 0.84 |

## N2 — code source

Algorithmes désignés par les chemins importés (`use`), via les symboles de la base de
connaissances, dans le code compilé par une installation par défaut : fichiers atteints depuis
les racines (`src/lib.rs`, `build.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous
une feature non activée exclu. Limites actuelles, qui expliquent l'essentiel des erreurs : les
chemins écrits en entier dans le code, sans `use`, et ce que la crate implémente elle-même ne
sont pas vus (faux négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes
(faux positifs).

| Catégorie | Crates | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|
| crypto-library | 2 | 3 | 0 | 4 | 1.00 | 0.43 |
| crypto-user | 6 | 9 | 1 | 21 | 0.90 | 0.30 |
| false-positive-trap | 3 | 0 | 0 | 1 | — | 0.00 |
| no-crypto | 3 | 0 | 0 | 0 | — | — |
| **total** | 14 | 12 | 1 | 26 | 0.92 | 0.32 |
