// Le tableau de bord public : en-tête (titre, langue, navigation entre les pages), la page
// courante, et le pied de page. Les données sont chargées une fois, ici, pour toutes les
// pages : elles parlent du même passage.
import { useMemo } from "react";
import { AlgorithmsPage } from "./components/AlgorithmsPage";
import { LanguageSwitcher } from "./components/LanguageSwitcher";
import { StatusPage } from "./components/StatusPage";
import type { AlgorithmCountRow } from "./data/algorithms";
import type { CorpusMeasures } from "./data/corpusMeasures";
import { selectLatestPass, type StatusCountRow } from "./data/latestPass";
import { useJson } from "./data/useJson";
import { useLanguage } from "./i18n/LanguageContext";
import { hashOf, PAGES, usePage, type Page } from "./navigation";

const REPOSITORY = "https://github.com/DavidJLN/pcq-observatory";

export function App() {
  const { t } = useLanguage();
  const page = usePage();
  return (
    <>
      <header className="page-header">
        <div>
          <h1>{t.title}</h1>
          <p className="muted">{t.subtitle}</p>
        </div>
        <LanguageSwitcher />
      </header>
      <Navigation current={page} />
      <main>
        <Dashboard page={page} />
      </main>
      <footer>
        <a href={REPOSITORY}>{t.footer.source}</a>
        {" · "}
        <a href={`${REPOSITORY}/blob/main/detector/tests/corpus/RESULTS.md`}>{t.footer.results}</a>
      </footer>
    </>
  );
}

// Des liens (et non des boutons) : chaque page a son adresse, qu'on peut ouvrir dans un
// nouvel onglet ou partager. aria-current signale la page courante aux lecteurs d'écran.
function Navigation({ current }: { current: Page }) {
  const { t } = useLanguage();
  return (
    <nav className="tabs" aria-label={t.pages.label}>
      {PAGES.map((page) => (
        <a key={page} href={hashOf(page)} aria-current={page === current ? "page" : undefined}>
          {t.pages[page]}
        </a>
      ))}
    </nav>
  );
}

function Dashboard({ page }: { page: Page }) {
  const { t } = useLanguage();
  const counts = useJson<StatusCountRow[]>("status_counts.json");
  const algorithms = useJson<AlgorithmCountRow[]>("algorithm_counts.json");
  const measures = useJson<CorpusMeasures>("corpus_measures.json");
  // Calculé une fois par chargement : les pages redessinent leurs graphiques quand le
  // passage change, pas à chaque rendu.
  const pass = useMemo(
    () => (counts.state === "ready" ? selectLatestPass(counts.data) : null),
    [counts],
  );

  const loads = [counts, algorithms, measures];
  if (loads.some((load) => load.state === "error")) {
    return <p role="alert">{t.loadError}</p>;
  }
  if (algorithms.state !== "ready" || measures.state !== "ready" || counts.state !== "ready") {
    return <p>{t.loading}</p>;
  }
  if (pass === null) {
    return <p>{t.noData}</p>;
  }
  return page === "algorithms" ? (
    <AlgorithmsPage rows={algorithms.data} pass={pass} measures={measures.data} />
  ) : (
    <StatusPage pass={pass} measures={measures.data} />
  );
}
