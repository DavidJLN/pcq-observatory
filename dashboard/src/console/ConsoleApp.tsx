// La console d'exploitation : l'état du pipeline Dagster, et le lancement des jobs manuels.
//
// Locale seulement : elle ne fonctionne que servie par `npm run console` (le serveur de
// développement relaie /dagster vers Dagster), et n'entre jamais dans le site publié. La
// version open source de Dagster n'a pas d'authentification : publiée, une console laisserait
// n'importe qui lancer des jobs sur la machine qui l'héberge.
import { useCallback, useEffect, useState } from "react";
import { fetchOverview, LAUNCHABLE_JOBS, launchJob, type Overview, type Post } from "./dagster";
import { formatDuration, isActive, statusLabel, statusTone } from "./runs";

// Adresse de l'interface de Dagster, pour les liens vers ses pages (vite.config.ts).
const DAGSTER_URL = typeof __DAGSTER_URL__ === "undefined" ? "http://localhost:3000" : __DAGSTER_URL__;

// L'état est relu toutes les 5 secondes : assez pour suivre une exécution, sans charger
// Dagster.
const POLL_MS = 5000;

const JOB_DESCRIPTIONS: Record<string, string> = {
  refresh_population:
    "Télécharge le dump de crates.io (plusieurs Go), recalcule la population du top 2 000 et ouvre une partition de scan par nouvelle version ; le sensor lance ensuite les scans.",
  build_warehouse:
    "Reconstruit l'entrepôt (dbt build, tests compris), puis exporte les données du tableau de bord dans dashboard/public/data/ (à relire et commiter).",
};

const ASSET_LABELS: Record<string, string> = {
  crates_io_dump: "Dump de crates.io",
  population: "Population (top 2 000)",
  dashboard_data: "Export du tableau de bord",
};

const dateTime = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" });
const formatTime = (ms: number | null) => (ms === null ? "—" : dateTime.format(ms));

export function ConsoleApp({ post }: { post: Post }) {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setOverview(await fetchOverview(post));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [post]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const launch = async (job: string) => {
    if (overview === null) return;
    // Un job lourd (refresh_population télécharge plusieurs Go) ne part pas sur un clic égaré.
    if (!window.confirm(`Lancer ${job} ?\n\n${JOB_DESCRIPTIONS[job] ?? ""}`)) return;
    try {
      const runId = await launchJob(post, overview.repository, job);
      setNotice(`${job} lancé : exécution ${runId}.`);
      await refresh();
    } catch (caught) {
      setNotice(`${job} n'a pas pu être lancé : ${caught instanceof Error ? caught.message : caught}`);
    }
  };

  return (
    <>
      <header className="page-header">
        <div>
          <h1>Console d'exploitation</h1>
          <p className="muted">
            Locale seulement : pilote le Dagster de ce poste. Pour tout le reste :{" "}
            <a href={DAGSTER_URL}>l'interface de Dagster</a>.
          </p>
        </div>
      </header>

      {error !== null && (
        <p role="alert" className="alert">
          Dagster ne répond pas. Lance <code>dagster dev</code> depuis <code>pipeline/</code>{" "}
          (voir CLAUDE.md), la console se reconnecte d'elle-même. Détail : {error}
        </p>
      )}
      {notice !== null && <p className="notice">{notice}</p>}

      {overview !== null && (
        <main>
          <Jobs overview={overview} onLaunch={launch} />
          <Assets overview={overview} />
          <Automations overview={overview} />
          <Runs overview={overview} />
        </main>
      )}
    </>
  );
}

function Jobs({ overview, onLaunch }: { overview: Overview; onLaunch: (job: string) => void }) {
  const jobs = LAUNCHABLE_JOBS.filter((job) => overview.jobs.includes(job));
  return (
    <section>
      <h2>Lancer un job</h2>
      <div className="cards">
        {jobs.map((job) => {
          // Pas deux exécutions du même job en même temps : la seconde attendrait la
          // première, ou écrirait les mêmes fichiers.
          const running = overview.runs.some((run) => run.jobName === job && isActive(run.status));
          return (
            <article key={job} className="card">
              <h3>
                <code>{job}</code>
              </h3>
              <p className="muted">{JOB_DESCRIPTIONS[job]}</p>
              <button type="button" className="primary" disabled={running} onClick={() => onLaunch(job)}>
                {running ? `${job} en cours…` : `Lancer ${job}`}
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
}

function Assets({ overview }: { overview: Overview }) {
  return (
    <section>
      <h2>État des données</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Donnée</th>
            <th scope="col">Dernière production</th>
            <th scope="col">Détail</th>
          </tr>
        </thead>
        <tbody>
          {overview.assets.map((asset) => (
            <tr key={asset.key}>
              <td>{ASSET_LABELS[asset.key] ?? asset.key}</td>
              <td>{formatTime(asset.materializedAt)}</td>
              <td>{assetDetail(asset.key, asset.metadata)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// Les métadonnées utiles de chaque asset (écrites par definitions.py).
function assetDetail(key: string, metadata: Record<string, number>): string {
  if (key === "population" && metadata.crates !== undefined) {
    const pending = metadata.pending ?? 0;
    return `${metadata.crates} crates ; ${pending} à scanner avec le détecteur courant`;
  }
  return "";
}

function Automations({ overview }: { overview: Overview }) {
  return (
    <section>
      <h2>Automatisation</h2>
      <p className="muted small">
        Les schedules et le sensor ne tournent que si le démon de <code>dagster dev</code> tourne.
      </p>
      <ul className="automations">
        {overview.automations.map((automation) => (
          <li key={automation.name}>
            <span className={`badge ${automation.running ? "success" : "neutral"}`}>
              {automation.running ? "Actif" : "Arrêté"}
            </span>{" "}
            {automation.kind === "schedule" ? "Schedule" : "Sensor"} <code>{automation.name}</code>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Runs({ overview }: { overview: Overview }) {
  return (
    <section>
      <h2>Dernières exécutions</h2>
      {overview.runs.length === 0 ? (
        <p className="muted">Aucune exécution.</p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Job</th>
                <th scope="col">Statut</th>
                <th scope="col">Début</th>
                <th scope="col" className="number">
                  Durée
                </th>
                <th scope="col">Exécution</th>
              </tr>
            </thead>
            <tbody>
              {overview.runs.map((run) => (
                <tr key={run.runId}>
                  <td>
                    <code>{run.jobName}</code>
                  </td>
                  <td>
                    <span className={`badge ${statusTone(run.status)}`}>{statusLabel(run.status)}</span>
                  </td>
                  <td>{formatTime(run.startedAt)}</td>
                  <td className="number">
                    {run.startedAt === null
                      ? "—"
                      : formatDuration((run.endedAt ?? Date.now()) - run.startedAt)}
                  </td>
                  <td>
                    <a href={`${DAGSTER_URL}/runs/${run.runId}`}>
                      <code>{run.runId.slice(0, 8)}</code>
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
