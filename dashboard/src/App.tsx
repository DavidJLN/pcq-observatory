// La page du tableau de bord public. Pour l'instant une seule section, « État du dernier
// passage », suivie des mesures de première rencontre.
import { FirstContactTable } from "./components/FirstContactTable";
import { LanguageSwitcher } from "./components/LanguageSwitcher";
import { LevelCard } from "./components/LevelCard";
import type { CorpusMeasures, MeasureLevel } from "./data/corpusMeasures";
import { selectLatestPass, splitByDetection, type StatusCountRow } from "./data/latestPass";
import { useJson } from "./data/useJson";
import { formatCount, formatDate } from "./i18n/format";
import { useLanguage } from "./i18n/LanguageContext";

const REPOSITORY = "https://github.com/DavidJLN/pcq-observatory";

export function App() {
  const { t } = useLanguage();
  return (
    <>
      <header className="page-header">
        <div>
          <h1>{t.title}</h1>
          <p className="muted">{t.subtitle}</p>
        </div>
        <LanguageSwitcher />
      </header>
      <main>
        <Dashboard />
      </main>
      <footer>
        <a href={REPOSITORY}>{t.footer.source}</a>
        {" · "}
        <a href={`${REPOSITORY}/blob/main/detector/tests/corpus/RESULTS.md`}>{t.footer.results}</a>
      </footer>
    </>
  );
}

function Dashboard() {
  const { language, t } = useLanguage();
  const counts = useJson<StatusCountRow[]>("status_counts.json");
  const measures = useJson<CorpusMeasures>("corpus_measures.json");

  if (counts.state === "error" || measures.state === "error") {
    return <p role="alert">{t.loadError}</p>;
  }
  if (counts.state === "loading" || measures.state === "loading") {
    return <p>{t.loading}</p>;
  }
  const pass = selectLatestPass(counts.data);
  if (pass === null) {
    return <p>{t.noData}</p>;
  }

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
              measure={measures.data.corpus[level.level.toLowerCase() as MeasureLevel]?.total}
              maxCount={maxCount}
            />
          ))}
        </div>
      </section>
      <FirstContactTable batches={measures.data.first_contact} />
    </>
  );
}
