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
| crypto-user | 2 | 12 | 21 | 1 | 0.36 | 0.92 |
| false-positive-trap | 1 | 0 | 0 | 0 | — | — |
| no-crypto | 3 | 0 | 0 | 0 | — | — |
| **total** | 8 | 17 | 29 | 3 | 0.37 | 0.85 |

## N2 — code source

Algorithmes désignés par les chemins importés (`use`) dans `src/` et `build.rs`, via les
symboles de la base de connaissances. Limites actuelles, qui expliquent l'essentiel des
erreurs : les `use` sous `#[cfg(test)]` ou `#[cfg(feature = "…")]` sont comptés comme les
autres (faux positifs) ; les chemins écrits en entier dans le code, sans `use`, et ce que la
crate implémente elle-même ne sont pas vus (faux négatifs).

| Catégorie | Crates | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|
| crypto-library | 2 | 3 | 0 | 4 | 1.00 | 0.43 |
| crypto-user | 2 | 7 | 7 | 6 | 0.50 | 0.54 |
| false-positive-trap | 1 | 0 | 8 | 0 | 0.00 | — |
| no-crypto | 3 | 0 | 0 | 0 | — | — |
| **total** | 8 | 10 | 15 | 10 | 0.40 | 0.50 |
