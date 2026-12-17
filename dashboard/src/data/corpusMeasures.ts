// Forme de corpus_measures.json : copie de detector/tests/corpus/RESULTS.json, produit par
// detector/tests/support/measure.py (précision et rappel de chaque niveau sur le corpus
// étiqueté à la main).

/** Une mesure : comptes bruts, puis ratios et intervalles de confiance à 95 %. */
export interface Measure {
  crates: number;
  clean_crates: number; // crates où le détecteur n'a rien inventé (aucun faux positif)
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  // null quand le ratio est indéfini (division par zéro, par exemple aucune détection).
  precision: number | null;
  precision_interval: [number, number] | null;
  recall: number | null;
  recall_interval: [number, number] | null;
}

/** Les clés de niveau du fichier sont en minuscules (`n1`), celles de l'entrepôt non (`N1`). */
export type MeasureLevel = "n1" | "n2";

export interface FirstContactBatch {
  batch: string;
  measured_on: string;
  detector_version: string;
  crates: string[];
  n1: Measure;
  n2: Measure;
}

export interface CorpusMeasures {
  first_contact: FirstContactBatch[];
  // Par niveau, puis par catégorie du corpus ; `total` réunit les catégories.
  corpus: Record<MeasureLevel, Record<string, Measure>>;
}
