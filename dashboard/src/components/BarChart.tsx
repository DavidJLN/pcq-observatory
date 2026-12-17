// Graphique en barres horizontales : un nombre de crates par catégorie (statut, algorithme).
//
// Barres horizontales : les catégories ont des noms longs, lisibles sur un axe vertical, et
// la longueur d'une barre se compare mieux qu'un angle (camembert). Une seule couleur : la
// catégorie est écrite sur l'axe, la couleur n'a rien à porter de plus. Les graphiques
// qu'on compare partagent la même échelle (`maxCount`), sinon deux barres de même longueur
// ne diraient pas la même chose.
//
// Observable Plot produit un élément SVG ; React ne le connaît pas. On le dessine donc dans
// un conteneur (ref), et on le redessine quand les données, la langue ou la largeur changent.
import * as Plot from "@observablehq/plot";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { formatCount } from "../i18n/format";
import { useLanguage } from "../i18n/LanguageContext";

export interface Bar {
  label: string; // écrit sur l'axe
  count: number;
  tooltip: string; // affiché au survol
}

interface Props {
  bars: Bar[]; // dans l'ordre d'affichage, de haut en bas
  maxCount: number;
  ariaLabel: string;
}

const BAR_HEIGHT = 30;

// Marge gauche, où s'écrivent les catégories : Plot ne la calcule pas, et une marge fixe
// coupait les libellés allemands, plus longs. On l'estime d'après le plus long libellé
// (≈ 7,5 px par caractère à 13 px, plus un peu d'air).
function labelMargin(labels: string[]): number {
  const longest = Math.max(0, ...labels.map((label) => label.length));
  return Math.ceil(longest * 7.5) + 16;
}

export function BarChart({ bars, maxCount, ariaLabel }: Props) {
  const { language } = useLanguage();
  const container = useRef<HTMLDivElement>(null);
  const width = useWidth(container);

  useEffect(() => {
    const element = container.current;
    if (element === null || width === 0) return;

    const rows = bars.map((bar) => ({ ...bar, countLabel: formatCount(language, bar.count) }));
    const plot = Plot.plot({
      width,
      height: rows.length * BAR_HEIGHT + 30,
      marginLeft: labelMargin(rows.map((row) => row.label)),
      marginRight: 48,
      ariaLabel,
      // Couleurs par variables CSS (styles.css) : elles suivent le thème clair ou sombre.
      style: { color: "var(--text-primary)", background: "transparent", fontSize: "13px" },
      x: {
        domain: [0, maxCount],
        grid: true,
        label: null,
        tickFormat: (value: number) => formatCount(language, value),
      },
      y: { domain: rows.map((row) => row.label), label: null, tickSize: 0 },
      marks: [
        // rx2 : seule l'extrémité libre de la barre est arrondie ; la base reste droite,
        // posée sur l'axe.
        Plot.barX(rows, {
          x: "count",
          y: "label",
          rx2: 4,
          insetTop: 4,
          insetBottom: 4,
          title: "tooltip",
          tip: true,
        }),
        // La valeur au bout de chaque barre : on la lit sans survoler.
        Plot.text(rows, { x: "count", y: "label", text: "countLabel", textAnchor: "start", dx: 6 }),
        Plot.ruleX([0]),
      ],
    });
    plot.classList.add("bar-chart");
    element.replaceChildren(plot);
    return () => plot.remove();
  }, [bars, maxCount, ariaLabel, language, width]);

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
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.floor(entry.contentRect.width)),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}
