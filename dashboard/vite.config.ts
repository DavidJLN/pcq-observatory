// Configuration de Vite (serveur de développement et construction du site) et de Vitest
// (les tests), réunies dans un seul fichier : Vitest réutilise la configuration de Vite,
// donc les tests compilent le code exactement comme le site.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  test: {
    // jsdom simule un navigateur (document, localStorage, navigator) dans Node : les
    // tests de composants React en ont besoin.
    environment: "jsdom",
  },
});
