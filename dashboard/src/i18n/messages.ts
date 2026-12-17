// Les textes des trois langues, réunis pour être choisis par la langue courante.
import { de } from "./de";
import { en } from "./en";
import { fr, type Messages } from "./fr";
import type { Language } from "./language";

export const MESSAGES: Record<Language, Messages> = { fr, en, de };
