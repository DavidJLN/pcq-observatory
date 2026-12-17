// Le sélecteur de langue : un bouton par langue, drapeau et nom de la langue écrit dans
// cette langue (« Deutsch », pas « Allemand ») : un visiteur doit reconnaître la sienne
// quelle que soit la langue affichée.
import { LANGUAGES } from "../i18n/language";
import { useLanguage } from "../i18n/LanguageContext";
import { MESSAGES } from "../i18n/messages";
import { FLAGS } from "./Flags";

export function LanguageSwitcher() {
  const { language, setLanguage, t } = useLanguage();
  return (
    <div className="language-switcher" role="group" aria-label={t.languagePicker}>
      {LANGUAGES.map((candidate) => {
        const Flag = FLAGS[candidate];
        return (
          <button
            key={candidate}
            type="button"
            // aria-pressed : un bouton à deux états, annoncé « enfoncé » pour la langue
            // courante par les lecteurs d'écran.
            aria-pressed={candidate === language}
            // lang : le nom de chaque langue se prononce dans sa propre langue.
            lang={candidate}
            onClick={() => setLanguage(candidate)}
          >
            <Flag />
            <span>{MESSAGES[candidate].languageName}</span>
          </button>
        );
      })}
    </div>
  );
}
