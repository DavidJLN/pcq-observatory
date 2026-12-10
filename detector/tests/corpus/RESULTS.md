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
| crypto-library | 2 | 0 | 7 | 8 | 0 | 0.47 | 1.00 |
| crypto-user | 7 | 1 | 47 | 56 | 3 | 0.46 | 0.94 |
| false-positive-trap | 3 | 2 | 1 | 35 | 0 | 0.03 | 1.00 |
| no-crypto | 3 | 3 | 0 | 0 | 0 | — | — |
| **total** | 15 | 6 | 55 | 99 | 3 | 0.36 | 0.95 |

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
| crypto-library | 2 | 2 | 3 | 0 | 4 | 1.00 | 0.43 |
| crypto-user | 7 | 5 | 44 | 2 | 6 | 0.96 | 0.88 |
| false-positive-trap | 3 | 3 | 1 | 0 | 0 | 1.00 | 1.00 |
| no-crypto | 3 | 3 | 0 | 0 | 0 | — | — |
| **total** | 15 | 13 | 48 | 2 | 10 | 0.96 | 0.83 |
