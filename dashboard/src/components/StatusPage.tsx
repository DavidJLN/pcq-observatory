// La page « État du dernier passage » : N1 et N2 côte à côte, chacun avec sa précision, puis
// les mesures de première rencontre.
import type { CorpusMeasures, MeasureLevel } from "../data/corpusMeasures";
import { splitByDetection, type Pass } from "../data/latestPass";
import { formatCount, formatDate } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";
import { FirstContactTable } from "./FirstContactTable";
import { LevelCard } from "./LevelCard";

export function StatusPage({ pass, measures }: { pass: Pass; measures: CorpusMeasures }) {
  const { language, t } = useLanguage();

  // Échelle commune aux deux graphiques : la plus grande barre tracée, tous niveaux
  // confondus (au moins 1, pour qu'un passage sans aucune détection garde un axe).
  const maxCount = Math.max(
    1,
    ...pass.levels.flatMap((level) =>
      splitByDetection(level.statuses).detected.map((row) => row.crate_count),
    ),
  );

  return (
    <>
      <section>
        <h2>{t.latestPass.heading}</h2>
        <p>
          {t.latestPass.scope(
            formatCount(language, pass.levels[0].populationCount),
            formatDate(language, pass.dumpDate),
            pass.detectorVersion,
          )}
        </p>
        <p className="muted">{t.latestPass.reading}</p>
        <div className="cards">
          {pass.levels.map((level) => (
            <LevelCard
              key={level.level}
              pass={level}
              measure={measures.corpus[level.level.toLowerCase() as MeasureLevel]?.total}
              maxCount={maxCount}
            />
          ))}
        </div>
      </section>
      <FirstContactTable batches={measures.first_contact} />
    </>
  );
}
