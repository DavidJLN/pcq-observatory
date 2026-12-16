# dashboard — phase 4

Application React + TypeScript (Vite), graphiques Observable Plot, en deux constructions :

- **tableau de bord** : site statique en lecture seule, publié sur GitHub Pages, construit à
  partir de données exportées de l'entrepôt DuckDB par des requêtes versionnées ;
- **console d'exploitation** : en local seulement, à côté de `dagster dev` ; elle déclenche et
  suit le pipeline par l'API GraphQL de Dagster. Jamais publiée : la version open source de
  Dagster n'a pas d'authentification, et une console publique laisserait n'importe qui lancer
  des scans sur la machine qui l'héberge.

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
