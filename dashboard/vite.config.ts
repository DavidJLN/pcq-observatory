// Configuration de Vite (serveur de développement et construction du site) et de Vitest
// (les tests), réunies dans un seul fichier : Vitest réutilise la configuration de Vite,
// donc les tests compilent le code exactement comme le site.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// L'interface de Dagster lancée par `dagster dev` (port 3000 par défaut) ; DAGSTER_URL pour
// une autre adresse.
const dagsterUrl = process.env.DAGSTER_URL ?? "http://localhost:3000";

export default defineConfig({
  plugins: [react()],
  // Chemins relatifs dans le site construit (« ./assets/… » et non « /assets/… ») : GitHub
  // Pages sert le site dans un sous-dossier (https://<compte>.github.io/<dépôt>/), où un
  // chemin absolu viserait la racine du domaine. Le relatif marche quel que soit ce
  // sous-dossier, sans y écrire le nom du dépôt. Limite : il suppose un seul fichier HTML,
  // d'où la navigation par ancre (src/navigation.ts).
  base: "./",
  // Remplacé à la compilation : l'adresse de Dagster, pour les liens de la console.
  define: { __DAGSTER_URL__: JSON.stringify(dagsterUrl) },
  server: {
    // La console d'exploitation (console.html) parle à Dagster par /dagster : le serveur de
    // développement relaie ces requêtes vers Dagster. Le navigateur ne voit qu'une adresse,
    // donc aucun réglage CORS n'est nécessaire, et ce relais n'existe qu'en local : le site
    // publié, statique, n'a pas de serveur pour relayer quoi que ce soit.
    proxy: {
      "/dagster": {
        target: dagsterUrl,
        rewrite: (path) => path.replace(/^\/dagster/, ""),
      },
    },
  },
  // La construction (`npm run build`) ne prend que index.html, le tableau de bord public :
  // console.html, la console d'exploitation, n'est jamais construite ni publiée. C'est le
  // comportement par défaut de Vite ; la CI vérifie qu'il le reste.
  test: {
    // jsdom simule un navigateur (document, localStorage, navigator) dans Node : les
    // tests de composants React en ont besoin.
    environment: "jsdom",
  },
});
