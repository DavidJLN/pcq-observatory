import { describe, expect, it } from "vitest";
import { formatDuration, isActive, statusLabel, statusTone } from "./runs";

describe("statuts d'exécution", () => {
  it("dit en français où en est une exécution", () => {
    expect(statusLabel("STARTED")).toBe("En cours");
    expect(statusLabel("SUCCESS")).toBe("Réussie");
    expect(statusLabel("FAILURE")).toBe("Échouée");
    expect(statusLabel("QUEUED")).toBe("En file d'attente");
  });

  it("garde un statut inconnu tel quel (Dagster peut en ajouter)", () => {
    expect(statusLabel("SOMETHING_NEW")).toBe("SOMETHING_NEW");
  });

  it("sait quelles exécutions sont encore actives", () => {
    for (const status of ["QUEUED", "NOT_STARTED", "STARTING", "STARTED", "CANCELING"]) {
      expect(isActive(status)).toBe(true);
    }
    for (const status of ["SUCCESS", "FAILURE", "CANCELED"]) {
      expect(isActive(status)).toBe(false);
    }
  });

  it("donne à chaque statut un ton, que l'affichage double d'un libellé", () => {
    expect(statusTone("SUCCESS")).toBe("success");
    expect(statusTone("FAILURE")).toBe("failure");
    expect(statusTone("STARTED")).toBe("active");
    expect(statusTone("CANCELED")).toBe("neutral");
  });
});

describe("formatDuration", () => {
  it("écrit une durée lisible", () => {
    expect(formatDuration(42_000)).toBe("42 s");
    expect(formatDuration(185_000)).toBe("3 min 5 s");
    expect(formatDuration(3_720_000)).toBe("1 h 2 min");
  });
});
