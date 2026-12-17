// Un niveau de détection (N1 ou N2) : ce qu'il mesure, le graphique de ses statuts, les
// chiffres en tableau, et sa précision. Règle du projet : un statut n'est jamais affiché
// sans la précision du niveau qui l'a produit.
import type { Measure } from "../data/corpusMeasures";
import { splitByDetection, type LevelPass } from "../data/latestPass";
import { formatCount, formatInterval, formatPercent } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";
import { StatusChart } from "./StatusChart";

interface Props {
  pass: LevelPass;
  measure: Measure | undefined;
  maxCount: number;
}

export function LevelCard({ pass, measure, maxCount }: Props) {
  const { language, t } = useLanguage();
  const level = t.levels[pass.level];
  const { detected, noCrypto, notScanned } = splitByDetection(pass.statuses);

  return (
    <article className="card">
      <h3>{level.name}</h3>
      <p className="muted">{level.description}</p>

      {measure !== undefined && (
        <div className="precision">
          <p>
            <strong>
              {t.precision.summary(
                formatPercent(language, measure.precision),
                formatInterval(language, measure.precision_interval),
              )}
            </strong>
            {" · "}
            {t.precision.recall(
              formatPercent(language, measure.recall),
              formatInterval(language, measure.recall_interval),
            )}
          </p>
          <p className="muted small">{t.precision.caveat(formatCount(language, measure.crates))}</p>
        </div>
      )}

      <p className="small chart-scope">
        {t.chart.scope(formatCount(language, noCrypto), formatCount(language, notScanned))}
      </p>
      <StatusChart
        level={pass.level}
        statuses={detected}
        populationCount={pass.populationCount}
        maxCount={maxCount}
      />

      {/* La version tableau du graphique : lisible sans la vue, avec les libellés complets. */}
      <details>
        <summary>{t.table.show}</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">{t.table.status}</th>
              <th scope="col" className="number">{t.table.crates}</th>
              <th scope="col" className="number">{t.table.share}</th>
            </tr>
          </thead>
          <tbody>
            {pass.statuses.map((row) => (
              <tr key={row.status}>
                <td>{t.statuses[row.status].description}</td>
                <td className="number">{formatCount(language, row.crate_count)}</td>
                <td className="number">
                  {formatPercent(language, row.crate_count / pass.populationCount)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </article>
  );
}
