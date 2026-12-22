# pipeline — phase 2

Orchestration Dagster du scan de crates.io : téléchargement du dump quotidien, sélection des
2 000 crates les plus téléchargées, appel du détecteur sur chacune. Traitement
**incrémental** : le scan est partitionné par crate (`nom@version`), et une partition n'est
refaite que si la version de la crate ou le détecteur (code ou base de connaissances) change.

Il tourne seul tant que `dagster dev` tourne, grâce à trois sensors : la population est
recalculée dès que le dernier dump a 7 jours, ce qui reste à scanner est lancé avec des
garde-fous (file bornée, pas de doublon, pause en cas d'échecs répétés), et l'entrepôt est
reconstruit une fois les scans finis.

Arborescence, fichiers produits et lancement : voir le [README général](../README.md)
(sections « Organisation du dépôt » et « Lancer le pipeline »).

## Premier passage (dump du 2026-12-11)

Détecteur `0.0.1-d42b62b2de08`, top 2 000 par téléchargements sur 90 jours. Chiffres bruts
d'un premier passage : ils servent à régler le pipeline et le détecteur, pas à décrire
l'écosystème (voir « Ce que le passage dit, et ne dit pas » plus bas).

### Ce qui a cassé, et ce qui a été corrigé

Une première tentative a fait redémarrer la machine. Sur quelques crates (cexpr, itertools,
rcgen…), N2 suivait sans fin des réexports par joker en cycle (`use crate::EitherOrBoth::*;`),
jusqu'à plusieurs Go de mémoire par scan, quatre scans à la fois. Trois corrections en sont
sorties :

- **détecteur** : la résolution des réexports garde la mémoire des chemins visités et est
  bornée (voir les limites connues de N2 dans le [README général](../README.md)) ;
- **scan** : l'analyse tourne dans un processus enfant, tué au-delà de 60 s (`SCAN_TIMEOUT`) ;
- **instance Dagster** : la surveillance des exécutions (`dagster.yaml`) nettoie les
  exécutions dont le processus a disparu. Au redémarrage, quatre d'entre elles étaient
  restées « en cours » : elles occupaient les quatre places, et la file ne bougeait plus.

Un échec réseau isolé (délai de connexion TLS dépassé en téléchargeant bytecount) a aussi
montré qu'aucune relance automatique n'existait : une erreur de sources est désormais
relancée deux fois, à 30 s d'intervalle.

### Résultats du passage complet

- **Exécution** : 2 000 crates sur 2 000 scannées, aucun échec, en 44 min (4 exécutions en
  parallèle). Par exécution : 1,2 s en médiane, 1,6 s au 95ᵉ centile, 19,5 s au pire
  (k8s-openapi). La limite de 60 s n'a jamais été atteinte.
- **Sous-population « crypto »** : 73 crates (3,65 %) ont au moins une détection N1, 44
  (2,2 %) au moins une détection N2 ; aucune n'a de détection N2 sans détection N1.
- **N2** voit surtout du symétrique et du hachage (SHA-256 dans 26 crates, HMAC dans 11),
  puis ECDSA (7), SHA-1 (5), MD5 (3).
- **Post-quantique** : les annonces viennent presque toutes de N1, par `rustls` (11
  crates en dépendent : reqwest, quinn, tokio-rustls…) et des crates qui
  implémentent ces algorithmes (aws-lc-rs, ml-kem, hpke). N2 ne le confirme que pour
  `rustls` lui-même.

### Ce que le passage dit, et ne dit pas

- **L'écart N1/N2 s'explique surtout par des limites connues.** Sur les 29 crates vues par
  N1 et pas par N2, 16 sont des crates de la base (`sha2`, `ring`, `rsa`…) qui implémentent
  leurs algorithmes, ce que N2 ne voit pas ; 8 dépendent de `rustls`, dont les algorithmes
  sont négociés à l'exécution. Les 5 dernières (`aws-smithy-checksums`, `proptest`, `rand`,
  `sha1-checked`, `sqlx-macros-core`) dépendent de `sha2`, `sha1`, `md-5` ou `chacha20`
  sans que N2 en voie l'usage : aucune des deux explications ne vaut pour elles, et elles
  restent à examiner (faux négatifs de N2 ou faux positifs de N1).
- **La base couvre l'essentiel.** Les dépendances crypto absentes de la base sont surtout des
  briques qui ne désignent aucun algorithme (`digest`, `cipher`, `der`, `spki`, `signature`,
  `rustls-pki-types`) : les ajouter ne ferait qu'augmenter les faux positifs de N1. Restent
  quelques candidates, comptées avec les règles de N1 (dépendances compilées par défaut) :
  `curve25519-dalek` (3 crates), `keccak` (2), `sha1_smol` (1).
- **Le scan direct trouve peu de crypto, et c'est attendu.** Le top 2 000 est surtout fait
  d'infrastructure (`syn`, `serde`…), et la crypto y entre surtout de façon *transitive*
  (reqwest → rustls). Ces pourcentages ne sont donc pas « la part de l'écosystème qui fait
  de la crypto » : il faudra la propagation transitive (N3) et des chiffres de précision
  plus solides avant d'en publier.

### Refaire ces chiffres

Chaque chiffre de cette section sort d'une commande versionnée (constats S4 à S6 de l'audit).
Les requêtes de l'entrepôt sont des analyses dbt, lancées depuis `warehouse/` ; elles prennent
par défaut ce passage (dump du 2026-12-11, détecteur `0.0.1-d42b62b2de08`), un autre se
choisit par `--vars '{dump_date: "AAAA-MM-JJ", detector_version: "…"}'`.

| Chiffres | Commande |
|---|---|
| Sous-population « crypto » | `dbt show --select first_pass_crypto_subpopulation` |
| Algorithmes vus par N2 | `dbt show --select first_pass_n2_algorithms --limit 30` |
| Crates qui dépendent de `rustls` | `dbt show --select first_pass_rustls_dependents --limit 50` |
| Écart N1/N2, crate par crate | `dbt show --select first_pass_n1_without_n2 --limit 50` |
| Durées des scans (historique Dagster) | `python -m pqcobs_pipeline.pass_report durations --dump 2026-12-11 --detector 0.0.1-d42b62b2de08` |
| Dépendances absentes de la base | `python -m pqcobs_pipeline.pass_report dependencies --dump 2026-12-11` |

Les deux dernières se lancent depuis la racine du dépôt. Les durées ne sont connues que de
l'historique de Dagster (`DAGSTER_HOME`, hors git) : les fichiers de scan n'en gardent pas,
pour rester reproductibles octet pour octet. Dire quelles dépendances absentes de la base
sont de la cryptographie reste un jugement humain : la commande les classe seulement par
nombre de crates.

## Avis de sécurité

L'enrichissement avec les avis de sécurité RustSec/OSV est reporté : il ne mesure pas la
préparation post-quantique, et sera repris si un rapport en a besoin (avis touchant la crypto
elle-même, par exemple).
