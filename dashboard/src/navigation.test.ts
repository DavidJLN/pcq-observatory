import { describe, expect, it } from "vitest";
import { hashOf, pageFromHash } from "./navigation";

// La page affichée est dans l'ancre de l'adresse (« …/#algorithms ») : un lien vers une page
// précise se partage, et le bouton Précédent du navigateur marche, sans serveur ni
// bibliothèque de routage.
describe("navigation", () => {
  it("ouvre l'état du dernier passage par défaut", () => {
    expect(pageFromHash("")).toBe("status");
    expect(pageFromHash("#")).toBe("status");
  });

  it("reconnaît la page des algorithmes", () => {
    expect(pageFromHash("#algorithms")).toBe("algorithms");
  });

  it("ignore une ancre inconnue (lien ancien ou mal recopié)", () => {
    expect(pageFromHash("#nope")).toBe("status");
  });

  it("donne l'ancre de chaque page, la page par défaut sans ancre", () => {
    expect(hashOf("status")).toBe("#");
    expect(hashOf("algorithms")).toBe("#algorithms");
    expect(pageFromHash(hashOf("algorithms"))).toBe("algorithms");
  });
});
