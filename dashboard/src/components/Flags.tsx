// Les drapeaux du sélecteur de langue, en SVG plutôt qu'en émojis : Windows n'affiche pas
// les émojis de drapeaux (on y verrait « FR », « GB », « DE »). Ils sont décoratifs
// (`aria-hidden`) : le nom de la langue, écrit à côté, suffit aux lecteurs d'écran.
//
// Le drapeau indique la langue, pas un pays : l'anglais du site est britannique (dates,
// orthographe), d'où l'Union Jack.
import { useId, type ReactElement } from "react";
import type { Language } from "../i18n/language";

const SIZE = { width: 24, height: 16 };

function France() {
  return (
    <svg viewBox="0 0 3 2" {...SIZE} aria-hidden="true">
      <rect width="1" height="2" x="0" fill="#000091" />
      <rect width="1" height="2" x="1" fill="#ffffff" />
      <rect width="1" height="2" x="2" fill="#e1000f" />
    </svg>
  );
}

function Germany() {
  return (
    <svg viewBox="0 0 5 3" {...SIZE} aria-hidden="true">
      <rect width="5" height="1" y="0" fill="#000000" />
      <rect width="5" height="1" y="1" fill="#dd0000" />
      <rect width="5" height="1" y="2" fill="#ffce00" />
    </svg>
  );
}

// L'Union Jack, d'après le tracé de référence (proportions 1:2, ici recadré à 3:2 comme les
// deux autres). Les bandes rouges en diagonale sont décalées (« counterchanged ») : un
// masque (clipPath) ne garde que la moitié utile de chacune. useId donne à ce masque un
// identifiant unique, au cas où le drapeau figurerait deux fois dans la page.
function UnitedKingdom() {
  const clip = useId();
  return (
    <svg viewBox="0 0 60 30" {...SIZE} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <clipPath id={clip}>
        <path d="M30,15 h30 v15 z v15 h-30 z h-30 v-15 z v-15 h30 z" />
      </clipPath>
      <rect width="60" height="30" fill="#012169" />
      <path d="M0,0 L60,30 M60,0 L0,30" stroke="#ffffff" strokeWidth="6" />
      <path d="M0,0 L60,30 M60,0 L0,30" clipPath={`url(#${clip})`} stroke="#c8102e" strokeWidth="4" />
      <path d="M30,0 v30 M0,15 h60" stroke="#ffffff" strokeWidth="10" />
      <path d="M30,0 v30 M0,15 h60" stroke="#c8102e" strokeWidth="6" />
    </svg>
  );
}

export const FLAGS: Record<Language, () => ReactElement> = {
  fr: France,
  en: UnitedKingdom,
  de: Germany,
};
