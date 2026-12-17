// Textes du tableau de bord en allemand : traduction de fr.ts, qui fait référence. Le type
// `Messages` impose exactement les mêmes clés.
import type { Messages } from "./fr";

export const de: Messages = {
  languageName: "Deutsch",
  languagePicker: "Sprache",

  title: "Observatorium der Post-Quanten-Bereitschaft",
  subtitle:
    "Welcher Anteil des Rust-Ökosystems ist bereit für Post-Quanten-Kryptografie, und wie entwickelt sich das?",

  loading: "Daten werden geladen…",
  loadError: "Die Daten konnten nicht geladen werden.",
  noData: "Es wurde noch kein Durchlauf veröffentlicht.",

  latestPass: {
    heading: "Stand des letzten Durchlaufs",
    scope: (population: string, date: string, detector: string) =>
      `Die ${population} in den letzten 90 Tagen meistheruntergeladenen Crates auf crates.io, Stand des Dumps vom ${date}, analysiert mit dem Detektor ${detector}.`,
    reading:
      "Jede Crate erhält einen Status nach dem, was der Detektor in ihr gefunden hat, ohne Schwellenwert und ohne Urteil. N1 und N2 sind zwei Messungen desselben Ökosystems mit unterschiedlicher Zuverlässigkeit: Ihre Zahlen lassen sich vergleichen, aber nicht addieren.",
  },

  levels: {
    N1: {
      name: "N1 — Manifest",
      description:
        "Aus den deklarierten Abhängigkeiten abgeleitete Algorithmen. Schnell, aber überschätzend: Von einer Bibliothek abzuhängen heißt nicht, sie zu nutzen.",
    },
    N2: {
      name: "N2 — Quellcode",
      description:
        "Im kompilierten Code tatsächlich verwendete Algorithmen. Zuverlässiger, übersieht aber, was eine Crate selbst implementiert.",
    },
  },

  chart: {
    scope: (noCrypto: string, notScanned: string) =>
      `Crates, in denen Kryptografie erkannt wurde. Die übrigen: ${noCrypto} ohne erkannte Kryptografie, ${notScanned} nicht gescannt.`,
    label: (level: string) => `Anzahl der Crates nach Status, Ebene ${level}`,
    tooltip: (status: string, count: string, share: string) =>
      `${status}\n${count} Crates (${share})`,
  },

  table: {
    show: "Zahlen anzeigen",
    status: "Status",
    crates: "Crates",
    share: "Anteil",
  },

  precision: {
    summary: (precision: string, interval: string) =>
      `Präzision auf dem Korpus: ${precision} (95-%-KI: ${interval})`,
    recall: (recall: string, interval: string) => `Trefferquote: ${recall} (${interval})`,
    caveat: (crates: string) =>
      `Gemessen an ${crates} von Hand annotierten Crates, auf die der Detektor abgestimmt wurde: Diese Zahlen sind optimistisch. Der Erstkontakt weiter unten ist die ehrliche Schätzung.`,
  },

  firstContact: {
    heading: "Ehrliche Schätzung: der Erstkontakt",
    intro:
      "Jede zufällig gezogene Stichprobe von Crates wird vor jeder Korrektur des Detektors gemessen, und dieses Ergebnis wird festgeschrieben. Es ist die beste Schätzung dafür, was der Detektor bei unbekannten Crates leistet. Die Stichproben sind noch klein, die Konfidenzintervalle daher breit.",
    batch: "Stichprobe",
    measuredOn: "Gemessen am",
    crates: "Crates",
    precision: (level: string) => `Präzision ${level}`,
    recall: (level: string) => `Trefferquote ${level}`,
  },

  footer: {
    source: "Quellcode und Methode",
    results: "Alle Messungen des Detektors",
  },

  statuses: {
    "classically-broken": {
      short: "Bereits gebrochen",
      description: "Bereits gebrochener Algorithmus erkannt (MD5, SHA-1, 3DES…)",
    },
    "vulnerable-without-pq": {
      short: "Verwundbar, ohne Post-Quanten",
      description:
        "Quantenverwundbare asymmetrische Kryptografie erkannt, ohne erkannte Post-Quanten- oder Hybrid-Alternative",
    },
    "vulnerable-with-pq": {
      short: "Verwundbar, mit Post-Quanten",
      description:
        "Quantenverwundbare asymmetrische Kryptografie erkannt, mit erkannter Post-Quanten- oder Hybrid-Alternative",
    },
    "weakened-symmetric": {
      short: "Geschwächt symmetrisch",
      description:
        "Durch Grover geschwächter symmetrischer oder Hash-Algorithmus erkannt (AES-128, SHA-224…)",
    },
    "pq-without-vulnerable": {
      short: "Post-Quanten, nichts Verwundbares",
      description:
        "Post-Quanten- oder Hybridverfahren erkannt, ohne erkannte verwundbare asymmetrische Kryptografie",
    },
    "safe-symmetric-only": {
      short: "Nur sichere Symmetrie",
      description:
        "Nur symmetrische oder Hash-Algorithmen mit ausreichender Sicherheitsmarge erkannt",
    },
    "no-crypto-detected": {
      short: "Keine Kryptografie erkannt",
      description: "Keine Kryptografie erkannt",
    },
    "not-scanned": {
      short: "Nicht gescannt",
      description: "Diese Version wurde von diesem Detektor nicht gescannt",
    },
  },
};
