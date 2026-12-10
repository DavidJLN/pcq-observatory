# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). « Sans FP » : nombre de crates où le détecteur n'a rien
inventé, seul chiffre qui juge les crates sans crypto. Un « — » signale un ratio indéfini
(division par zéro).

## N1 — dépendances

Algorithmes déduits des dépendances compilées par défaut, via la base de connaissances.
Sur `crypto-library`, N1 rate par construction les algorithmes que la crate implémente
elle-même : il ne voit que ce que ses dépendances fournissent.

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 2 | 0 | 5 | 8 | 2 | 0.38 | 0.71 |
| crypto-user | 6 | 1 | 26 | 37 | 4 | 0.41 | 0.87 |
| false-positive-trap | 3 | 2 | 1 | 35 | 0 | 0.03 | 1.00 |
| no-crypto | 3 | 3 | 0 | 0 | 0 | — | — |
| **total** | 14 | 6 | 32 | 80 | 6 | 0.29 | 0.84 |

## N2 — code source

Algorithmes désignés par les chemins du code (importés par `use` ou écrits directement,
comme `md5::Md5::new()`), via les symboles de la base de connaissances, dans le code compilé
par une installation par défaut : fichiers atteints depuis les racines (`src/lib.rs`,
`build.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous une feature non activée
exclu. Limites actuelles, qui expliquent l'essentiel des erreurs : ce que la crate implémente
elle-même et les réexports locaux (`pub(crate) use ring::*;`) ne sont pas vus (faux
négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes (faux positifs).

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision | Rappel |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 2 | 2 | 3 | 0 | 4 | 1.00 | 0.43 |
| crypto-user | 6 | 4 | 20 | 2 | 10 | 0.91 | 0.67 |
| false-positive-trap | 3 | 3 | 0 | 0 | 1 | — | 0.00 |
| no-crypto | 3 | 3 | 0 | 0 | 0 | — | — |
| **total** | 14 | 12 | 23 | 2 | 15 | 0.92 | 0.61 |
