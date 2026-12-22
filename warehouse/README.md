# warehouse — phase 3

Projet dbt sur DuckDB : modèles `staging` (données brutes nettoyées), puis faits et dimensions
(crates, versions, algorithmes, détections). Tests de qualité dbt et historisation pour suivre
l'évolution de l'écosystème dans le temps.

## Utilisation

```sh
pip install -r warehouse/requirements.txt   # une fois, venv activé
cd warehouse
dbt build                                   # construit les modèles et lance tous les tests
dbt test --select test_type:unit            # tests unitaires seuls (sans données), comme en CI
```

Ou depuis Dagster (`dagster dev`, voir le README général) : chaque modèle y est un asset, le
job `build_warehouse` lance `dbt build` puis, si les tests passent, l'export du tableau de
bord (voir `dashboard/README.md`), et `warehouse_sensor` le lance une fois les scans finis,
si les données ont changé. Le pipeline passe alors à dbt son dossier de données (`PQCOBS_DATA_DIR`) et sa
taille de population (variable `population_size`, vérifiée sur chaque dump).

La base est un fichier, `data/warehouse.duckdb`, recréé par `dbt build`. dbt se lance depuis
`warehouse/` : il y trouve `profiles.yml` (connexion, sans secret) et lit les données dans
`../data`, ou dans le dossier donné par `PQCOBS_DATA_DIR`.

Choix techniques :

- **dbt Core 1.12 + dbt-duckdb**, pas dbt v2 : DuckDB n'y est qu'en bêta et certaines
  fonctions de l'adaptateur Python (sources lues dans des fichiers) n'y sont pas encore ;
- **sources lues sur place** : les fichiers JSON Lines du pipeline restent la référence,
  DuckDB les lit à chaque requête (`external_location`), avec des colonnes déclarées pour que
  tout changement de format échoue bruyamment ;
- **tout en tables**, staging compris : les fichiers bruts ne sont lus qu'au `dbt build`, et
  la base est autonome. Des vues garderaient le chemin relatif des sources (`../data/…`),
  valable seulement depuis `warehouse/` : ouverte d'ailleurs (tableau de bord, notebook), la
  base aurait des vues cassées ;
- **tests unitaires sans données** : leurs entrées sont écrites en SQL typé, ils tournent en
  CI où `data/` est vide, à l'heure de Paris pour que le calcul des dates en UTC soit
  vraiment vérifié ;
- **statistiques d'usage de dbt désactivées** (`dbt_project.yml`) ;
- **dbt et Dagster dans le même venv** : dbt exige protobuf < 7, d'où la borne sur
  `grpcio-health-checking` dans `pipeline/pyproject.toml` (sans elle, `dagster dev` ne
  démarre plus).

## Modèles

```
models/
├── staging/                les fichiers bruts, renommés et typés
│   ├── _sources.yml        les sources : populations, scans, détections, algorithmes
│   ├── stg_populations     une crate par dump (jour calculé en UTC)
│   ├── stg_scans           un scan réussi par ligne
│   ├── stg_detections      une détection par ligne, détecteur lu dans le chemin du fichier
│   └── stg_algorithms      la base de connaissances de chaque détecteur
└── marts/                  tables, lues par les rapports
    ├── dim_dump            un dump par ligne (l'axe du temps)
    ├── dim_crate           toute crate passée par la population, premier et dernier dump
    ├── dim_detector        une version du détecteur (version de pqcobs, empreinte, scans)
    ├── dim_algorithm       un algorithme par détecteur, avec sa classification
    ├── fct_population      le dénominateur : (dump, détecteur, crate), scannée ou non
    ├── fct_detections      une détection par ligne, classée selon la base de son détecteur
    ├── fct_crate_status    le statut post-quantique de chaque crate, par niveau
    └── fct_status_transitions  l'historique : le statut d'un dump au suivant
seeds/crate_statuses.csv    catalogue des statuts : code, ordre d'urgence, libellé
macros/tests/in_range.sql   test générique : valeur dans un intervalle
tests/                      tests singuliers : cohérence entre sources
analyses/                   requêtes versionnées qui refont les chiffres publiés (`dbt show`)
```

Les tests de cohérence entre sources (`tests/`) vérifient que :

- chaque scan annonce autant de détections que son fichier en contient ;
- chaque détection désigne un algorithme de la base de son détecteur, avec la même
  classification ;
- tout détecteur qui a produit des scans a exporté sa base (`scan_sensor` le demande pour un
  nouveau détecteur ; si l'export a échoué, matérialiser l'asset `knowledge_base` dans
  Dagster) ;
- un scan porte la somme de contrôle que crates.io publie pour sa version (l'archive
  analysée est bien celle qui est comptée) ;
- chaque statut d'un dump se retrouve une fois et une seule dans les transitions vers le
  dump suivant et depuis le précédent (ni entrée ni sortie perdue, rien de dupliqué).

Chacun a été vérifié sur une copie volontairement corrompue des données (le dernier, sur un
modèle volontairement faussé par une jointure interne) : il échoue bien, et
`dbt build` saute alors les modèles qui en dépendent, si bien que des faits faux ne sont
jamais construits.

### Les faits, et deux choix qui protègent les chiffres

- **`fct_population` croise la population et les détecteurs** : grain (dump, détecteur,
  crate). Une part se calcule ainsi à détecteur constant, et une crate non scannée par ce
  détecteur reste au dénominateur (`is_scanned` faux) au lieu de disparaître. Un scan se
  rattache par la version : une nouvelle version n'hérite pas du scan de la précédente.
- **`fct_detections` garde tout** : aucun seuil de confiance, et une jointure *externe* sur
  la base de connaissances. Un algorithme absent de la base laisse une classification nulle,
  que `not_null` signale, au lieu d'une ligne perdue par une jointure interne.

### Le statut d'une crate (`fct_crate_status`)

Une ligne par dump, détecteur, crate et niveau (N1, N2). Le statut est le premier cas vrai,
dans l'ordre d'urgence de la seed `crate_statuses` :

| Rang | Statut | Ce qui a été détecté (à ce niveau) |
|---|---|---|
| 1 | `classically-broken` | un algorithme déjà cassé (MD5, SHA-1, 3DES…) |
| 2 | `vulnerable-without-pq` | de l'asymétrique vulnérable, sans post-quantique ni hybride |
| 3 | `vulnerable-with-pq` | de l'asymétrique vulnérable, avec du post-quantique ou de l'hybride |
| 4 | `weakened-symmetric` | du symétrique ou du hachage affaibli par Grover (AES-128…) |
| 5 | `pq-without-vulnerable` | du post-quantique ou de l'hybride, sans asymétrique vulnérable |
| 6 | `safe-symmetric-only` | seulement du symétrique ou du hachage à marge suffisante |
| 7 | `no-crypto-detected` | rien |
| — | `not-scanned` | pas de scan de cette version par ce détecteur : aucun constat |

- **L'affaibli (4) passe avant le post-quantique (5)** : un risque, même modéré, prime sur
  une bonne nouvelle ; une crate qui a ML-KEM et AES-128 est rangée en 4.
- **Rien n'est perdu** : pour chaque classe, la plus forte confiance détectée reste en
  colonne (`*_max_confidence`, nulle si la classe est absente). Un statut N1 qui repose sur
  une confiance de 0,03 (rustls : 3DES hérité d'aws-lc-rs) le montre, au lieu d'être masqué
  par un seuil ou présenté comme certain.
- **Pas de `else`** : une classe que la règle ne connaît pas laisse le statut nul, et le
  build échoue, au lieu de ranger la crate en silence dans « aucune cryptographie ».
- **Les tests unitaires ont été éprouvés par mutation** : neuf altérations de la règle
  (ordre inversé, seuil caché, niveaux fusionnés, rattachement sans la version ou sans le
  détecteur, hybride oublié…) font chacune échouer au moins un test. Deux mutations ont
  d'abord survécu ; elles ont conduit à retirer du code redondant et à combler un trou
  dans un test.

Ces statuts décrivent des détections, pas l'écosystème : avant d'en publier une part, il
faut la précision mesurée de chaque niveau (N1 surestime par construction).

### L'historique (`fct_status_transitions`)

Une ligne par paire de dumps consécutifs, détecteur, crate et niveau. Toutes les lignes sont
gardées, même sans changement : elles sont le dénominateur d'une part. `change_kind` sépare
trois questions qu'une simple comparaison de statuts confondrait :

| `change_kind` | Sens |
|---|---|
| `entered`, `exited` | la crate entre dans la population suivie ou en sort : un mouvement du top, pas un changement de statut |
| `not-comparable` | présente aux deux dumps, mais un côté n'est pas scanné : pas de constat à comparer |
| `changed`, `unchanged` | les deux côtés sont scannés, et le statut change ou non |

- **À détecteur constant** : la jointure porte le détecteur, un statut ne se compare qu'à
  celui du même détecteur. Un nouveau détecteur n'a donc que des transitions
  `not-comparable` tant qu'il n'a pas rescanné le dump précédent.
- **Dumps consécutifs seulement** : une crate absente d'un dump intermédiaire donne une
  sortie puis une entrée, jamais une comparaison qui sauterait ce dump et cacherait son absence.
- **`is_version_changed`** dit si une nouvelle version a été publiée entre les deux dumps :
  à détecteur constant, c'est elle qui explique un changement de statut.
- Les tests unitaires (un cas par `change_kind`, dumps non consécutifs, détecteurs et
  niveaux séparés) ont été éprouvés par mutation : comparer un côté non scanné, oublier le
  détecteur dans la jointure, ou passer en jointure interne font chacun échouer au moins un
  test.

**Premier constat, du 11 au 12 décembre 2026** (détecteur `0.0.1-d42b62b2de08`, par
niveau) : 1 998 crates présentes aux deux dumps, toutes de statut inchangé (dont 27 en
nouvelle version), 2 entrées (`egui_glow`, `unicode-id`) et 2 sorties (`fuzzy-matcher`,
`gloo-utils`). Une journée ne fait pas une tendance : la série prend son sens au fil des
rafraîchissements hebdomadaires. Pour refaire ce bilan (analyse dbt versionnée) :
`dbt show --select status_transitions_summary`, ou un autre dump avec
`--vars '{to_dump_date: "AAAA-MM-JJ", detector_version: "…"}'`.

## Cadrage

### Sources

Les sorties brutes du pipeline (phase 2), lues directement par DuckDB, sans import :

- `data/populations/<jour>.jsonl` : la population de chaque dump (rang, crate, version) ;
- `data/scans/<détecteur>/<crate@version>/scan.json` et `detections.jsonl` : les scans réussis
  et leurs détections ;
- la base de connaissances, exportée en JSON Lines par le pipeline (DuckDB ne lit pas le YAML),
  versionnée comme le détecteur par son empreinte.

### Modèle

- **staging** : une table par source, typée et nettoyée, sans règle métier ;
- **dimensions** : crates, algorithmes (classification), versions du détecteur, dumps ;
- **faits** : `fct_population` (une ligne par crate et par dump : le dénominateur, avec la
  présence ou non d'un scan), `fct_detections` (une ligne par détection), puis le statut de
  chaque crate par dump et par niveau.

### Historique

Les instantanés de population sont datés et jamais réécrits : l'historique est un **fait
d'instantanés périodiques** (une ligne par crate et par dump), pas un `dbt snapshot` (qui sert
quand la source est écrasée).

**Comparabilité à détecteur constant** : chaque fait garde la version du détecteur qui l'a
produit, et une série publiée ne compare que des mesures du même détecteur. Un changement de
détecteur demande de rescanner l'historique plutôt que de mélanger, dans une même courbe,
l'évolution de l'écosystème et celle de l'outil.

### Statut d'une crate : la qualité avant le verdict

Le faux positif est le risque principal du projet ; le faux négatif sur un algorithme cassé
est un risque de sécurité. Le statut est donc construit pour ne rien masquer et ne rien
affirmer au-delà de ce que le détecteur mesure :

- **aucune perte d'information** : les faits gardent toutes les détections, avec leur niveau
  et leur confiance, sans filtrage ;
- **un statut par niveau, jamais fusionné** : N1 (dépendances, « exposition ») et N2 (code
  source, « usage ») ont des précisions mesurées différentes ; les additionner rendrait le
  chiffre ininterprétable ;
- **pas de seuil de confiance arbitraire** : un seuil masquerait des algorithmes cassés
  (3DES hérité de `aws-lc-rs` par `rustls`, confiance 0,03). Il ne sera fixé que s'il est
  calibré sur le corpus étiqueté, au moment d'un rapport ;
- **des libellés descriptifs, pas de verdict** : « vulnérable sans alternative PQ détectée »,
  « PQ ou hybride détecté », « aucune crypto détectée » — jamais « prête » ni « sans crypto »,
  qu'un détecteur ne peut pas garantir ;
- **la classe la plus urgente prime** : `classically-broken`, puis `quantum-vulnerable` sans
  post-quantique, puis avec, etc. ; cette règle est couverte par des tests unitaires dbt,
  cas limites compris.

### Orchestration

dbt d'abord autonome (`dbt build`), branché à Dagster (`dagster-dbt`) au dernier pas, pour une
traçabilité de bout en bout, du dump de crates.io à l'indicateur. Ce qu'il a fallu régler :

- **les sources désignent leur producteur** : `meta.dagster.asset_key` relie chaque source
  dbt à l'asset du pipeline qui écrit ses fichiers (`population`, `crate_scan`,
  `knowledge_base`). Scans et détections venant tous deux de `crate_scan`, le traducteur
  autorise deux sources à partager une clé (les modèles gardent chacun la leur) ;
- **chaque test singulier désigne son modèle** (`meta.dagster.ref`) : un test qui lit
  plusieurs modèles ne serait sinon qu'une observation, et son échec ne se verrait pas à
  côté du modèle qu'il protège. Sur les données réelles : 118 contrôles, tous rattachés
  (un par test de données : `dbt ls --resource-type test`) ;
- **le manifeste suit le dépôt** : `dagster-dbt` lit `target/manifest.json`, pas les
  fichiers. Il est régénéré (`dbt parse`) au chargement des définitions s'il manque ou s'il
  est plus ancien qu'un fichier du projet ; sinon, un test renommé fait échouer l'exécution
  et un modèle ajouté manque au graphe (vécu pendant ce pas) ;
- **une seule source pour la taille de la population** : le pipeline passe sa constante
  `POPULATION_SIZE` à dbt (`--vars`), que le test de `dim_dump` vérifie ;
- **un test de bout en bout** (`pipeline/tests/test_warehouse.py`) va d'un faux dump à
  `fct_crate_status` dans un dossier temporaire, et vérifie qu'un dump tronqué fait échouer
  le build.

### Pas prévus

| Pas | Contenu |
|---|---|
| 3.1 | Squelette dbt-duckdb, sources déclarées, un premier modèle de staging testé |
| 3.2 | Export de la base de connaissances, staging et dimensions |
| 3.3 | `fct_population` et `fct_detections`, tests de données et tests unitaires |
| 3.4 | Statut des crates par niveau, selon les règles ci-dessus |
| 3.5 | Historique sur deux dumps réels (11 et 12 décembre 2026) |
| 3.6 | Intégration Dagster (`dagster-dbt`) et documentation |
