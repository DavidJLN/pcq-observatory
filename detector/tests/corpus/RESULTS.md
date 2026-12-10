# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). « Sans FP » : nombre de crates où le détecteur n'a rien
inventé, seul chiffre qui juge les crates sans crypto. Un « — » signale un ratio indéfini
(division par zéro).

Entre parenthèses, l'intervalle de confiance à 95 % (Wilson) : la plage où se trouve
probablement la vraie valeur, compte tenu du petit nombre d'observations. Il suppose les
détections indépendantes ; celles d'une même crate ne le sont pas tout à fait, il est donc
un peu trop étroit.

## Première rencontre (estimation honnête)

Chaque lot tiré au hasard est mesuré **avant** toute correction du détecteur, et ce
résultat est figé (`measures/first_contact.yaml`). C'est la meilleure estimation de ce que
vaut le détecteur sur des crates inconnues. Les tableaux suivants portent sur tout le
corpus après corrections : le détecteur a été réglé sur ces crates, ils sont donc
optimistes.

| Lot | Mesuré le | Version | Crates | N1 précision | N1 rappel | N1 sans FP | N2 précision | N2 rappel | N2 sans FP |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| random-2026-12-10 | 2026-12-10 | 0.0.1 | 10 | — | — | 10 | — | — | 10 |

## N1 — manifeste

Algorithmes déduits des dépendances compilées par défaut, via la base de connaissances, et
ceux de la crate elle-même quand elle figure dans la base (elle les implémente). Une crate
absente de la base qui recode un algorithme à la main n'est pas vue.

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 9 | 4 | 28 | 16 | 0 | 0.64 (0.49–0.76) | 1.00 (0.88–1.00) |
| crypto-user | 9 | 1 | 72 | 80 | 3 | 0.47 (0.40–0.55) | 0.96 (0.89–0.99) |
| false-positive-trap | 8 | 6 | 1 | 50 | 0 | 0.02 (0.00–0.10) | 1.00 (0.21–1.00) |
| no-crypto | 15 | 15 | 0 | 0 | 0 | — | — |
| **total** | 41 | 26 | 101 | 146 | 3 | 0.41 (0.35–0.47) | 0.97 (0.92–0.99) |

## N2 — code source

Algorithmes désignés par les chemins du code (importés par `use` ou écrits directement,
comme `md5::Md5::new()`), via les symboles de la base de connaissances, dans le code compilé
par une installation par défaut : fichiers atteints depuis les racines (`src/lib.rs`,
`build.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous une feature non activée
exclu. Les chemins sont résolus à travers les imports et les réexports de la crate
(`pub(crate) use ring::*;` dans un module). Limites actuelles, qui expliquent l'essentiel des
erreurs : ce que la crate implémente elle-même, avec ou sans bibliothèque, n'est pas vu (faux
négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes (faux positifs).

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 9 | 9 | 14 | 0 | 14 | 1.00 (0.78–1.00) | 0.50 (0.33–0.67) |
| crypto-user | 9 | 6 | 61 | 3 | 14 | 0.95 (0.87–0.98) | 0.81 (0.71–0.89) |
| false-positive-trap | 8 | 8 | 1 | 0 | 0 | 1.00 (0.21–1.00) | 1.00 (0.21–1.00) |
| no-crypto | 15 | 15 | 0 | 0 | 0 | — | — |
| **total** | 41 | 38 | 76 | 3 | 28 | 0.96 (0.89–0.99) | 0.73 (0.64–0.81) |
