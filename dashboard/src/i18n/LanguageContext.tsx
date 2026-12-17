// La langue courante, partagée par toute la page grâce à un contexte React : n'importe quel
// composant lit les textes de la langue choisie par `useLanguage()`, sans qu'on ait à les
// transmettre de parent en enfant.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Messages } from "./fr";
import { resolveLanguage, type Language } from "./language";
import { MESSAGES } from "./messages";

// Clé du choix mémorisé dans le navigateur (localStorage : persiste d'une visite à l'autre,
// propre au site et au navigateur, jamais envoyé à un serveur).
export const LANGUAGE_STORAGE_KEY = "pqcobs.language";

// localStorage peut être indisponible (navigation privée de certains navigateurs, stockage
// bloqué) : l'accès lève alors une exception. Le site doit marcher quand même, sans mémoire.
function readStoredLanguage(): string | null {
  try {
    return localStorage.getItem(LANGUAGE_STORAGE_KEY);
  } catch {
    return null;
  }
}

function storeLanguage(language: Language): void {
  try {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
  } catch {
    // Pas de mémoire : le choix vaut pour cette visite seulement.
  }
}

interface LanguageContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: Messages;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  // La fonction passée à useState n'est appelée qu'au premier rendu : la langue est
  // résolue une fois, au chargement de la page.
  const [language, setLanguageState] = useState<Language>(() =>
    resolveLanguage(readStoredLanguage(), navigator.languages ?? []),
  );

  // L'attribut `lang` de <html> dit aux lecteurs d'écran quelle prononciation utiliser, et
  // aux navigateurs quelle langue proposer de traduire.
  useEffect(() => {
    document.documentElement.lang = language;
    document.title = MESSAGES[language].title;
  }, [language]);

  // On ne mémorise qu'un choix explicite du visiteur : la langue déduite du navigateur
  // doit pouvoir suivre ses réglages s'il les change.
  const setLanguage = (next: Language) => {
    storeLanguage(next);
    setLanguageState(next);
  };

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t: MESSAGES[language] }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage(): LanguageContextValue {
  const value = useContext(LanguageContext);
  if (value === null) {
    throw new Error("useLanguage() doit être appelé sous un <LanguageProvider>.");
  }
  return value;
}
