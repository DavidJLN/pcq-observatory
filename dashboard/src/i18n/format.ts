// Formatage des nombres et des dates selon la langue, par Intl (l'API de formatage intégrée
// au navigateur) : pas de bibliothèque, et les conventions de chaque langue sont justes
// (séparateurs de milliers, espace avant « % » en français et en allemand, noms des mois).
import type { Language } from "./language";

// Une langue seule (« en ») laisse au navigateur le choix du pays. On le fixe : anglais
// britannique, comme le drapeau du sélecteur (« 12 December 2026 » et non « December 12 »).
export const LOCALES: Record<Language, string> = {
  fr: "fr-FR",
  en: "en-GB",
  de: "de-DE",
};

// Tiret long : la convention de RESULTS.md pour un ratio indéfini (division par zéro).
const UNDEFINED_RATIO = "—";

export function formatCount(language: Language, value: number): string {
  return new Intl.NumberFormat(LOCALES[language]).format(value);
}

export function formatPercent(language: Language, value: number | null): string {
  if (value === null) {
    return UNDEFINED_RATIO;
  }
  return new Intl.NumberFormat(LOCALES[language], {
    style: "percent",
    maximumFractionDigits: 0,
  }).format(value);
}

/** Un intervalle de confiance, par exemple « 23 %–50 % ». */
export function formatInterval(
  language: Language,
  interval: readonly [number, number] | null,
): string {
  if (interval === null) {
    return UNDEFINED_RATIO;
  }
  return `${formatPercent(language, interval[0])}–${formatPercent(language, interval[1])}`;
}

/** Une date ISO (« 2026-12-12 ») en toutes lettres. */
export function formatDate(language: Language, isoDate: string): string {
  // JavaScript lit une date seule comme minuit UTC : on l'affiche donc en UTC, sinon un
  // visiteur à l'ouest de Greenwich verrait la veille.
  return new Intl.DateTimeFormat(LOCALES[language], {
    dateStyle: "long",
    timeZone: "UTC",
  }).format(new Date(isoDate));
}
