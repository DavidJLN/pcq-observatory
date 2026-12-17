// Chargement d'un fichier de données publié (dashboard/public/data/), produit par l'export
// de l'entrepôt.
import { useEffect, useState } from "react";

export type Loaded<T> =
  | { state: "loading" }
  | { state: "error" }
  | { state: "ready"; data: T };

export function useJson<T>(file: string): Loaded<T> {
  const [loaded, setLoaded] = useState<Loaded<T>>({ state: "loading" });

  useEffect(() => {
    // Le site peut être servi dans un sous-dossier (GitHub Pages : /<dépôt>/) : BASE_URL,
    // fourni par Vite, en tient compte, là où un chemin absolu (« /data/… ») viserait la
    // racine du domaine.
    const url = `${import.meta.env.BASE_URL}data/${file}`;
    // Si le composant disparaît avant la réponse, on ne met plus son état à jour.
    let cancelled = false;
    fetch(url)
      .then((response) => {
        if (!response.ok) {
          throw new Error(`${url} : HTTP ${response.status}`);
        }
        return response.json() as Promise<T>;
      })
      .then((data) => {
        if (!cancelled) setLoaded({ state: "ready", data });
      })
      .catch((error: unknown) => {
        console.error(error);
        if (!cancelled) setLoaded({ state: "error" });
      });
    return () => {
      cancelled = true;
    };
  }, [file]);

  return loaded;
}
