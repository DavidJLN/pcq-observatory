import { describe, expect, it } from "vitest";
import { selectLatestPass, splitByDetection, type StatusCountRow } from "./latestPass";

// Une ligne de status_counts.json ; seuls les champs utiles au test sont à préciser.
function row(overrides: Partial<StatusCountRow>): StatusCountRow {
  return {
    dump_date: "2026-12-12",
    detector_version: "0.0.1-aaaa",
    level: "N1",
    status: "no-crypto-detected",
    urgency_rank: 7,
    label: "…",
    crate_count: 0,
    population_count: 10,
    ...overrides,
  };
}

describe("selectLatestPass", () => {
  it("ne renvoie rien sans données", () => {
    expect(selectLatestPass([])).toBeNull();
  });

  it("garde le dump le plus récent", () => {
    const pass = selectLatestPass([
      row({ dump_date: "2026-12-11", crate_count: 4 }),
      row({ dump_date: "2026-12-12", crate_count: 9 }),
    ]);
    expect(pass?.dumpDate).toBe("2026-12-12");
    expect(pass?.levels[0].statuses[0].crate_count).toBe(9);
  });

  it("à dump égal, garde le détecteur qui a scanné le plus de crates", () => {
    // Un nouveau détecteur peut n'avoir scanné qu'une partie du dump (scan en cours) :
    // ses chiffres ne seraient pas comparables, l'ancien reste affiché.
    // L'ancien (aaaa) a scanné 9 crates sur 10, le nouveau (bbbb) 4 : l'ordre des versions,
    // qui favoriserait bbbb, ne doit pas l'emporter.
    const scan = (detector_version: string, scanned: number) => [
      row({ detector_version, crate_count: scanned }),
      row({ detector_version, status: "not-scanned", urgency_rank: null, crate_count: 10 - scanned }),
    ];
    const pass = selectLatestPass([...scan("0.0.1-aaaa", 9), ...scan("0.0.2-bbbb", 4)]);
    expect(pass?.detectorVersion).toBe("0.0.1-aaaa");
  });

  it("sépare les niveaux, N1 avant N2, avec la population de chacun", () => {
    const pass = selectLatestPass([
      row({ level: "N2", population_count: 10 }),
      row({ level: "N1", population_count: 10 }),
    ]);
    expect(pass?.levels.map((l) => l.level)).toEqual(["N1", "N2"]);
    expect(pass?.levels[0].populationCount).toBe(10);
  });

  it("range les statuts par urgence, `not-scanned` (sans rang) en dernier", () => {
    const pass = selectLatestPass([
      row({ status: "not-scanned", urgency_rank: null }),
      row({ status: "no-crypto-detected", urgency_rank: 7 }),
      row({ status: "classically-broken", urgency_rank: 1 }),
    ]);
    expect(pass?.levels[0].statuses.map((s) => s.status)).toEqual([
      "classically-broken",
      "no-crypto-detected",
      "not-scanned",
    ]);
  });
});

describe("splitByDetection", () => {
  // Les crates sans crypto détectée sont l'immense majorité (plus de 95 % du top 2 000) :
  // tracées avec les autres, elles écraseraient les barres qui intéressent.
  it("sépare les statuts où de la crypto a été détectée des deux autres", () => {
    const statuses = [
      row({ status: "classically-broken", urgency_rank: 1, crate_count: 21 }),
      row({ status: "safe-symmetric-only", urgency_rank: 6, crate_count: 11 }),
      row({ status: "no-crypto-detected", urgency_rank: 7, crate_count: 1927 }),
      row({ status: "not-scanned", urgency_rank: null, crate_count: 3 }),
    ];
    const { detected, noCrypto, notScanned } = splitByDetection(statuses);
    expect(detected.map((s) => s.status)).toEqual(["classically-broken", "safe-symmetric-only"]);
    expect(noCrypto).toBe(1927);
    expect(notScanned).toBe(3);
  });

  it("compte 0 pour un statut absent", () => {
    const { noCrypto, notScanned } = splitByDetection([row({ status: "classically-broken" })]);
    expect(noCrypto).toBe(0);
    expect(notScanned).toBe(0);
  });
});
