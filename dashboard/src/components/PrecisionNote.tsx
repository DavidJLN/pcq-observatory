// La précision et le rappel d'un niveau, mesurés sur le corpus étiqueté. Règle du projet :
// un chiffre de détection n'est jamais affiché sans la précision du niveau qui l'a produit.
import type { Measure } from "../data/corpusMeasures";
import { formatCount, formatInterval, formatPercent } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";

export function PrecisionNote({ measure }: { measure: Measure | undefined }) {
  const { language, t } = useLanguage();
  if (measure === undefined) return null;
  return (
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
  );
}
