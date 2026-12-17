// Graphique d'un niveau : nombre de crates par statut, en barres horizontales.
//
// Barres horizontales : les catégories ont des noms longs, lisibles sur un axe vertical, et
// la longueur d'une barre se compare mieux qu'un angle (camembert). Une seule couleur : le
// statut est écrit sur l'axe, la couleur n'a rien à porter de plus. Les deux niveaux
// partagent la même échelle (`maxCount`), sinon deux barres de même longueur ne diraient
// pas la même chose.
//
// Observable Plot produit un élément SVG ; React ne le connaît pas. On le dessine donc dans
// un conteneur (ref), et on le redessine quand les données, la langue ou la largeur changent.
import * as Plot from "@observablehq/plot";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { StatusCountRow } from "../data/latestPass";
import { formatCount, formatPercent } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";

interface Props {
  level: string;
  statuses: StatusCountRow[];
  populationCount: number;
  maxCount: number;
}

const BAR_HEIGHT = 30;

// Marge gauche, où s'écrivent les statuts : Plot ne la calcule pas, et une marge fixe
// coupait les libellés allemands, plus longs. On l'estime d'après le plus long libellé
// (≈ 7,5 px par caractère à 13 px, plus un peu d'air).
function labelMargin(labels: string[]): number {
  const longest = Math.max(0, ...labels.map((label) => label.length));
  return Math.ceil(longest * 7.5) + 16;
}

export function StatusChart({ level, statuses, populationCount, maxCount }: Props) {
  const { language, t } = useLanguage();
  const container = useRef<HTMLDivElement>(null);
  const width = useWidth(container);

  useEffect(() => {
    const element = container.current;
    if (element === null || width === 0) return;

    const rows = statuses.map((row) => {
      const name = t.statuses[row.status].short;
      const count = formatCount(language, row.crate_count);
      const share = formatPercent(language, row.crate_count / populationCount);
      return {
        name,
        count: row.crate_count,
        countLabel: count,
        tooltip: t.chart.tooltip(t.statuses[row.status].description, count, share),
      };
    });

    const plot = Plot.plot({
      width,
      height: rows.length * BAR_HEIGHT + 30,
      marginLeft: labelMargin(rows.map((row) => row.name)),
      marginRight: 48,
      ariaLabel: t.chart.label(level),
      // Couleurs par variables CSS (styles.css) : elles suivent le thème clair ou sombre.
      style: { color: "var(--text-primary)", background: "transparent", fontSize: "13px" },
      x: {
        domain: [0, maxCount],
        grid: true,
        label: null,
        tickFormat: (value: number) => formatCount(language, value),
      },
      y: { domain: rows.map((row) => row.name), label: null, tickSize: 0 },
      marks: [
        // rx2 : seule l'extrémité libre de la barre est arrondie ; la base reste droite,
        // posée sur l'axe.
        Plot.barX(rows, { x: "count", y: "name", rx2: 4, insetTop: 4, insetBottom: 4, title: "tooltip", tip: true }),
        // La valeur au bout de chaque barre : huit barres seulement, on la lit sans survoler.
        Plot.text(rows, { x: "count", y: "name", text: "countLabel", textAnchor: "start", dx: 6 }),
        Plot.ruleX([0]),
      ],
    });
    plot.classList.add("status-chart");
    element.replaceChildren(plot);
    return () => plot.remove();
  }, [statuses, populationCount, maxCount, level, language, t, width]);

  return <div ref={container} className="chart" />;
}

// Largeur disponible du conteneur, suivie quand la fenêtre change de taille : le SVG de
// Plot a une largeur fixe, qu'on recalcule.
function useWidth(ref: React.RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(0);
  // useLayoutEffect : la largeur est lue avant que la page ne s'affiche, sans attendre le
  // premier signal du ResizeObserver (qui n'arrive qu'à un rafraîchissement de l'écran).
  useLayoutEffect(() => {
    const element = ref.current;
    if (element === null) return;
    setWidth(Math.floor(element.clientWidth));
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}
