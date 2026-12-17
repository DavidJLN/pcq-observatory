# dashboard — phase 4

Application React + TypeScript (Vite), graphiques Observable Plot, en deux constructions :

- **tableau de bord** : site statique en lecture seule, publié sur GitHub Pages, construit à
  partir de données exportées de l'entrepôt DuckDB par des requêtes versionnées ;
- **console d'exploitation** : en local seulement, à côté de `dagster dev` ; elle déclenche et
  suit le pipeline par l'API GraphQL de Dagster. Jamais publiée : la version open source de
  Dagster n'a pas d'authentification, et une console publique laisserait n'importe qui lancer
  des scans sur la machine qui l'héberge.

## Utilisation

Node.js ≥ 26 (version de la CI). Depuis `dashboard/` :

```sh
npm ci              # installe exactement les versions de package-lock.json
npm run dev         # serveur de développement sur http://localhost:5173 (rechargement à chaud)
npm test            # tests (Vitest)
npm run typecheck   # vérification des types, dont la complétude des traductions
npm run build       # construit le site statique dans dist/ (types vérifiés d'abord, console exclue)
npm run preview     # sert dist/ en local, pour voir le site tel qu'il sera publié
npm run console     # console d'exploitation sur http://localhost:5173/console.html (voir plus bas)
```

Pile : React 19, TypeScript, Vite (serveur et construction), Vitest + Testing Library (tests,
dans un navigateur simulé par jsdom), Observable Plot (graphiques). Pas de bibliothèque de
traduction ni de routage : les pages se choisissent par l'ancre de l'adresse
(`#algorithms`), lue par `src/navigation.ts`. Une ancre et non un chemin (`/algorithms`) :
GitHub Pages ne sert que des fichiers, un chemin sans fichier y donnerait une erreur 404 au
rechargement.

## Publication

Le tableau de bord est en ligne sur
[davidjln.github.io/pcq-observatory](https://davidjln.github.io/pcq-observatory/).

Le workflow `.github/workflows/pages.yml` le publie sur GitHub Pages à chaque push sur `main`
qui touche `dashboard/` : code, ou données exportées par le pipeline. On peut aussi le lancer
à la main (onglet Actions → « Tableau de bord » → Run workflow). Il vérifie les types, lance
les tests, construit le site, puis le publie. Aucune branche `gh-pages` : le site construit
passe par un artefact, et le dépôt ne contient que les sources.

- **Réglage du dépôt, une seule fois** : Settings → Pages → Build and deployment → Source :
  « GitHub Actions ».
- **Chemins relatifs** (`base: "./"` dans `vite.config.ts`) : GitHub Pages sert le site dans
  un sous-dossier (`/pcq-observatory/`). Le relatif y marche sans écrire le nom du dépôt
  dans la configuration ; il suppose un seul fichier HTML, d'où la navigation par ancre.
- **Pour voir le site tel qu'il sera publié** : `npm run build` puis `npm run preview`.

## Pages

- **État du dernier passage** : pour le dump le plus récent, le nombre de crates par statut,
  N1 et N2 côte à côte sur la même échelle, chacun avec sa précision et son rappel mesurés
  sur le corpus ; puis les mesures de première rencontre, lot par lot. Le graphique ne trace
  que les statuts où de la cryptographie a été détectée : les crates sans crypto détectée
  (plus de 95 %) écraseraient les autres barres. Elles sont citées au-dessus du graphique,
  restent dans le tableau et dans le dénominateur des parts.
- **Algorithmes** (`#algorithms`) : pour le dernier passage et un niveau au choix (N2 par
  défaut, la méthode de référence), le nombre de crates où chaque algorithme est détecté,
  groupé par classe (déjà cassé, vulnérable au quantique… post-quantique), avec la précision
  du niveau. Sous chaque classe, les algorithmes de la base jamais détectés : l'absence
  d'algorithmes post-quantiques est un constat en soi. Une seule échelle pour toutes les
  classes et les deux niveaux.

## Console d'exploitation (locale)

Une page à part, `console.html`, pour piloter le pipeline sans ouvrir l'interface de Dagster :

- **voir l'état** : dernière production du dump de crates.io, de la population (avec le
  nombre de crates qui restent à scanner) et de l'export du tableau de bord ; schedules et
  sensor actifs ou non ; les 15 dernières exécutions, avec leur statut et leur durée.
  L'état est relu toutes les 5 secondes ;
- **lancer les jobs manuels** `refresh_population` et `build_warehouse`, après confirmation,
  et pas pendant qu'une exécution du même job est en cours. `crate_scan_job` n'y figure
  pas : il porte sur une crate précise, c'est le sensor qui le lance.

Pour s'en servir, Dagster d'abord (voir CLAUDE.md), puis la console :

```sh
(cd pipeline && dagster dev)     # depuis la racine du dépôt, venv activé
(cd dashboard && npm run console)
```

Choix techniques :

- **API GraphQL de Dagster** (`src/console/dagster.ts`) : une requête lit tout l'état d'un
  coup, une mutation (`launchRun`) lance un job. Les erreurs prévues par Dagster (job
  introuvable, code qui ne se charge pas) arrivent dans la réponse ; elles sont rendues en
  exceptions, pour qu'aucune ne passe pour un état vide.
- **Relais par le serveur de développement** : la console appelle `/dagster/graphql`, que
  Vite relaie vers `http://localhost:3000` (`DAGSTER_URL` pour une autre adresse). Le
  navigateur ne parle qu'à une adresse, sans réglage CORS côté Dagster.
- **Jamais publiée** : `npm run build` ne construit que `index.html`, puis
  `scripts/check-public-build.mjs` vérifie que rien de la console n'est entré dans `dist/`
  (page ou code) et fait échouer la construction sinon. Ce contrôle tourne en CI et avant
  chaque publication. Sans authentification dans Dagster, une console publiée laisserait
  n'importe qui lancer des jobs.
- **En français seulement** : la console est un outil local d'exploitation ; la règle
  trilingue vaut pour le site public.

## Langues

Le site est en français, anglais (britannique) et allemand, au choix du visiteur (sélecteur
avec drapeaux en tête de page). La langue affichée est, dans l'ordre : celle que le visiteur
a choisie lors d'une visite précédente (mémorisée dans son navigateur), sinon la première
des langues de son navigateur que le site sait afficher, sinon l'anglais.

- **Les textes** sont dans `src/i18n/` : `fr.ts` fait référence, `en.ts` et `de.ts` en sont
  les traductions. Leur type est celui du français : une clé oubliée ou en trop est une
  erreur de compilation. Tout texte ajouté l'est dans les trois langues dans la même passe.
- **Les statuts** sont traduits à partir de leur identifiant (`classically-broken`…), pas du
  libellé français de la seed `crate_statuses` de l'entrepôt. Un test lit la seed : un
  statut ajouté à l'entrepôt sans traduction le fait échouer.
- **Les classes d'algorithmes** sont traduites de même, et un test les relie à la base de
  connaissances du détecteur (`detector/src/pqcobs/knowledge/algorithms.yaml`). Les noms
  d'algorithmes restent ceux de la base, sauf ceux qui portent une précision rédigée en
  français (« RSA (chiffrement) ») : l'anglais et l'allemand en ont leur version, et le même
  test exige une traduction pour chaque nom à parenthèses.
- **Les nombres et les dates** sont formatés selon la langue par Intl, l'API de formatage
  du navigateur (« 2 000 », « 2,000 », « 2.000 »).

## Limites connues

Choisies en connaissance de cause pour clore la phase 4 (périmètre minimal) :

- **Pas de page « Évolution »** : l'historique existe dans l'entrepôt
  (`fct_status_transitions`), mais avec quelques dumps à peine une courbe ne dirait rien.
  Prévue avec le premier rapport (phase 5).
- **Ni fiche par crate, ni page « Méthode »** : la méthode est décrite dans les README et
  dans `detector/tests/corpus/RESULTS.md`, vers lesquels le pied de page renvoie.
- **Publication par commit** : l'export écrit `public/data/`, qu'il faut relire puis
  commiter ; le site ne montre un nouveau passage qu'après ce commit et son push.
- **`algorithm_counts.json` grossit** à chaque dump et à chaque détecteur (tous les
  algorithmes de la base, pour chaque combinaison : environ 270 ko pour 3 dumps et 2
  détecteurs). Si besoin, n'exporter que le dernier passage, le seul que la page lit.
- **Poids du site** : environ 510 ko de JavaScript (165 ko compressés), presque tout pour
  Observable Plot et d3.
- **Console** : elle lance les deux jobs manuels et montre l'état ; pour le reste (arrêter
  une exécution, relancer un scan précis, activer ou couper un schedule), l'interface de
  Dagster.

## Données publiées (`public/data/`)

Le site ne lit jamais la base DuckDB : il lit des fichiers JSON, commités dans
`public/data/` (Vite copie tel quel le contenu de `public/` dans le site construit). En CI,
où `data/` est vide, le site se construit donc avec les derniers chiffres commités, et
chaque mise à jour des chiffres publiés se relit comme un diff.

Ces fichiers sont produits par l'export du pipeline (`pqcobs_pipeline.dashboard_export`) :

- **un fichier par requête versionnée** de `pipeline/src/pqcobs_pipeline/dashboard_queries/` :
  `<nom>.sql` donne `<nom>.json`, un tableau d'objets (la forme qu'attend Observable Plot).
  La base est ouverte en lecture seule ;
- **`corpus_measures.json`** : copie de `detector/tests/corpus/RESULTS.json`, la précision
  et le rappel de chaque niveau mesurés sur le corpus étiqueté. Un statut n'est jamais
  affiché sans la précision du niveau qui l'a produit.

| Fichier | Contenu |
|---|---|
| `status_counts.json` | nombre de crates par statut, pour chaque dump, détecteur et niveau ; chaque statut du catalogue figure, avec 0 s'il n'est pas observé |
| `algorithm_counts.json` | nombre de crates où chaque algorithme est détecté (une crate compte une fois, quel que soit le nombre de détections), pour chaque dump, détecteur et niveau ; chaque algorithme de la base du détecteur figure, avec 0 s'il n'est pas détecté |
| `corpus_measures.json` | première rencontre de chaque lot (estimation honnête), puis corpus complet par niveau et par catégorie |

Pour les régénérer :

- **avec Dagster** : le job `build_warehouse` (et le schedule `weekly_warehouse`) enchaîne
  `dbt build` et l'asset `dashboard_data`. L'export n'a lieu que si les tests dbt des
  tables qu'il lit passent : un entrepôt invalide n'atteint pas le tableau de bord ;
- **à la main**, après un `dbt build`, depuis la racine du dépôt (venv activé) :

  ```sh
  python -m pqcobs_pipeline.dashboard_export
  ```

Le dossier appartient à l'export : un `.json` dont la requête a disparu y est supprimé.
