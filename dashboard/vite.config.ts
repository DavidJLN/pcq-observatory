// Configuration de Vite (serveur de développement et construction du site) et de Vitest
// (les tests), réunies dans un seul fichier : Vitest réutilise la configuration de Vite,
// donc les tests compilent le code exactement comme le site.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // Chemins relatifs dans le site construit (« ./assets/… » et non « /assets/… ») : GitHub
  // Pages sert le site dans un sous-dossier (https://<compte>.github.io/<dépôt>/), où un
  // chemin absolu viserait la racine du domaine. Le relatif marche quel que soit ce
  // sous-dossier, sans y écrire le nom du dépôt. Limite : il suppose une seule page (pas de
  // routage par URL), ce qui est le cas.
  base: "./",
  test: {
    // jsdom simule un navigateur (document, localStorage, navigator) dans Node : les
    // tests de composants React en ont besoin.
    environment: "jsdom",
  },
});
