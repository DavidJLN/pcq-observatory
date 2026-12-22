# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). « Sans FP » : nombre de crates où le détecteur n'a rien
inventé, seul chiffre qui juge les crates sans crypto. Un « — » signale un ratio indéfini
(division par zéro).

Entre parenthèses, l'intervalle de confiance à 95 % : la plage où se trouve probablement la
vraie valeur. C'est le plus large de deux intervalles. Celui de Wilson tient compte du petit
nombre d'observations, mais suppose les détections indépendantes. Le bootstrap par crate
(10 000 tirages de crates avec remise, graine fixe) tient compte de ce qu'elles ne le sont
pas : les faux positifs de N1 viennent par paquets d'une même crate (dépendre de `rustls` en
fait annoncer une quinzaine d'un coup). Les lots de première rencontre figés avant le
2026-12-14 n'ont gardé que leurs totaux : leur intervalle est celui de Wilson seul, donc
trop étroit.

## Première rencontre (estimation honnête)

Chaque lot tiré au hasard est mesuré **avant** toute correction du détecteur, et ce
résultat est figé (`measures/first_contact.yaml`). C'est la meilleure estimation de ce que
vaut le détecteur sur des crates inconnues. Les tableaux suivants portent sur tout le
corpus après corrections : le détecteur a été réglé sur ces crates, ils sont donc
optimistes.

| Lot | Mesuré le | Version | Crates | N1 précision | N1 rappel | N1 sans FP | N2 précision | N2 rappel | N2 sans FP |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| random-2026-12-10 | 2026-12-10 | 0.0.1 | 10 | — | — | 10 | — | — | 10 |
| stratified-2026-12-10 | 2026-12-10 | 0.0.1 | 10 | 0.11 (0.05–0.24) | 1.00 (0.57–1.00) | 6 | 0.57 (0.25–0.84) | 0.80 (0.38–0.96) | 9 |

## N1 — manifeste

Algorithmes déduits des dépendances compilées par défaut, via la base de connaissances, et
ceux de la crate elle-même quand elle figure dans la base (elle les implémente). Une crate
absente de la base qui recode un algorithme à la main n'est pas vue.

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 10 | 5 | 30 | 15 | 0 | 0.67 (0.49–0.89) | 1.00 (0.89–1.00) |
| crypto-user | 11 | 1 | 75 | 87 | 3 | 0.46 (0.34–0.54) | 0.96 (0.86–1.00) |
| false-positive-trap | 15 | 11 | 1 | 81 | 0 | 0.01 (0.00–0.07) | 1.00 (0.21–1.00) |
| no-crypto | 15 | 15 | 0 | 0 | 0 | — | — |
| **total** | 51 | 32 | 106 | 183 | 3 | 0.37 (0.23–0.50) | 0.97 (0.92–1.00) |

## N2 — code source

Algorithmes désignés par les chemins du code (importés par `use` ou écrits directement,
comme `md5::Md5::new()`), via les symboles de la base de connaissances, dans le code compilé
par une installation par défaut : fichiers atteints depuis les racines (`src/lib.rs`,
`src/main.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous une feature non
activée exclu, script de construction (`build.rs`, non livré) exclu.
Les chemins sont résolus à travers les imports et les réexports de la crate
(`pub(crate) use ring::*;` dans un module). Limites actuelles, qui expliquent l'essentiel des
erreurs : ce que la crate implémente elle-même, avec ou sans bibliothèque, n'est pas vu (faux
négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes (faux positifs).

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 10 | 10 | 15 | 0 | 15 | 1.00 (0.80–1.00) | 0.50 (0.29–0.70) |
| crypto-user | 11 | 8 | 65 | 3 | 13 | 0.96 (0.88–1.00) | 0.83 (0.74–0.96) |
| false-positive-trap | 15 | 15 | 1 | 0 | 0 | 1.00 (0.21–1.00) | 1.00 (0.21–1.00) |
| no-crypto | 15 | 15 | 0 | 0 | 0 | — | — |
| **total** | 51 | 48 | 81 | 3 | 28 | 0.96 (0.90–1.00) | 0.74 (0.61–0.85) |

## Recensement (mesuré à part)

Crates du top 2 000 où le détecteur a vu de la crypto, vérifiées à la main une par une pour
le rapport sur l'état de crates.io (étiquettes avec `census`). Celles que le corpus contenait
déjà dans la même version n'y sont pas répétées. Ces crates ne comptent dans aucun tableau
ci-dessus, et leurs chiffres se lisent autrement :

- elles sont choisies **parce que** le détecteur y a vu quelque chose. Le rappel ne porte que
  sur ces crates : la crypto des crates où il n'a rien vu n'y apparaît pas ;
- elles ne sont pas étiquetées à l'aveugle, contrairement aux lots tirés au hasard ;
- le détecteur a été corrigé grâce à elles : ces chiffres sont devenus optimistes. **Avant
  toute correction** (détecteur 0.2.0), seule mesure honnête : précision 0,40 (0,26–0,54) et
  rappel 0,97 (0,93–0,99) pour N1, 1,00 (0,96–1,00) et 0,39 (0,21–0,66) pour N2.

### N1 sur le recensement

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 23 | 14 | 132 | 34 | 1 | 0.80 (0.57–0.92) | 0.99 (0.96–1.00) |
| crypto-user | 27 | 6 | 85 | 183 | 2 | 0.32 (0.22–0.42) | 0.98 (0.92–1.00) |
| false-positive-trap | 7 | 0 | 0 | 96 | 0 | 0.00 (0.00–0.04) | — |
| no-crypto | 0 | 0 | 0 | 0 | 0 | — | — |
| **total** | 57 | 20 | 217 | 313 | 3 | 0.41 (0.27–0.55) | 0.99 (0.96–1.00) |

### N2 sur le recensement

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 23 | 23 | 15 | 0 | 118 | 1.00 (0.80–1.00) | 0.11 (0.03–0.34) |
| crypto-user | 27 | 27 | 74 | 0 | 13 | 1.00 (0.95–1.00) | 0.85 (0.76–0.92) |
| false-positive-trap | 7 | 7 | 0 | 0 | 0 | — | — |
| no-crypto | 0 | 0 | 0 | 0 | 0 | — | — |
| **total** | 57 | 57 | 89 | 0 | 131 | 1.00 (0.96–1.00) | 0.40 (0.22–0.68) |

## Crates ratées (mesurées à part)

Crates Rust du top 2 000 où le détecteur 0.2.0 n'a rien vu, alors qu'une recherche ciblée y a
trouvé de la crypto compilée par défaut (étiquettes avec `missed`, liste et méthode dans
`samples/undetected-sweep-2026-12-22.txt`). Choisies parce que ratées, elles sont parties d'un
rappel nul (0 algorithme sur 30), et la base a été complétée grâce à elles : ces chiffres ne
disent rien du rappel général, ils servent à suivre les corrections du détecteur. La liste est
un minimum, d'autres crates ont pu échapper à la recherche.

### N1 sur les crates ratées

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 10 | 10 | 21 | 0 | 0 | 1.00 (0.85–1.00) | 1.00 (0.85–1.00) |
| crypto-user | 5 | 4 | 2 | 6 | 7 | 0.25 (0.07–1.00) | 0.22 (0.00–0.80) |
| false-positive-trap | 0 | 0 | 0 | 0 | 0 | — | — |
| no-crypto | 0 | 0 | 0 | 0 | 0 | — | — |
| **total** | 15 | 14 | 23 | 6 | 7 | 0.79 (0.48–1.00) | 0.77 (0.43–1.00) |

### N2 sur les crates ratées

| Catégorie | Crates | Sans FP | VP | FP | FN | Précision (IC 95 %) | Rappel (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|---:|
| crypto-library | 10 | 10 | 0 | 0 | 21 | — | 0.00 (0.00–0.15) |
| crypto-user | 5 | 5 | 2 | 0 | 7 | 1.00 (0.34–1.00) | 0.22 (0.00–0.80) |
| false-positive-trap | 0 | 0 | 0 | 0 | 0 | — | — |
| no-crypto | 0 | 0 | 0 | 0 | 0 | — | — |
| **total** | 15 | 15 | 2 | 0 | 28 | 1.00 (0.34–1.00) | 0.07 (0.00–0.22) |
