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

// La base de connaissances du détecteur : chaque algorithme y a un identifiant, un nom (en
// partie en français) et une classification. Lecture par expressions régulières, sans
// bibliothèque YAML : seuls ces trois champs simples servent ici.
interface KnownAlgorithm {
  id: string;
  name: string;
  classification: string;
}

function knowledgeBase(): KnownAlgorithm[] {
  const yaml = readFileSync(
    new URL("../../../detector/src/pqcobs/knowledge/algorithms.yaml", import.meta.url),
    "utf-8",
  );
  // Un algorithme par bloc « - id: … » ; ses champs suivent, indentés.
  return yaml
    .split(/^- id: /m)
    .slice(1)
    .map((block) => ({
      id: block.split("\n")[0].trim(),
      name: block.match(/^\s+name: (.+)$/m)?.[1].trim() ?? "",
      classification: block.match(/^\s+classification: (\S+)/m)?.[1] ?? "",
    }));
}

describe("traductions", () => {
  it("lisent bien la seed et la base (garde-fou du test lui-même)", () => {
    expect(seedStatuses()).toContain("classically-broken");
    expect(knowledgeBase()).toContainEqual({
      id: "ml-kem",
      name: "ML-KEM",
      classification: "quantum-resistant",
    });
  });

  it.each(LANGUAGES)("traduisent chaque statut du catalogue, et seulement eux (%s)", (lang) => {
    expect(Object.keys(MESSAGES[lang].statuses).sort()).toEqual(seedStatuses().sort());
  });

  it.each(LANGUAGES)("traduisent chaque classification de la base, et seulement elles (%s)", (lang) => {
    const classifications = [...new Set(knowledgeBase().map((a) => a.classification))];
    expect(Object.keys(MESSAGES[lang].classifications).sort()).toEqual(classifications.sort());
  });

  // Les noms entre parenthèses portent une précision rédigée en français (« RSA
  // (chiffrement) ») : l'anglais et l'allemand doivent en avoir leur version. Les autres
  // noms (« ML-KEM », « SHA-256 ») sont les mêmes dans toutes les langues.
  it.each(["en", "de"] as const)("traduisent chaque nom d'algorithme rédigé (%s)", (lang) => {
    const described = knowledgeBase()
      .filter((a) => a.name.includes("("))
      .map((a) => a.id);
    expect(described.length).toBeGreaterThan(0);
    expect(Object.keys(MESSAGES[lang].algorithmNames).sort()).toEqual(described.sort());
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
