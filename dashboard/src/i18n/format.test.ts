import { describe, expect, it } from "vitest";
import { formatCount, formatDate, formatInterval, formatPercent, LOCALES } from "./format";

// Les séparateurs viennent d'Intl, l'API de formatage du navigateur : le français sépare les
// milliers par une espace fine insécable, l'anglais par une virgule, l'allemand par un point.
// `\s` reconnaît toutes les espaces Unicode, insécables comprises.
describe("formatage selon la langue", () => {
  it("écrit l'anglais à la britannique, comme le drapeau du sélecteur", () => {
    expect(LOCALES.en).toBe("en-GB");
  });

  it("sépare les milliers à la manière de chaque langue", () => {
    expect(formatCount("fr", 2000)).toMatch(/^2\s000$/u);
    expect(formatCount("en", 2000)).toBe("2,000");
    expect(formatCount("de", 2000)).toBe("2.000");
  });

  it("écrit un ratio en pourcentage entier", () => {
    expect(formatPercent("fr", 0.3712)).toMatch(/^37\s%$/u);
    expect(formatPercent("en", 0.3712)).toBe("37%");
  });

  it("signale un ratio indéfini (division par zéro) par un tiret long", () => {
    expect(formatPercent("en", null)).toBe("—");
    expect(formatInterval("en", null)).toBe("—");
  });

  it("écrit un intervalle de confiance, bornes comprises", () => {
    // Pas d'Intl `formatRange` : sa sortie change d'une langue à l'autre (« 23% – 50% » en
    // anglais) et il remplace un intervalle réduit par l'arrondi (« ≈100 % »).
    expect(formatInterval("en", [0.2305, 0.4987])).toBe("23%–50%");
    expect(formatInterval("en", [0.9999, 1])).toBe("100%–100%");
  });

  it("écrit une date ISO en toutes lettres, sans décalage de fuseau", () => {
    // Une date seule (« 2026-12-12 ») est lue en UTC par JavaScript : affichée à l'heure
    // locale d'un fuseau à l'ouest de Greenwich, elle deviendrait la veille.
    expect(formatDate("en", "2026-12-12")).toBe("12 December 2026");
    expect(formatDate("fr", "2026-12-01")).toBe("1 décembre 2026");
    expect(formatDate("de", "2026-12-12")).toBe("12. Dezember 2026");
  });
});
