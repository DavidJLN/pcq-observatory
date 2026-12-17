// Les langues du tableau de bord public. Le français fait référence (comme pour les README) :
// tout texte s'écrit d'abord dans fr.ts, puis dans en.ts et de.ts dans la même passe.
export const LANGUAGES = ["fr", "en", "de"] as const;
export type Language = (typeof LANGUAGES)[number];

// Langue d'un visiteur dont le navigateur ne demande aucune des trois : le site s'adresse à
// un public international.
export const DEFAULT_LANGUAGE: Language = "en";

function isLanguage(value: string): value is Language {
  return (LANGUAGES as readonly string[]).includes(value);
}

/**
 * Choisit la langue d'affichage : celle que le visiteur a choisie lors d'une visite
 * précédente (`stored`), sinon la première des langues de son navigateur qu'on sait
 * afficher (`preferred`, c'est-à-dire `navigator.languages`), sinon l'anglais.
 *
 * Les langues du navigateur sont des étiquettes BCP 47 (« fr-CA », « de-AT ») : seule la
 * langue, avant le tiret, nous intéresse.
 */
export function resolveLanguage(stored: string | null, preferred: readonly string[]): Language {
  if (stored !== null && isLanguage(stored)) {
    return stored;
  }
  for (const tag of preferred) {
    const language = tag.split("-")[0].toLowerCase();
    if (isLanguage(language)) {
      return language;
    }
  }
  return DEFAULT_LANGUAGE;
}
