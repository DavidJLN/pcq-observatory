// Les pages du tableau de bord, choisies par l'ancre de l'adresse (« …/#algorithms »).
//
// Une ancre plutôt qu'un vrai chemin (« …/algorithms ») : GitHub Pages ne sert que des
// fichiers ; un chemin sans fichier y donnerait une erreur 404 au rechargement. L'ancre,
// elle, reste dans le navigateur : le serveur ne voit que la page unique. Un lien vers une
// page se partage, et le bouton Précédent marche.
import { useEffect, useState } from "react";

export const PAGES = ["status", "algorithms"] as const;
export type Page = (typeof PAGES)[number];

const DEFAULT_PAGE: Page = "status";

function isPage(value: string): value is Page {
  return (PAGES as readonly string[]).includes(value);
}

export function pageFromHash(hash: string): Page {
  const name = hash.replace(/^#/, "");
  return isPage(name) ? name : DEFAULT_PAGE;
}

/** L'ancre d'une page ; la page par défaut n'en a pas (l'adresse nue y mène). */
export function hashOf(page: Page): string {
  return page === DEFAULT_PAGE ? "#" : `#${page}`;
}

/** La page courante, suivie quand l'ancre change (lien, bouton Précédent). */
export function usePage(): Page {
  const [page, setPage] = useState<Page>(() => pageFromHash(window.location.hash));
  useEffect(() => {
    const onChange = () => setPage(pageFromHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return page;
}
