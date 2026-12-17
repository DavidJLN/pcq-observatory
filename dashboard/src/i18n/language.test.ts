import { describe, expect, it } from "vitest";
import { DEFAULT_LANGUAGE, resolveLanguage } from "./language";

// Ordre de priorité décidé : la langue choisie par le visiteur (mémorisée), puis celle de
// son navigateur, puis l'anglais.
describe("resolveLanguage", () => {
  it("prend d'abord la langue mémorisée", () => {
    expect(resolveLanguage("de", ["fr-FR", "en"])).toBe("de");
  });

  it("ignore une langue mémorisée inconnue (valeur ancienne ou modifiée à la main)", () => {
    expect(resolveLanguage("it", ["fr-FR"])).toBe("fr");
  });

  it("prend ensuite la langue du navigateur, sans sa variante régionale", () => {
    expect(resolveLanguage(null, ["de-AT"])).toBe("de");
    expect(resolveLanguage(null, ["fr-CA"])).toBe("fr");
  });

  it("prend la première langue du navigateur qu'on sait afficher", () => {
    expect(resolveLanguage(null, ["it-IT", "es", "de-CH", "fr"])).toBe("de");
  });

  it("ne se trompe pas de casse", () => {
    expect(resolveLanguage(null, ["FR-be"])).toBe("fr");
  });

  it("revient à l'anglais sinon", () => {
    expect(DEFAULT_LANGUAGE).toBe("en");
    expect(resolveLanguage(null, ["it-IT", "ja"])).toBe("en");
    expect(resolveLanguage(null, [])).toBe("en");
  });
});
