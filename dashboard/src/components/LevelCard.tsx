// Un niveau de détection (N1 ou N2) : ce qu'il mesure, sa précision, le graphique de ses
// statuts et les chiffres en tableau.
import { useMemo } from "react";
import type { Measure } from "../data/corpusMeasures";
import { splitByDetection, type LevelPass } from "../data/latestPass";
import { formatCount, formatPercent } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";
import { BarChart } from "./BarChart";
import { PrecisionNote } from "./PrecisionNote";

interface Props {
  pass: LevelPass;
  measure: Measure | undefined;
  maxCount: number;
}

export function LevelCard({ pass, measure, maxCount }: Props) {
  const { language, t } = useLanguage();
  const level = t.levels[pass.level];
  const { noCrypto, notScanned } = splitByDetection(pass.statuses);

  // useMemo : les barres ne sont recalculées (et le graphique redessiné) que si les données
  // ou la langue changent, pas à chaque rendu.
  const bars = useMemo(
    () =>
      splitByDetection(pass.statuses).detected.map((row) => {
        const count = formatCount(language, row.crate_count);
        const share = formatPercent(language, row.crate_count / pass.populationCount);
        return {
          label: t.statuses[row.status].short,
          count: row.crate_count,
          tooltip: t.chart.tooltip(t.statuses[row.status].description, count, share),
        };
      }),
    [pass, language, t],
  );

  return (
    <article className="card">
      <h3>{level.name}</h3>
      <p className="muted">{level.description}</p>
      <PrecisionNote measure={measure} />

      <p className="small chart-scope">
        {t.chart.scope(formatCount(language, noCrypto), formatCount(language, notScanned))}
      </p>
      <BarChart bars={bars} maxCount={maxCount} ariaLabel={t.chart.label(pass.level)} />

      {/* La version tableau du graphique : lisible sans la vue, avec les libellés complets. */}
      <details>
        <summary>{t.table.show}</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">{t.table.status}</th>
              <th scope="col" className="number">
                {t.table.crates}
              </th>
              <th scope="col" className="number">
                {t.table.share}
              </th>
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
