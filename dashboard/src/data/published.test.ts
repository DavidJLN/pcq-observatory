// Les fichiers publiés s'accordent entre eux : l'export ne garde, pour les algorithmes, que le
// dernier passage, choisi en SQL (algorithm_counts.sql) ; la page le choisit en TypeScript
// d'après les statuts (latestPass.ts). Si les deux règles divergeaient, la page
// « Algorithmes » serait vide sans qu'aucun autre test ne le voie.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { groupAlgorithms, type AlgorithmCountRow } from "./algorithms";
import { selectLatestPass, type StatusCountRow } from "./latestPass";

// Les tests se lancent depuis dashboard/.
function readPublished<T>(name: string): T {
  return JSON.parse(readFileSync(`public/data/${name}`, "utf-8")) as T;
}

describe("données publiées", () => {
  const pass = selectLatestPass(readPublished<StatusCountRow[]>("status_counts.json"));
  const algorithms = readPublished<AlgorithmCountRow[]>("algorithm_counts.json");

  it("les algorithmes publiés sont ceux du passage affiché, et d'aucun autre", () => {
    const passes = new Set(algorithms.map((row) => `${row.dump_date} ${row.detector_version}`));
    expect([...passes]).toEqual([`${pass?.dumpDate} ${pass?.detectorVersion}`]);
  });

  it.each(["N1", "N2"] as const)("la page « Algorithmes » n'est pas vide en %s", (level) => {
    const groups = groupAlgorithms(algorithms, pass!, level);
    expect(groups.some((group) => group.detected.length > 0)).toBe(true);
  });
});
