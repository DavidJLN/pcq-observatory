# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). « Sans FP » : nombre de crates où le détecteur n'a rien
inventé, seul chiffre qui juge les crates sans crypto. Un « — » signale un ratio indéfini
(division par zéro).

## N1 — manifeste

Algorithmes déduits des dépendances compilées par défaut, via la base de connaissances, et
ceux de la crate elle-même quand elle figure dans la base (elle les implémente). Une crate
absente de la base qui recode un algorithme à la main n'est pas vue.

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 4 | 1 | 11 | 9 | 0 | 0.55 | 1.00 |
| crypto-user | 9 | 1 | 72 | 80 | 3 | 0.47 | 0.96 |
| false-positive-trap | 7 | 5 | 1 | 50 | 0 | 0.02 | 1.00 |
| no-crypto | 6 | 6 | 0 | 0 | 0 | — | — |
| **total** | 26 | 13 | 84 | 139 | 3 | 0.38 | 0.97 |

## N2 — code source

Algorithmes désignés par les chemins du code (importés par `use` ou écrits directement,
comme `md5::Md5::new()`), via les symboles de la base de connaissances, dans le code compilé
par une installation par défaut : fichiers atteints depuis les racines (`src/lib.rs`,
`build.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous une feature non activée
exclu. Les chemins sont résolus à travers les imports et les réexports de la crate
(`pub(crate) use ring::*;` dans un module). Limites actuelles, qui expliquent l'essentiel des
erreurs : ce que la crate implémente elle-même, avec ou sans bibliothèque, n'est pas vu (faux
négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes (faux positifs).

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 4 | 4 | 5 | 0 | 6 | 1.00 | 0.45 |
| crypto-user | 9 | 6 | 61 | 3 | 14 | 0.95 | 0.81 |
| false-positive-trap | 7 | 7 | 1 | 0 | 0 | 1.00 | 1.00 |
| no-crypto | 6 | 6 | 0 | 0 | 0 | — | — |
| **total** | 26 | 23 | 67 | 3 | 20 | 0.96 | 0.77 |
