// Textes du tableau de bord en français : la langue de référence. Sa forme définit le type
// `Messages`, que en.ts et de.ts doivent respecter à l'identique : une clé oubliée ou en
// trop dans une traduction est une erreur de compilation (`npm run typecheck`), pas un
// texte qui manque en production.
//
// Les textes qui contiennent des valeurs sont des fonctions : chaque langue place les
// valeurs où sa grammaire le veut.

export const fr = {
  languageName: "Français",
  languagePicker: "Langue",

  title: "Observatoire de la préparation post-quantique",
  subtitle:
    "Quelle part de l'écosystème Rust est prête pour la cryptographie post-quantique, et comment cela évolue-t-il ?",

  loading: "Chargement des données…",
  loadError: "Les données n'ont pas pu être chargées.",
  noData: "Aucun passage n'a encore été publié.",

  latestPass: {
    heading: "État du dernier passage",
    scope: (population: string, date: string, detector: string) =>
      `Les ${population} crates de crates.io les plus téléchargées ces 90 derniers jours, au dump du ${date}, analysées par le détecteur ${detector}.`,
    reading:
      "Chaque crate reçoit un statut d'après ce que le détecteur y a trouvé, sans seuil ni verdict. N1 et N2 sont deux mesures du même écosystème, de fiabilité différente : leurs chiffres se comparent, ils ne s'additionnent pas.",
  },

  levels: {
    N1: {
      name: "N1 — manifeste",
      description:
        "Algorithmes déduits des dépendances déclarées. Rapide, mais surestime : dépendre d'une bibliothèque n'est pas l'utiliser.",
    },
    N2: {
      name: "N2 — code source",
      description:
        "Algorithmes réellement désignés dans le code compilé. Plus fiable, mais ne voit pas ce qu'une crate implémente elle-même.",
    },
  },

  chart: {
    scope: (noCrypto: string, notScanned: string) =>
      `Crates où de la cryptographie a été détectée. Les autres : ${noCrypto} sans cryptographie détectée, ${notScanned} non scannées.`,
    label: (level: string) => `Nombre de crates par statut, niveau ${level}`,
    tooltip: (status: string, count: string, share: string) =>
      `${status}\n${count} crates (${share})`,
  },

  table: {
    show: "Voir les chiffres",
    status: "Statut",
    crates: "Crates",
    share: "Part",
  },

  precision: {
    summary: (precision: string, interval: string) =>
      `Précision sur le corpus : ${precision} (IC 95 % : ${interval})`,
    recall: (recall: string, interval: string) => `rappel : ${recall} (${interval})`,
    caveat: (crates: string) =>
      `Mesurées sur ${crates} crates étiquetées à la main, sur lesquelles le détecteur a été réglé : ces chiffres sont optimistes. La première rencontre, plus bas, est l'estimation honnête.`,
  },

  firstContact: {
    heading: "Estimation honnête : la première rencontre",
    intro:
      "Chaque lot de crates tiré au hasard est mesuré avant toute correction du détecteur, et ce résultat est figé. C'est la meilleure estimation de ce que vaut le détecteur sur des crates qu'il ne connaît pas. Les échantillons sont encore petits : les intervalles de confiance sont larges.",
    batch: "Lot",
    measuredOn: "Mesuré le",
    crates: "Crates",
    precision: (level: string) => `Précision ${level}`,
    recall: (level: string) => `Rappel ${level}`,
  },

  footer: {
    source: "Code source et méthode",
    results: "Toutes les mesures du détecteur",
  },

  // Un statut par crate, selon ce que le détecteur a trouvé (catalogue : seed dbt
  // `crate_statuses` de l'entrepôt). `short` sert aux axes des graphiques, `description`
  // aux tableaux.
  statuses: {
    "classically-broken": {
      short: "Déjà cassé",
      description: "Algorithme déjà cassé détecté (MD5, SHA-1, 3DES…)",
    },
    "vulnerable-without-pq": {
      short: "Vulnérable, sans post-quantique",
      description:
        "Asymétrique vulnérable au quantique détecté, sans alternative post-quantique ou hybride détectée",
    },
    "vulnerable-with-pq": {
      short: "Vulnérable, avec post-quantique",
      description:
        "Asymétrique vulnérable au quantique détecté, avec une alternative post-quantique ou hybride détectée",
    },
    "weakened-symmetric": {
      short: "Symétrique affaibli",
      description: "Symétrique ou hachage affaibli par Grover détecté (AES-128, SHA-224…)",
    },
    "pq-without-vulnerable": {
      short: "Post-quantique, sans vulnérable",
      description: "Post-quantique ou hybride détecté, sans asymétrique vulnérable détecté",
    },
    "safe-symmetric-only": {
      short: "Symétrique sûr seulement",
      description: "Seulement du symétrique ou du hachage à marge suffisante détecté",
    },
    "no-crypto-detected": {
      short: "Aucune crypto détectée",
      description: "Aucune cryptographie détectée",
    },
    "not-scanned": {
      short: "Non scannée",
      description: "Pas de scan de cette version par ce détecteur",
    },
  },
};

export type Messages = typeof fr;
export type StatusId = keyof Messages["statuses"];
export type LevelId = keyof Messages["levels"];
