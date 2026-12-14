# dashboard — phase 4

Application React + TypeScript (Vite), graphiques Observable Plot, en deux constructions :

- **tableau de bord** : site statique en lecture seule, publié sur GitHub Pages, construit à
  partir de données exportées de l'entrepôt DuckDB par des requêtes versionnées ;
- **console d'exploitation** : en local seulement, à côté de `dagster dev` ; elle déclenche et
  suit le pipeline par l'API GraphQL de Dagster. Jamais publiée : la version open source de
  Dagster n'a pas d'authentification, et une console publique laisserait n'importe qui lancer
  des scans sur la machine qui l'héberge.
