// Le « dernier passage » à afficher, extrait de status_counts.json (export de l'entrepôt,
// requête pipeline/src/pqcobs_pipeline/dashboard_queries/status_counts.sql).
import type { LevelId, StatusId } from "../i18n/fr";

/** Une ligne de status_counts.json : un statut, pour un dump, un détecteur et un niveau. */
export interface StatusCountRow {
  dump_date: string;
  detector_version: string;
  level: LevelId;
  status: StatusId;
  urgency_rank: number | null; // null pour `not-scanned`, qui n'est pas un constat
  label: string; // libellé français de la seed ; le site affiche ses propres traductions
  crate_count: number;
  population_count: number;
}

export interface LevelPass {
  level: LevelId;
  populationCount: number;
  statuses: StatusCountRow[];
}

export interface Pass {
  dumpDate: string;
  detectorVersion: string;
  levels: LevelPass[];
}

const NOT_SCANNED: StatusId = "not-scanned";

// Nombre de crates qu'un détecteur a scannées dans ces lignes (tous niveaux confondus :
// seul l'ordre entre détecteurs compte).
function scannedCount(rows: StatusCountRow[]): number {
  return rows
    .filter((row) => row.status !== NOT_SCANNED)
    .reduce((total, row) => total + row.crate_count, 0);
}

/**
 * Choisit le passage le plus récent : le dump le plus récent, et, si plusieurs détecteurs
 * l'ont scanné, celui qui en a scanné le plus de crates. L'entrepôt garde chaque
 * combinaison (dump, détecteur) à part (historique à détecteur constant) : un détecteur
 * tout neuf, dont le scan n'a couvert qu'une partie du dump, ne doit pas remplacer des
 * chiffres complets. À égalité, l'ordre des versions départage, pour un résultat stable.
 *
 * algorithm_counts.sql applique la même règle pour ne publier que ce passage : modifier les
 * deux ensemble (published.test.ts vérifie leur accord).
 */
export function selectLatestPass(rows: StatusCountRow[]): Pass | null {
  if (rows.length === 0) {
    return null;
  }
  // Les dates ISO (AAAA-MM-JJ) se comparent comme des chaînes.
  const dumpDate = rows.reduce((latest, row) => (row.dump_date > latest ? row.dump_date : latest), "");
  const ofDump = rows.filter((row) => row.dump_date === dumpDate);

  const detectors = [...new Set(ofDump.map((row) => row.detector_version))];
  const scanned = (detector: string) =>
    scannedCount(ofDump.filter((row) => row.detector_version === detector));
  const detectorVersion = detectors.reduce((best, candidate) =>
    scanned(candidate) > scanned(best) ||
    (scanned(candidate) === scanned(best) && candidate > best)
      ? candidate
      : best,
  );

  const ofPass = ofDump.filter((row) => row.detector_version === detectorVersion);
  const levels = [...new Set(ofPass.map((row) => row.level))].sort();
  return {
    dumpDate,
    detectorVersion,
    levels: levels.map((level) => {
      const statuses = ofPass
        .filter((row) => row.level === level)
        // Par urgence croissante (1 = le plus urgent) ; sans rang (`not-scanned`) à la fin.
        .sort((a, b) => (a.urgency_rank ?? Infinity) - (b.urgency_rank ?? Infinity));
      return { level, populationCount: statuses[0].population_count, statuses };
    }),
  };
}

const NO_CRYPTO: StatusId = "no-crypto-detected";

/**
 * Sépare les statuts d'un niveau en deux : ceux où de la cryptographie a été détectée (à
 * tracer), et les deux autres, réduits à leur nombre de crates. Les crates sans crypto
 * détectée sont l'immense majorité : sur un même graphique, elles écraseraient les barres
 * qui comptent. Elles restent dans le dénominateur des parts et dans le tableau.
 */
export function splitByDetection(statuses: StatusCountRow[]): {
  detected: StatusCountRow[];
  noCrypto: number;
  notScanned: number;
} {
  const countOf = (status: StatusId) =>
    statuses.find((row) => row.status === status)?.crate_count ?? 0;
  return {
    detected: statuses.filter((row) => row.status !== NO_CRYPTO && row.status !== NOT_SCANNED),
    noCrypto: countOf(NO_CRYPTO),
    notScanned: countOf(NOT_SCANNED),
  };
}
