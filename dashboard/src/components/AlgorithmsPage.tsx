// La page « Algorithmes » : pour le dernier passage et un niveau de détection, le nombre de
// crates où chaque algorithme est détecté, groupé par classe (déjà cassé, vulnérable au
// quantique… post-quantique). Sous chaque classe, les algorithmes de la base jamais
// détectés : l'absence d'algorithmes post-quantiques est un constat en soi.
//
// Un niveau à la fois (sélecteur), et non N1 et N2 côte à côte : N1 détecte plus de
// cinquante algorithmes, deux colonnes seraient illisibles. Le niveau affiché d'abord est N2,
// la méthode de référence (la plus précise).
import { useMemo, useState } from "react";
import { groupAlgorithms, type AlgorithmCountRow, type AlgorithmGroup } from "../data/algorithms";
import type { CorpusMeasures, MeasureLevel } from "../data/corpusMeasures";
import type { Pass } from "../data/latestPass";
import { formatCount, formatDate, formatPercent } from "../i18n/format";
import type { LevelId, Messages } from "../i18n/fr";
import { useLanguage } from "../i18n/LanguageContext";
import { BarChart } from "./BarChart";
import { PrecisionNote } from "./PrecisionNote";

const DEFAULT_LEVEL: LevelId = "N2";

interface Props {
  rows: AlgorithmCountRow[];
  pass: Pass;
  measures: CorpusMeasures;
}

// Le nom affiché : celui de la base, ou sa traduction quand il porte une précision rédigée
// en français (« RSA (chiffrement) »).
function algorithmName(t: Messages, row: AlgorithmCountRow): string {
  return t.algorithmNames[row.algorithm_id] ?? row.algorithm_name;
}

export function AlgorithmsPage({ rows, pass, measures }: Props) {
  const { language, t } = useLanguage();
  const levels = pass.levels.map((l) => l.level);
  const [level, setLevel] = useState<LevelId>(
    levels.includes(DEFAULT_LEVEL) ? DEFAULT_LEVEL : levels[0],
  );
  const groups = useMemo(() => groupAlgorithms(rows, pass, level), [rows, pass, level]);

  // Une seule échelle pour toutes les classes et les deux niveaux : passer de N2 à N1
  // allonge les barres, et c'est ce qu'on doit voir.
  const maxCount = useMemo(
    () =>
      Math.max(
        1,
        ...pass.levels.flatMap(({ level: l }) =>
          groupAlgorithms(rows, pass, l).flatMap((g) => g.detected.map((a) => a.crate_count)),
        ),
      ),
    [rows, pass],
  );
  const populationCount = pass.levels[0].populationCount;

  return (
    <section>
      <h2>{t.algorithms.heading}</h2>
      <p>
        {t.algorithms.intro(
          formatCount(language, populationCount),
          formatDate(language, pass.dumpDate),
        )}
      </p>

      <div className="segmented" role="group" aria-label={t.algorithms.levelPicker}>
        {levels.map((candidate) => (
          <button
            key={candidate}
            type="button"
            aria-pressed={candidate === level}
            onClick={() => setLevel(candidate)}
          >
            {t.levels[candidate].name}
          </button>
        ))}
      </div>
      <p className="muted">{t.levels[level].description}</p>
      <PrecisionNote
        measure={measures.corpus[level.toLowerCase() as MeasureLevel]?.total}
      />

      <div className="cards">
        {groups.map((group) => (
          <ClassificationCard
            key={group.classification}
            group={group}
            level={level}
            populationCount={populationCount}
            maxCount={maxCount}
          />
        ))}
      </div>
    </section>
  );
}

interface CardProps {
  group: AlgorithmGroup;
  level: LevelId;
  populationCount: number;
  maxCount: number;
}

function ClassificationCard({ group, level, populationCount, maxCount }: CardProps) {
  const { language, t } = useLanguage();
  const classification = t.classifications[group.classification];

  const bars = useMemo(
    () =>
      group.detected.map((row) => {
        const name = algorithmName(t, row);
        const count = formatCount(language, row.crate_count);
        const share = formatPercent(language, row.crate_count / populationCount);
        return { label: name, count: row.crate_count, tooltip: t.chart.tooltip(name, count, share) };
      }),
    [group, populationCount, language, t],
  );
  const undetected = group.undetected.map((row) => algorithmName(t, row)).join(", ");

  return (
    <article className="card">
      <h3>{classification.short}</h3>
      <p className="muted">{classification.description}</p>
      {bars.length > 0 ? (
        <BarChart
          bars={bars}
          maxCount={maxCount}
          ariaLabel={t.algorithms.chartLabel(classification.short, level)}
        />
      ) : (
        <p>{t.algorithms.none}</p>
      )}
      {undetected !== "" && <p className="muted small">{t.algorithms.undetected(undetected)}</p>}
    </article>
  );
}
