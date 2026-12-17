// @vitest-environment node
// (Ce test lit un fichier du dépôt et n'a pas besoin du DOM : sous jsdom, `import.meta.url`
// serait une adresse http et non un chemin de fichier.)
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { LANGUAGES } from "./language";
import { MESSAGES } from "./messages";

// Le catalogue des statuts vit dans l'entrepôt (seed dbt `crate_statuses`), le site le
// traduit par identifiant. Ce test relie les deux : un statut ajouté à la seed sans
// traduction, ou une traduction d'un statut disparu, le fait échouer.
function seedStatuses(): string[] {
  const csv = readFileSync(
    new URL("../../../warehouse/seeds/crate_statuses.csv", import.meta.url),
    "utf-8",
  );
  // Première colonne de chaque ligne, sans l'en-tête ni la ligne vide finale.
  return csv
    .trim()
    .split("\n")
    .slice(1)
    .map((line) => line.split(",")[0]);
}

describe("traductions", () => {
  it("lit bien la seed (garde-fou du test lui-même)", () => {
    expect(seedStatuses()).toContain("classically-broken");
  });

  it.each(LANGUAGES)("traduisent chaque statut du catalogue, et seulement eux (%s)", (lang) => {
    expect(Object.keys(MESSAGES[lang].statuses).sort()).toEqual(seedStatuses().sort());
  });

  it.each(LANGUAGES)("n'ont aucun texte vide (%s)", (lang) => {
    // Le typage garantit que chaque clé existe ; il ne voit pas une chaîne vide oubliée.
    const strings = (value: unknown): string[] =>
      typeof value === "string"
        ? [value]
        : typeof value === "object" && value !== null
          ? Object.values(value).flatMap(strings)
          : [];
    for (const text of strings(MESSAGES[lang])) {
      expect(text.trim()).not.toBe("");
    }
  });
});
