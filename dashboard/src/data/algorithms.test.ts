import { describe, expect, it } from "vitest";
import { CLASSIFICATIONS, groupAlgorithms, type AlgorithmCountRow } from "./algorithms";

function row(overrides: Partial<AlgorithmCountRow>): AlgorithmCountRow {
  return {
    dump_date: "2026-12-12",
    detector_version: "0.0.1-aaaa",
    level: "N1",
    algorithm_id: "sha-256",
    algorithm_name: "SHA-256",
    family: "SHA-2",
    primitive: "hash",
    classification: "quantum-safe-symmetric",
    crate_count: 0,
    population_count: 10,
    ...overrides,
  };
}

const PASS = { dumpDate: "2026-12-12", detectorVersion: "0.0.1-aaaa" };

describe("groupAlgorithms", () => {
  it("ne garde que le passage affiché et le niveau demandé", () => {
    const groups = groupAlgorithms(
      [
        row({ algorithm_id: "kept", crate_count: 3 }),
        row({ algorithm_id: "other-level", level: "N2", crate_count: 3 }),
        row({ algorithm_id: "other-dump", dump_date: "2026-12-11", crate_count: 3 }),
        row({ algorithm_id: "other-detector", detector_version: "0.0.2-bbbb", crate_count: 3 }),
      ],
      PASS,
      "N1",
    );
    const ids = groups.flatMap((g) => g.detected.map((a) => a.algorithm_id));
    expect(ids).toEqual(["kept"]);
  });

  it("range les classes par urgence, du déjà cassé au symétrique sûr", () => {
    expect(CLASSIFICATIONS).toEqual([
      "classically-broken",
      "quantum-vulnerable",
      "quantum-weakened",
      "hybrid",
      "quantum-resistant",
      "quantum-safe-symmetric",
    ]);
    const groups = groupAlgorithms(
      [
        row({ algorithm_id: "aes-256", classification: "quantum-safe-symmetric", crate_count: 9 }),
        row({ algorithm_id: "md5", classification: "classically-broken", crate_count: 1 }),
      ],
      PASS,
      "N1",
    );
    // Toutes les classes figurent, même vides : la page garde la même forme d'un passage à
    // l'autre.
    expect(groups.map((g) => g.classification)).toEqual(CLASSIFICATIONS);
  });

  it("sépare les algorithmes détectés, du plus fréquent au plus rare, des autres", () => {
    const [, vulnerable] = groupAlgorithms(
      [
        row({ algorithm_id: "ecdh", classification: "quantum-vulnerable", crate_count: 2 }),
        row({ algorithm_id: "dsa", classification: "quantum-vulnerable", crate_count: 0 }),
        row({ algorithm_id: "ecdsa", classification: "quantum-vulnerable", crate_count: 7 }),
      ],
      PASS,
      "N1",
    );
    expect(vulnerable.classification).toBe("quantum-vulnerable");
    expect(vulnerable.detected.map((a) => a.algorithm_id)).toEqual(["ecdsa", "ecdh"]);
    expect(vulnerable.undetected.map((a) => a.algorithm_id)).toEqual(["dsa"]);
  });
});
