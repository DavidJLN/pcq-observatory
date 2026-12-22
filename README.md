**Français** · [English](README-english.md) · [Deutsch](README-deutsch.md)

# pqc-observatory

> Observatoire de la préparation post-quantique de l'écosystème open source.

**Premier rapport : [État de crates.io, décembre 2026](reports/2026-12-etat-crates-io.md).
Sur les 2 000 crates les plus téléchargées, 77 contiennent de la cryptographie dans leur code
Rust, et 6 d'entre elles du post-quantique. La transition se joue surtout dans `rustls`.**

**Statut : les cinq phases prévues sont terminées.** Le pipeline scanne les 2 000 crates les
plus téléchargées, puis seulement leurs nouvelles versions à chaque rafraîchissement
hebdomadaire, et l'entrepôt historise leur statut post-quantique, dump après dump. Le détecteur
est publié sur PyPI, la GitHub Action est disponible, et le tableau de bord est en ligne en
français, anglais et allemand :
[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/). Prochaine
étape : suivre les dépendances indirectes (niveau N3), pour le prochain rapport.

La migration vers la cryptographie post-quantique commence par un **inventaire** : savoir quels
algorithmes sont utilisés, où, et lesquels seront cassés par un ordinateur quantique (RSA, ECDSA,
ECDH…). Ce projet automatise cet inventaire pour l'écosystème Rust (crates.io), en produisant pour
chaque projet un **CBOM** (Cryptographic Bill of Materials) au format standard CycloneDX, puis en
agrégeant les résultats pour suivre l'évolution de l'écosystème dans le temps.

## Contexte

### La menace quantique

La cryptographie à clé publique actuelle repose sur deux problèmes mathématiques difficiles :
factoriser de grands nombres (RSA) et calculer des logarithmes discrets (Diffie-Hellman, courbes
elliptiques : ECDSA, ECDH, Ed25519, X25519). Un ordinateur quantique suffisamment grand les
résoudrait en temps raisonnable grâce à l'**algorithme de Shor** (1994) : ces algorithmes seront
alors cassés, quelle que soit la taille de clé.

La cryptographie symétrique (AES, ChaCha20) et les fonctions de hachage (SHA-2, SHA-3) sont
moins touchées : l'**algorithme de Grover** ne fait que diviser grossièrement par deux leur
sécurité. AES-256 garde ainsi une marge confortable, AES-128 devient juste.

Un tel ordinateur n'existe pas encore, mais la menace est déjà concrète : un attaquant peut
**enregistrer aujourd'hui** des échanges chiffrés pour les **déchiffrer plus tard** (*harvest
now, decrypt later*). Toute donnée qui doit rester confidentielle plusieurs années est donc
exposée dès maintenant.

### La réponse : de nouveaux standards et une migration

Le NIST (l'organisme américain de normalisation) a publié en août 2024 les premiers standards
post-quantiques, fondés sur des problèmes que l'ordinateur quantique ne sait pas résoudre
efficacement :

- **ML-KEM** (FIPS 203, ex-Kyber) : échange de clé ;
- **ML-DSA** (FIPS 204, ex-Dilithium) et **SLH-DSA** (FIPS 205, ex-SPHINCS+) : signature.

HQC a été retenu en 2025 comme second mécanisme d'échange de clé, de conception différente.
Les autorités (NIST, ANSSI en France, Union européenne) fixent des calendriers de migration à
l'horizon 2030-2035 et recommandent souvent, pendant la transition, des schémas **hybrides**
qui combinent un algorithme classique et un algorithme post-quantique (X25519MLKEM768 dans
TLS, par exemple).

### Pourquoi c'est un enjeu de cybersécurité dès aujourd'hui

*État des lieux à décembre 2026 : les calendriers évoluent, se reporter aux
[textes cités](#textes-cités).*

- **Le calcul de Mosca.** Si des données doivent rester confidentielles pendant *x* années,
  et qu'une migration prend *y* années, alors il est déjà trop tard dès que *x + y* dépasse le
  délai *z* avant l'arrivée d'un ordinateur quantique capable de casser RSA et les courbes
  elliptiques. Personne ne connaît *z* ; mais *y* se compte en années pour une grande
  organisation, et *x* dépasse dix ans pour des données de santé, de défense ou de propriété
  intellectuelle. Le *harvest now, decrypt later* rend la question actuelle, pas future.
- **Les signatures ont aussi une longue durée de vie.** Une clé qui signe des micrologiciels,
  des mises à jour ou des certificats racines est souvent en service pendant des années.
  Une signature falsifiable demain, c'est une mise à jour malveillante acceptée comme
  authentique : la migration des signatures demande donc, elle aussi, d'être anticipée.
- **Les autorités ont fixé des échéances.** Aux États-Unis, le NIST (rapport NIST IR 8547,
  finalisé en octobre 2026) déconseille RSA et les courbes elliptiques après 2030 et les
  interdit après 2035 dans ses standards. Les agences fédérales inventorient leur cryptographie
  chaque année depuis 2023 (mémorandum OMB M-23-02) et doivent, depuis juin 2026, passer au
  post-quantique d'ici fin 2030 pour l'échange de clé de leurs systèmes les plus sensibles,
  puis en 2031 pour leurs signatures (mémorandum OMB M-26-15). Les systèmes de sécurité
  nationale relèvent, eux, des exigences de la NSA (CNSA 2.0). L'Union européenne a
  adopté en 2025 une feuille de route coordonnée : premiers pas d'ici fin 2026, systèmes à haut
  risque migrés d'ici 2030, le plus possible d'ici 2035. En France, l'ANSSI recommande une
  transition progressive, avec des schémas hybrides.
- **La cryptographie se cache dans la chaîne d'approvisionnement logicielle.** Une
  application moderne embarque des centaines de dépendances open source, et c'est souvent l'une
  d'elles, parfois indirecte, qui chiffre ou signe. Les obligations de transparence se
  renforcent : le *Cyber Resilience Act* européen impose aux fabricants de produits numériques
  de documenter leurs composants (SBOM). Un inventaire de la cryptographie open source est le
  prolongement naturel de cet effort.
- **Il faut devenir crypto-agile.** La première migration ne sera pas la dernière : de
  nouveaux standards arrivent (HQC), d'autres seront peut-être affaiblis. Savoir à tout moment
  quel algorithme est utilisé, et où, est la condition pour pouvoir en changer vite.
- **Le risque classique n'a pas disparu.** MD5 et SHA-1 sont cassés depuis longtemps, sans
  ordinateur quantique, et circulent encore. L'inventaire les fait apparaître aussi : la
  classe `classically-broken` prime sur toutes les autres, car c'est le risque le plus
  immédiat.

### Le problème : on ne migre que ce qu'on connaît

Toute migration commence par un **inventaire cryptographique** : quels algorithmes sont
utilisés, où, avec quels paramètres. Le format **CBOM** (*Cryptographic Bill of Materials*),
ajouté à CycloneDX en 2024, standardise cet inventaire. Mais le dresser à la main est long, et
la cryptographie se cache souvent dans les dépendances.

### Ce que fait ce projet

pqc-observatory automatise cet inventaire pour l'écosystème Rust, choisi parce que
crates.io publie ses métadonnées et son graphe de dépendances, et parce que Rust est très
utilisé pour l'infrastructure et la cryptographie. Pour chaque crate, le détecteur produit un
CBOM ; agrégés, ces CBOM répondent à la question : **quelle part de l'écosystème est prête
pour le post-quantique, et comment cela évolue-t-il ?**

Le risque principal d'un tel outil est le **faux positif** : annoncer de la cryptographie là où
il n'y en a pas fausse toutes les statistiques. D'où un principe : chaque détection porte son
niveau et une confiance, et la précision est mesurée et publiée sur un corpus étiqueté à la
main.

### Textes cités

- NIST, [approbation de FIPS 203, 204 et 205](https://csrc.nist.gov/news/2024/postquantum-cryptography-fips-approved) (août 2024) et
  [sélection de HQC](https://www.nist.gov/news-events/news/2025/03/nist-selects-hqc-fifth-algorithm-post-quantum-encryption) (mars 2025).
- NIST, [IR 8547, *Transition to Post-Quantum Cryptography Standards*](https://csrc.nist.gov/pubs/ir/8547/final) (version
  finale, octobre 2026).
- OMB, mémorandums [M-23-02, *Migrating to Post-Quantum Cryptography*](https://bidenwhitehouse.archives.gov/wp-content/uploads/2022/11/M-23-02-M-Memo-on-Migrating-to-Post-Quantum-Cryptography.pdf)
  (novembre 2022) et [M-26-15, *Execution of the Migration to Post-Quantum
  Cryptography*](https://www.whitehouse.gov/wp-content/uploads/2026/06/M-26-15-Execution-of-the-Migration-to-Post-Quantum-Cryptography.pdf) (juin 2026).
- NSA, [annonce de CNSA 2.0](https://www.nsa.gov/Press-Room/News-Highlights/Article/Article/3148990/nsa-releases-future-quantum-resistant-qr-algorithm-requirements-for-national-se/) (septembre 2022).
- Union européenne, [*A Coordinated Implementation Roadmap for the Transition to Post-Quantum
  Cryptography*](https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography) (juin 2025).
- ANSSI, [avis sur la migration vers la cryptographie post-quantique, suivi 2023](https://messervices.cyber.gouv.fr/guides/avis-de-lanssi-sur-la-migration-vers-la-cryptographie-post-quantique-0)
  (décembre 2023).
- Union européenne, [règlement (UE) 2024/2847, *Cyber Resilience Act*](https://eur-lex.europa.eu/eli/reg/2024/2847/oj).
- M. Mosca, [*Cybersecurity in an era with quantum computers: will we be ready?*](https://ia.cr/2015/1075)
  (2015), origine du calcul de Mosca.

## Avancement

| Phase | Contenu | État |
|---|---|---|
| 0 | Cadrage : base de connaissances, schéma CBOM, corpus de test | terminé |
| 1 | Détecteur N1 + N2 + sortie CBOM + CLI | terminé |
| 2 | Pipeline : scan de ~2 000 crates de crates.io | terminé |
| 3 | Entrepôt de données et historique | terminé |
| 4 | Tableau de bord, GitHub Action, publication PyPI | terminé |
| 5 | Premier rapport « État de crates.io » | terminé |

Ce que le détecteur sait déjà faire :

- **base de connaissances** : 51 crates, 71 algorithmes, chacun classé (`quantum-vulnerable`,
  `quantum-resistant`, `quantum-weakened`, `quantum-safe-symmetric`, `hybrid`,
  `classically-broken`) ;
- **N1, manifeste** : lit `Cargo.toml` (features par défaut, dépendances optionnelles,
  renommées, propres à une plateforme) et `Cargo.lock` (versions exactes), et en déduit les
  algorithmes possibles ; une crate présente dans la base (`ml-kem`…) implémente les siens ;
- **N2, code source** : analyse le code Rust avec tree-sitter (`use` et chemins écrits
  directement, comme `md5::Md5::new()`) et relie les symboles aux algorithmes, avec fichier
  et ligne. Comme le compilateur, il ne lit que le code d'une installation par défaut
  (modules atteints depuis `src/lib.rs`, code de test, features optionnelles `#[cfg(…)]`
  et script de construction `build.rs`, non livré, exclus ; `include!("…")` suivi) et
  résout les chemins à travers les imports et les réexports de la crate
  (`use crate::backend::signature;` quand `backend` réexporte `ring`) ;
- **CBOM** : assemble les détections en un document CycloneDX 1.7 valide et reproductible
  (même code analysé, même document, octet pour octet) ;
- **CLI** : `pqcobs scan <dossier>` écrit le CBOM d'une crate ; `pqcobs summary <cbom.json>`
  (phase 4) en tire un tableau markdown lisible, une ligne par algorithme ;
- **mesure de la précision** : sur un corpus de crates étiquetées à la main, avec les chiffres
  publiés dans [`detector/tests/corpus/RESULTS.md`](detector/tests/corpus/RESULTS.md).

Mesure actuelle sur le corpus (51 crates) : précision 0,37 et rappel 0,97 pour N1,
précision 0,96 et rappel 0,75 pour N2, avec leurs intervalles de confiance dans
[`RESULTS.md`](detector/tests/corpus/RESULTS.md). Ces chiffres sont optimistes : le
détecteur a été corrigé à partir d'une partie de ces crates. Pour une estimation honnête,
des lots sont tirés au hasard et mesurés **avant** toute correction : parmi les 2 000 crates
les plus téléchargées (10 crates sur 10 sans faux positif), et parmi celles qui dépendent
d'une crate de la base (sur 10 crates : N1, précision 0,11, intervalle 0,05–0,24 ; N2,
précision 0,57 et rappel 0,80).

En pratique, **N2 est le niveau fiable** (peu de faux positifs) ; N1 sert de filet large
(presque rien ne lui échappe, mais il annonce beaucoup trop).

### Limites connues

Choisies en connaissance de cause pour clore la phase 1 ; chacune est visible dans les
chiffres de [`RESULTS.md`](detector/tests/corpus/RESULTS.md).

- **N1 surestime par construction** : dépendre d'une crate ne veut pas dire utiliser tous ses
  algorithmes. Dépendre de `rustls` fait annoncer une quinzaine d'algorithmes, dépendre de
  `sha2` toutes les variantes de SHA-2. C'est l'essentiel des faux positifs de N1.
- **Confiance N1 non calibrée** : `1/n` (n = nombre d'algorithmes de la crate) est une
  convention, pas une probabilité mesurée.
- **N1 ignore les features des dépendances** : la base associe à une crate tous ses
  algorithmes, même ceux qu'une feature non activée retire.
- **Symboles ambigus en N2** : certains symboles désignent plusieurs algorithmes
  (`p256::PublicKey` sert à ECDSA comme à ECDH) ; le détecteur les annonce tous, confiance
  partagée.
- **Ce qu'une crate implémente elle-même échappe à N2** : N2 reconnaît les appels aux
  bibliothèques, pas le code qui les implémente (rappel de 0,50 sur les bibliothèques
  cryptographiques). Les algorithmes recodés à la main, sans bibliothèque, échappent à N1
  comme à N2.
- **Protocoles négociés à l'exécution** : pour `rustls` et `russh`, les algorithmes sont
  choisis pendant la négociation, pas nommés dans le code ; N2 ne les voit pas. `oqs` et les
  crates PQClean/libcrux n'ont pas encore de symboles.
- **Réexports par joker résolus de façon bornée** : N2 suit les réexports de la crate
  (`pub use ring::*;`) pour retrouver la crate externe derrière un chemin local. En Rust, un
  élément local (enum, struct) masque les jokers ; N2 ne connaît pas ces éléments et peut alors
  appliquer un joker en boucle (`use crate::EitherOrBoth::*;` dans itertools : le chemin
  s'allonge à chaque tour). Au premier passage sur crates.io, cela a fait tourner le scan
  sans fin sur quelques crates (cexpr, itertools, rcgen…). La résolution est désormais bornée :
  un chemin ne s'allonge pas de plus de 8 segments, et 1 000 chemins au plus sont visités.
  Une résolution abandonnée laisse un chemin local qui ne désigne rien : au pire un faux
  négatif, jamais un faux positif (aucun effet mesuré sur le corpus).
- **Couverture de la base** : 51 crates. Une crate absente n'est pas vue, ni ce qui en
  dépend. Manquent par exemple `ssh-key`, `pkcs5`, et des briques comme `curve25519-dalek` ou
  `keccak`, qui ne correspondent à aucun algorithme précis du catalogue. En décembre 2026, une
  [recherche ciblée](detector/tests/corpus/README.md#crates-ratées) dans les crates du top
  2 000 sans détection en a trouvé 15 à tort ignorées ; 12 sont détectées depuis.
- **Petits échantillons** : les lots de première rencontre comptent 10 crates chacun, d'où
  des intervalles de confiance larges (N2 : précision entre 0,25 et 0,84 sur le lot
  stratifié). Et encore, ces deux lots ont été figés avant qu'on garde le détail par crate :
  leur intervalle (Wilson) suppose les détections indépendantes, et il est donc trop étroit.
  Sur le corpus, où ce détail existe, le bootstrap par crate élargit l'intervalle de la
  précision N1 de 0,31–0,42 à 0,23–0,50.
- **Pas encore de N3** : la propagation transitive par le graphe de dépendances viendra plus
  tard.

## Organisation du dépôt

Le projet est une chaîne de traitement : le **détecteur** analyse une crate, le **pipeline**
l'applique aux crates les plus téléchargées de crates.io, l'**entrepôt** modélise les résultats,
puis le **tableau de bord** et les **rapports** les publient.

```
crates.io ──► pipeline/ ──appelle──► detector/ ──► data/ ──► warehouse/ ──► dashboard/, reports/
              (Dagster)              (pqcobs)      (brut)    (dbt+DuckDB)
```

| Dossier | Rôle | Phase | État |
|---|---|---|---|
| `detector/` | Paquet Python `pqcobs` : analyse une crate et produit son CBOM | 1 | terminé |
| `pipeline/` | Paquet Python `pqcobs_pipeline` : scan incrémental de crates.io, orchestré par Dagster | 2 | terminé |
| `warehouse/` | Modélisation des résultats (dbt + DuckDB), historique | 3 | terminé |
| `dashboard/` | Tableau de bord public (site statique, trilingue) et console locale | 4 | terminé |
| `action/` | GitHub Action : le CBOM d'une crate à chaque exécution d'un workflow | 4 | terminé |
| `reports/` | Rapports publiés (« État de crates.io »), en trois langues, et leurs chiffres | 5 | terminé |
| `data/` | Données téléchargées et produites, **ignorées par git** | — | — |

### `detector/` — le détecteur (`pqcobs`)

Bibliothèque et ligne de commande, publiée seule sur PyPI
([`pqcobs`](https://pypi.org/project/pqcobs/)). Elle ne fait que *lire* les
sources : rien n'est compilé ni exécuté.

```
detector/
├── pyproject.toml          configuration du paquet (dépendances, pytest, ruff)
├── src/pqcobs/
│   ├── knowledge/          base de connaissances
│   │   ├── crates.yaml       crates ↔ algorithmes, et symboles du code (N2)
│   │   └── algorithms.yaml   catalogue des algorithmes et leur classification
│   ├── manifest.py         N1 : lecture de Cargo.toml / Cargo.lock, algorithmes déduits
│   ├── source.py           N2 : analyse du code Rust avec tree-sitter
│   ├── cfg.py              évaluation des conditions #[cfg(…)] (code compilé ou non)
│   ├── detection.py        modèle commun : une détection (algorithme, niveau, confiance…)
│   ├── cbom.py             analyse complète d'une crate et assemblage du CBOM CycloneDX
│   ├── fetch.py            téléchargement et vérification des sources depuis crates.io
│   ├── summary.py          résumé markdown d'un CBOM
│   └── cli.py              commandes `pqcobs scan` et `pqcobs summary`
└── tests/
    ├── corpus/             crates étiquetées à la main, lots tirés au hasard, RESULTS.md et .json
    ├── fixtures/           crate de démonstration, son CBOM et son résumé attendus
    ├── schemas/            schéma officiel CycloneDX 1.7, pour valider les CBOM
    └── support/            outillage de mesure (étiquettes, scores, tirages, RESULTS.md)
```

### `pipeline/` — le scan de crates.io (`pqcobs_pipeline`)

Paquet séparé, qui dépend du détecteur : `pqcobs` reste ainsi léger, sans Dagster. Le pipeline
est un graphe de quatre *assets* Dagster :

1. **`crates_io_dump`** : télécharge le dump quotidien de crates.io (~2,5 Go) et n'en garde que
   les colonnes utiles ;
2. **`population`** : les 2 000 crates les plus téléchargées sur 90 jours, à leur version par
   défaut ; enregistre une partition de scan par crate ;
3. **`crate_scan`** : une partition par crate (`nom@version`) : sources téléchargées et
   vérifiées, analyse N1 + N2, fichiers de résultats. Chaque partition n'est faite qu'une fois
   par version du détecteur (traitement incrémental) ;
4. **`knowledge_base`** : exporte la base de connaissances du détecteur en JSON Lines, pour
   l'entrepôt (DuckDB ne lit pas le YAML).

L'entrepôt (`warehouse/`, dbt) y est branché par `dagster-dbt` : chaque modèle dbt est un
asset du même graphe, en aval des quatre premiers, et chaque test dbt un contrôle (*asset
check*) de son modèle. On suit ainsi, dans l'interface, un indicateur jusqu'au dump et aux
scans dont il vient.

Trois *sensors* le font tourner seul : l'un recalcule le dump, la population et l'export de la
base dès que le dernier dump a une semaine, le deuxième lance le scan des crates qui n'en ont
pas encore avec le détecteur courant, et le troisième reconstruit l'entrepôt une fois les scans
finis (voir « Lancer le pipeline »).

```
pipeline/
├── pyproject.toml          configuration du paquet ; [tool.dagster] pour `dagster dev`
├── dagster.yaml            configuration de l'instance Dagster, à copier dans DAGSTER_HOME
├── src/pqcobs_pipeline/
│   ├── crates_io.py        dump de crates.io : extraction, population, instantané daté
│   ├── scan.py             scan d'une crate, empreinte du détecteur, crates restant à scanner
│   ├── automation.py       décisions des sensors : rafraîchir, scanner, reconstruire ; garde-fous
│   ├── knowledge_export.py export de la base de connaissances pour l'entrepôt
│   ├── warehouse.py        fraîcheur du manifeste dbt (régénéré si le projet a changé) et des données
│   ├── pass_report.py      chiffres d'un passage hors entrepôt : durées, dépendances hors base
│   ├── report_export.py    chiffres d'un rapport : entrepôt croisé avec les crates vérifiées à la main
│   └── definitions.py      assets (dbt compris), jobs, sensors, ressources
└── tests/
    └── support/fakes.py    faux crates.io (mini-dump, archives .crate) servis en file://
```

### `warehouse/` — l'entrepôt (dbt + DuckDB)

Un projet dbt qui lit sur place les fichiers du pipeline et construit, dans une base DuckDB
(`data/warehouse.duckdb`), des tables d'analyse :

- **staging** : populations, scans, détections et base de connaissances, typés ;
- **dimensions** : dumps (l'axe du temps), crates, versions du détecteur, algorithmes ;
- **faits** : la population de chaque dump (le dénominateur, scannée ou non), les détections,
  le **statut post-quantique** de chaque crate par niveau (N1 et N2 jamais fusionnés, la
  classe la plus urgente primant, sans seuil de confiance ni verdict « prête »), et
  l'**historique** de ce statut d'un dump au suivant (entrées et sorties du top distinguées
  des vrais changements, à détecteur constant).

La qualité est vérifiée à chaque build : tests de cohérence entre sources, tests de données,
tests unitaires de chaque règle métier (éprouvés en faussant volontairement les modèles).
L'entrepôt est branché à Dagster : chaque modèle y est un asset, en aval du dump et des
scans, chaque test un contrôle, et il est reconstruit après chaque série de scans. Détails,
choix et premiers constats : [`warehouse/README.md`](warehouse/README.md).

### `dashboard/` — le tableau de bord (React + TypeScript)

Une application React + TypeScript (Vite, graphiques Observable Plot), en deux parties :

- **le tableau de bord public**, en ligne sur
  [davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/), en
  français, anglais et allemand : l'état du dernier passage (N1 et N2 côte à côte, chacun
  avec sa précision mesurée, puis les mesures de première rencontre) et les algorithmes
  détectés, par classe, avec ceux de la base qui ne le sont jamais. C'est un site statique :
  il lit des fichiers JSON exportés de l'entrepôt par des requêtes SQL versionnées, et il est
  republié à chaque push qui touche `dashboard/` ;
- **la console d'exploitation**, en local seulement : l'état du pipeline et le lancement des
  jobs manuels, par l'API GraphQL de Dagster. Elle n'est jamais publiée (Dagster n'a pas
  d'authentification), ce que la construction du site vérifie.

Limites connues, choisies pour clore la phase 4 : pas encore de page « Évolution » (trop peu
de dumps pour une courbe parlante ; reportée à un prochain rapport), ni de fiche par crate, ni de
page « Méthode » ; les chiffres publiés ne changent qu'après le commit de l'export. Détails :
[`dashboard/README.md`](dashboard/README.md).

### `data/` — les données (hors git)

Rien n'y est versionné : tout se télécharge ou se recalcule.

```
data/
├── corpus/                 sources des crates du corpus (cache de la mesure)
├── crates-io-dump/         archive du dump et tables allégées (remplacées à chaque dump)
├── populations/            un instantané par dump : AAAA-MM-JJ.jsonl
├── sources/                sources des crates scannées (cache)
├── scans/<détecteur>/<crate>@<version>/
│                           cbom.json, detections.jsonl, scan.json
├── knowledge/<détecteur>/  algorithms.jsonl : la base de connaissances de ce détecteur
├── warehouse.duckdb        l'entrepôt, reconstruit par `dbt build` (ou par Dagster)
└── dagster/                instance Dagster (DAGSTER_HOME) : historique des exécutions
```

`<détecteur>` est la version du détecteur suivie d'une empreinte de son code, de sa base
et des versions installées de ses dépendances (tree-sitter, grammaire Rust, PyYAML)
(ex. `0.0.1-8c4a5a1e9ab0`) : un détecteur modifié écrit dans un nouveau dossier, sans effacer
les résultats précédents, qui restent comparables.

## Démarrage rapide

Python 3.12 ou plus récent est requis.

macOS (zsh) : le Python livré avec le système est trop ancien, on installe 3.12 avec Homebrew.

```zsh
brew install python@3.12
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./detector[dev]"
pytest detector
```

Windows (PowerShell) :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./detector[dev]"
pytest detector
```

## Produire un CBOM

Le détecteur est publié sur PyPI : pour s'en servir sans cloner le dépôt, `pip install pqcobs`
(Python 3.12 ou plus récent) suffit. Une fois le paquet installé, depuis PyPI ou depuis le dépôt
(voir ci-dessus), la commande `pqcobs` analyse le dossier d'une crate, celui qui contient son
`Cargo.toml` :

```sh
pqcobs scan detector/tests/fixtures/demo-signer                 # CBOM sur la sortie standard
pqcobs scan chemin/vers/ma-crate -o ma-crate.cbom.json          # CBOM dans un fichier
pqcobs summary ma-crate.cbom.json                               # résumé markdown du CBOM
pqcobs --help
```

Chaque algorithme trouvé y apparaît avec sa classification post-quantique, la façon dont il a
été détecté (dépendance, code source) et une confiance entre 0 et 1.

### Dans une CI GitHub

La GitHub Action du dossier [`action/`](action/README.md) fait la même chose à chaque exécution
d'un workflow, sous Linux, macOS ou Windows : elle installe pqcobs depuis PyPI, ajoute le
résumé à la page du run et dépose le CBOM comme artefact. Elle informe sans juger : elle ne
fait jamais échouer le job à cause de ce qu'elle trouve.

```yaml
steps:
  - uses: actions/checkout@v4
  - uses: DavidJLN/pcq-observatory/action@action-v1
    with:
      path: .            # dossier de la crate, celui de son Cargo.toml
```

## Lancer le pipeline

Installer les deux paquets (venv activé, depuis la racine du dépôt) :

```sh
pip install -e ./detector -e "./pipeline[dev]"
pytest pipeline
```

Dagster garde l'historique des exécutions (quelles partitions sont faites, avec quel
détecteur) dans le dossier désigné par la variable `DAGSTER_HOME` : on le place dans `data/`.
Sans elle, Dagster utilise un dossier temporaire et oublie tout à l'arrêt.

L'instance lit sa configuration dans `DAGSTER_HOME/dagster.yaml`. Ce dossier étant hors git,
la configuration est versionnée dans `pipeline/dagster.yaml` et copiée au lancement (à refaire
après chaque modification du fichier) :
- au plus 4 exécutions en parallèle ;
- surveillance des exécutions : une exécution dont le processus a disparu (machine redémarrée,
  processus tué) est marquée en échec ou annulée après un délai, au lieu de bloquer la file.

```zsh
export DAGSTER_HOME="$PWD/data/dagster"    # chemin absolu obligatoire
mkdir -p "$DAGSTER_HOME"
cp pipeline/dagster.yaml "$DAGSTER_HOME/"
cd pipeline && dagster dev                 # interface sur http://localhost:3000
```

Sous Windows (PowerShell) :

```powershell
$env:DAGSTER_HOME = "$PWD\data\dagster"
New-Item -ItemType Directory -Force $env:DAGSTER_HOME
Copy-Item pipeline\dagster.yaml $env:DAGSTER_HOME
cd pipeline; dagster dev
```

Chaque scan est en outre limité à 60 s d'analyse (`SCAN_TIMEOUT` dans `scan.py`) : au-delà,
l'analyse est tuée et la partition échoue, visible et relançable. Une erreur de sources
(téléchargement, checksum, archive) est relancée deux fois, à 30 s d'intervalle : elle peut
venir d'un transfert raté.

### Ce qui tourne tout seul

Tant que `dagster dev` tourne, trois sensors (onglet *Automation*, actifs d'office). Aucun ne
dépend de l'heure : ils regardent si les données sont en retard, et le rattrapent dès le
lancement si la machine était éteinte. Quand un sensor ne fait rien, l'interface affiche
pourquoi.

- **`refresh_sensor`** : dès que le dernier dump a 7 jours, télécharge le nouveau (~2,5 Go) et
  recalcule la population. Ses métadonnées donnent le nombre de crates qui restent à scanner
  avec le détecteur courant (`pending`). En cas d'échec, nouvel essai le lendemain.
- **`scan_sensor`** : chaque minute, lance le scan des crates de la dernière population qui
  n'ont pas de résultat avec le détecteur courant. C'est l'incrémental : après un nouveau dump,
  les nouvelles versions ; après une modification du détecteur, toute la population, précédée
  de l'export de sa base de connaissances (job `export_knowledge_base`). Les résultats sur
  disque font foi, pas l'historique de Dagster.
- **`warehouse_sensor`** : quand les données ont changé depuis la dernière construction réussie
  et que tous les scans sont finis, reconstruit l'entrepôt (`dbt build` : modèles, historique
  et tests). Une crate dont le scan a échoué y figure comme `not-scanned`. Si les tests
  passent, le même job exporte ensuite les données du tableau de bord (asset `dashboard_data`,
  dans `dashboard/public/data/`), à relire puis commiter. Si la construction échoue, elle
  n'est pas retentée sur les mêmes données : corriger, puis lancer `build_warehouse` à la main.

Garde-fous de `scan_sensor` (`automation.py`) :
- **pas de doublon** : une crate déjà demandée pour le détecteur courant n'est pas redemandée,
  même en échec ; un échec se relance à la main, depuis la page de la partition ;
- **file bornée** : au plus 100 scans en attente ou en cours ;
- **disjoncteur** : à partir de 10 échecs sur les 20 derniers scans, le sensor se met en pause
  et l'affiche (crates.io en panne, détecteur cassé…). Il repart quand les partitions en échec
  ont été relancées à la main avec succès.

Le premier lancement se fait à la main, pour ne pas télécharger ~2,5 Go sans qu'on l'ait
demandé : lancer le job `refresh_population` dans l'interface, et les sensors prennent le relais.

## Utiliser le tableau de bord

### Consulter le site

Le tableau de bord public est en ligne, sans compte ni installation :
**[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/)**.

- **Langue** : français, anglais ou allemand, avec les drapeaux en haut à droite. Au premier
  passage, le site prend la langue du navigateur (l'anglais si ce n'est aucune des trois) ;
  un choix fait avec les drapeaux est retenu pour les visites suivantes.
- **Pages**, par les onglets sous le titre :
  - **État du dernier passage** : le nombre de crates par statut post-quantique, N1 et N2
    côte à côte, puis les mesures de première rencontre (l'estimation honnête de la
    précision du détecteur) ;
  - **Algorithmes** ([lien direct](https://davidjln.github.io/pcq-observatory/#algorithms)) :
    dans combien de crates chaque algorithme est détecté, par classe, pour le niveau choisi
    (N1 ou N2), avec la liste des algorithmes de la base jamais détectés.
- **Lire les chiffres** : le survol d'une barre donne son nombre et sa part ; « Voir les
  chiffres » ouvre le tableau complet. Chaque niveau est affiché avec sa précision mesurée :
  N1 surestime par construction, N2 est la méthode de référence. Les deux ne s'additionnent
  pas, et aucun statut n'est un verdict « prêt » ou « pas prêt ».

### La console d'exploitation (en local)

Une seconde page, qui n'existe que sur le poste où tourne le pipeline : elle montre l'état
du pipeline (dernier dump, crates restant à scanner, dernières exécutions) et lance les jobs
`refresh_population` et `build_warehouse`, après confirmation. Elle n'est jamais publiée :
Dagster n'a pas d'authentification.

```sh
cd pipeline && dagster dev          # d'abord Dagster (voir « Lancer le pipeline »)
cd dashboard && npm ci              # dans un autre terminal ; une seule fois (Node.js ≥ 26)
npm run console                     # ouvre http://localhost:5173/console.html
```

### Mettre à jour les chiffres publiés

Le site ne lit pas l'entrepôt : il lit les fichiers JSON de `dashboard/public/data/`,
commités. Pour publier un nouveau passage :

1. laisser `warehouse_sensor` lancer `build_warehouse` après les scans, ou le lancer à la
   main (depuis la console ou Dagster) : il reconstruit l'entrepôt, puis réécrit ces fichiers
   si les tests passent. Sans Dagster, après un `dbt build` :
   `python -m pqcobs_pipeline.dashboard_export` ;
2. relire le diff de `dashboard/public/data/`, puis commiter et pousser sur `main` ;
3. le workflow « Tableau de bord » (onglet *Actions*) vérifie, construit et republie le site
   en quelques minutes.

### Lancer le site en local (développement)

```sh
cd dashboard
npm ci              # une seule fois
npm run dev         # http://localhost:5173, rechargé à chaque modification
npm test            # tests
```

Détails (pages, traductions, données, publication) :
[`dashboard/README.md`](dashboard/README.md).

## Lexique

### Cryptographie

| Terme | Définition |
|---|---|
| **AEAD** | *Authenticated Encryption with Associated Data* : chiffrement qui garantit aussi l'intégrité (AES-GCM, ChaCha20-Poly1305). |
| **Algorithme de Grover** | Algorithme quantique de recherche : divise grossièrement par deux la sécurité de la cryptographie symétrique et du hachage. |
| **Algorithme de Shor** | Algorithme quantique qui factorise et calcule des logarithmes discrets efficacement : il casse RSA, DH et les courbes elliptiques. |
| **Asymétrique (à clé publique)** | Cryptographie à paire de clés publique/privée : signature, échange de clé, chiffrement (RSA, ECDSA, ML-KEM…). |
| **Échange de clé / KEM** | Mécanisme par lequel deux parties obtiennent un secret commun (ECDH, X25519, ML-KEM). Un KEM (*Key Encapsulation Mechanism*) en est la forme standardisée post-quantique. |
| **FIPS 203 / 204 / 205** | Standards post-quantiques du NIST (août 2024) : ML-KEM, ML-DSA, SLH-DSA. |
| **Hachage** | Fonction qui produit une empreinte de taille fixe (SHA-256, SHA-3). |
| **Harvest now, decrypt later** | Enregistrer aujourd'hui des données chiffrées pour les déchiffrer quand un ordinateur quantique existera. |
| **Hybride** | Combinaison d'un algorithme classique et d'un post-quantique (X25519MLKEM768) : sûr tant que l'un des deux tient. |
| **KDF** | *Key Derivation Function* : dérive des clés d'un secret ou d'un mot de passe (HKDF, PBKDF2, scrypt, Argon2). |
| **MAC** | *Message Authentication Code* : prouve l'intégrité et l'origine d'un message avec une clé partagée (HMAC, CMAC). |
| **Post-quantique (PQC)** | Cryptographie classique, exécutée sur des ordinateurs ordinaires, mais résistante aux attaques quantiques connues. |
| **Signature** | Preuve, vérifiable avec la clé publique, qu'un message vient du détenteur de la clé privée (RSA, ECDSA, Ed25519, ML-DSA). |
| **Symétrique** | Cryptographie à clé secrète partagée : chiffrement (AES, ChaCha20) et MAC. |

### Inventaire et formats

| Terme | Définition |
|---|---|
| **CBOM** | *Cryptographic Bill of Materials* : inventaire des algorithmes, clés et protocoles cryptographiques d'un logiciel. |
| **CycloneDX** | Standard OWASP de nomenclatures logicielles (SBOM) ; il décrit aussi les actifs cryptographiques (CBOM) depuis la version 1.6. |
| **purl** | *Package URL* : identifiant normalisé d'un paquet (`pkg:cargo/rsa@0.9.8`). |
| **SBOM** | *Software Bill of Materials* : liste des composants (dépendances) d'un logiciel. |

### Rust

| Terme | Définition |
|---|---|
| **Cargo.lock** | Fichier qui fige la version exacte de chaque dépendance. |
| **Cargo.toml** | Manifeste d'une crate : nom, version, dépendances, features. |
| **`#[cfg(…)]`** | Attribut de compilation conditionnelle : le code n'est compilé que si la condition (feature, plateforme, test…) est vraie. |
| **Crate** | Paquet Rust (bibliothèque ou programme). |
| **crates.io** | Registre public des crates Rust. |
| **Feature** | Option de compilation d'une crate, qui active du code ou des dépendances optionnelles. |
| **Réexport** | `pub use autre_crate::…;` : un module rend accessible sous son propre nom un élément venu d'ailleurs. |
| **`use`** | Déclaration qui importe un élément (`use rsa::pss::SigningKey;`). |

### Détection et mesure

| Terme | Définition |
|---|---|
| **Base de connaissances** | Fichiers YAML qui relient crates et symboles aux algorithmes, et classent chaque algorithme. |
| **Confiance** | Nombre entre 0 et 1 attaché à une détection : 1 si un seul algorithme est possible, 1/n s'il y en a n. |
| **Corpus étiqueté** | Crates dont les algorithmes réellement utilisés ont été relevés à la main, pour mesurer le détecteur. |
| **Faux négatif** | Algorithme utilisé mais non détecté. |
| **Faux positif** | Algorithme détecté mais non utilisé. |
| **N1 / N2 / N3** | Niveaux de détection : manifeste (dépendances), code source, propagation transitive par le graphe de dépendances. |
| **Précision** | Part des détections qui sont justes : VP / (VP + FP). |
| **Rappel** | Part des algorithmes utilisés qui sont détectés : VP / (VP + FN). |
| **Toolkit** | Bibliothèque qui fournit de nombreux algorithmes (`ring`, `openssl`) : en dépendre en dit peu sur ceux qui servent. |
| **tree-sitter** | Analyseur syntaxique qui transforme le code source en arbre, interrogeable sans compiler. |

### Données et orchestration

| Terme | Définition |
|---|---|
| **Asset** | Dans Dagster, une donnée produite par le pipeline (fichier, table, valeur), décrite par la fonction qui la calcule et les assets dont elle dépend. |
| **Asset check** | Dans Dagster, contrôle de qualité attaché à un asset et affiché à côté de lui. Ici, chaque test dbt devient le contrôle du modèle qu'il vérifie. |
| **code_version** | Dans Dagster, la version du code qui produit un asset. Ici, l'empreinte du détecteur : une partition scannée avec un autre détecteur est signalée comme périmée. |
| **Dagster** | Orchestrateur open source écrit en Python. Il décrit le pipeline comme un graphe d'*assets* plutôt que de tâches, retient ce qui a été produit, quand et à partir de quoi, et offre une interface web pour lancer et suivre les exécutions. |
| **dbt** | *data build tool* : outil qui décrit les transformations d'un entrepôt comme des requêtes SQL versionnées (un fichier par table), les exécute dans l'ordre de leurs dépendances, et les vérifie par des tests (tests de données sur les tables produites, tests unitaires sur des entrées fabriquées). |
| **Dimension** | Dans un entrepôt, table qui décrit le contexte des faits (une crate, un algorithme et sa classification, une version du détecteur, une date de dump) : c'est par elle qu'on filtre et qu'on regroupe. |
| **DuckDB** | Base de données analytique *embarquée* : une bibliothèque, sans serveur, dont la base tient dans un seul fichier. Elle stocke les données par colonne, ce qui rend rapides les agrégations sur beaucoup de lignes, et lit directement JSON Lines, CSV et Parquet. C'est l'équivalent local d'un entrepôt cloud (Snowflake, BigQuery). |
| **Dump** | Copie complète d'une base de données, publiée en fichiers. crates.io publie chaque nuit la partie publique de la sienne (un CSV par table). |
| **Entrepôt de données** | Base organisée pour l'analyse plutôt que pour les opérations courantes : les données brutes y sont nettoyées puis modélisées en faits et dimensions, et l'historique y est conservé pour suivre une évolution dans le temps. |
| **Fait** | Dans un entrepôt, table des événements ou des mesures, à un *grain* précis (une ligne = une crate dans un dump, une détection…) : c'est elle qu'on compte et qu'on agrège. |
| **Incrémental** | Traitement qui ne refait que ce qui a changé (ici : nouvelle version d'une crate, du détecteur ou de la base de connaissances), au lieu de tout recalculer. |
| **JSON Lines** | Format texte avec un objet JSON par ligne (`.jsonl`) : simple à écrire au fil de l'eau, lu directement par DuckDB. |
| **Manifeste (dbt)** | Fichier `target/manifest.json`, produit par `dbt parse` : la description compilée du projet (modèles, sources, tests et leurs dépendances). C'est lui, et non les fichiers SQL, que lit Dagster pour construire ses assets ; d'où sa régénération dès qu'il est périmé. |
| **OLAP / OLTP** | Les deux familles de bases de données. OLTP (transactionnelle, ex. PostgreSQL) : lire ou modifier quelques lignes à la fois, stockage par ligne. OLAP (analytique, ex. DuckDB) : agréger quelques colonnes sur toutes les lignes, stockage par colonne. |
| **Orchestrateur** | Outil qui enchaîne les étapes d'un pipeline de données dans le bon ordre, les planifie, relance ce qui a échoué et garde l'historique des exécutions. |
| **Partition** | Dans Dagster, une tranche d'un asset suivie séparément : ici, le scan d'une crate (`ring@0.17.14`). On peut lancer, relancer ou rattraper chaque partition seule. |
| **Ressource** | Dans Dagster, un objet fourni aux assets (URL d'un service, dossier de stockage) : on la remplace dans les tests sans toucher aux assets. |
| **Run key** | Clé attachée par un sensor à une exécution demandée : Dagster ne lance jamais deux fois une demande de même clé. |
| **Schedule** | Dans Dagster, déclenchement d'un *job* (ensemble d'assets à produire) à heure fixe, décrit par une expression cron (`0 4 * * 1` : le lundi à 04 h). Le projet n'en utilise pas : ses sensors rattrapent le retard quand la machine était éteinte. |
| **Seed** | Dans dbt, petite table de référence écrite à la main en CSV et versionnée avec le code (ici, le catalogue des statuts et leur ordre d'urgence) : une décision du projet, pas une mesure. |
| **Sensor** | Dans Dagster, fonction appelée à intervalle régulier qui regarde l'état du monde (fichiers, exécutions passées) et décide quelles exécutions demander. |
| **Staging** | Première couche d'un entrepôt : une table (ou une vue) par source brute, renommée, typée et nettoyée, sans règle métier. Les couches suivantes ne lisent jamais les données brutes directement. |

## Licence

[MIT](LICENSE). Le paquet `pqcobs` publié embarque le même texte (`detector/LICENSE`, copie
identique, vérifiée par les tests).
