// Les algorithmes détectés au dernier passage, extraits de algorithm_counts.json (export de
// l'entrepôt, requête pipeline/src/pqcobs_pipeline/dashboard_queries/algorithm_counts.sql).
import type { ClassificationId, LevelId } from "../i18n/fr";
import type { Pass } from "./latestPass";

/** Une ligne de algorithm_counts.json : un algorithme, pour un dump, un détecteur et un niveau. */
export interface AlgorithmCountRow {
  dump_date: string;
  detector_version: string;
  level: LevelId;
  algorithm_id: string;
  algorithm_name: string; // nom de la base de connaissances, parfois rédigé en français
  family: string;
  primitive: string;
  classification: ClassificationId;
  crate_count: number; // crates où l'algorithme est détecté (0 s'il ne l'est pas)
  population_count: number;
}

// Les classes de la base de connaissances, par urgence (même logique que l'ordre des
// statuts) : le déjà cassé d'abord, le symétrique à marge suffisante en dernier. L'hybride
// et le post-quantique, les bonnes nouvelles, viennent après les risques.
export const CLASSIFICATIONS: readonly ClassificationId[] = [
  "classically-broken",
  "quantum-vulnerable",
  "quantum-weakened",
  "hybrid",
  "quantum-resistant",
  "quantum-safe-symmetric",
];

export interface AlgorithmGroup {
  classification: ClassificationId;
  detected: AlgorithmCountRow[]; // du plus fréquent au plus rare
  undetected: AlgorithmCountRow[]; // dans la base, mais détectés dans aucune crate
}

/**
 * Les algorithmes d'un niveau du passage affiché, groupés par classe. Toutes les classes
 * figurent, même vides : la page garde la même forme d'un passage à l'autre.
 */
export function groupAlgorithms(
  rows: AlgorithmCountRow[],
  pass: Pick<Pass, "dumpDate" | "detectorVersion">,
  level: LevelId,
): AlgorithmGroup[] {
  const ofLevel = rows.filter(
    (row) =>
      row.dump_date === pass.dumpDate &&
      row.detector_version === pass.detectorVersion &&
      row.level === level,
  );
  return CLASSIFICATIONS.map((classification) => {
    const ofClass = ofLevel.filter((row) => row.classification === classification);
    return {
      classification,
      detected: ofClass
        .filter((row) => row.crate_count > 0)
        .sort(
          (a, b) => b.crate_count - a.crate_count || a.algorithm_id.localeCompare(b.algorithm_id),
        ),
      undetected: ofClass.filter((row) => row.crate_count === 0),
    };
  });
}
