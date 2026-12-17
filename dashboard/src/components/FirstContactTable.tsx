// Les mesures de première rencontre : chaque lot tiré au hasard, mesuré avant toute
// correction du détecteur. Affichées lot par lot, sans les réunir : leurs intervalles de
// confiance ne se combinent pas par simple addition.
import type { FirstContactBatch, MeasureLevel } from "../data/corpusMeasures";
import { formatCount, formatDate, formatInterval, formatPercent } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";

const LEVELS: { key: MeasureLevel; label: string }[] = [
  { key: "n1", label: "N1" },
  { key: "n2", label: "N2" },
];

export function FirstContactTable({ batches }: { batches: FirstContactBatch[] }) {
  const { language, t } = useLanguage();
  const ratio = (value: number | null, interval: [number, number] | null) =>
    interval === null
      ? formatPercent(language, value)
      : `${formatPercent(language, value)} (${formatInterval(language, interval)})`;

  return (
    <section>
      <h2>{t.firstContact.heading}</h2>
      <p className="muted">{t.firstContact.intro}</p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">{t.firstContact.batch}</th>
              <th scope="col">{t.firstContact.measuredOn}</th>
              <th scope="col" className="number">{t.firstContact.crates}</th>
              {LEVELS.map(({ label }) => [
                <th key={`${label}-p`} scope="col" className="number">
                  {t.firstContact.precision(label)}
                </th>,
                <th key={`${label}-r`} scope="col" className="number">
                  {t.firstContact.recall(label)}
                </th>,
              ])}
            </tr>
          </thead>
          <tbody>
            {batches.map((batch) => (
              <tr key={batch.batch}>
                <td><code>{batch.batch}</code></td>
                <td>{formatDate(language, batch.measured_on)}</td>
                <td className="number">{formatCount(language, batch.crates.length)}</td>
                {LEVELS.map(({ key, label }) => [
                  <td key={`${label}-p`} className="number">
                    {ratio(batch[key].precision, batch[key].precision_interval)}
                  </td>,
                  <td key={`${label}-r`} className="number">
                    {ratio(batch[key].recall, batch[key].recall_interval)}
                  </td>,
                ])}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
