// Textes du tableau de bord en anglais (britannique) : traduction de fr.ts, qui fait
// référence. Le type `Messages` impose exactement les mêmes clés.
import type { Messages } from "./fr";

export const en: Messages = {
  languageName: "English",
  languagePicker: "Language",

  title: "Post-Quantum Readiness Observatory",
  subtitle:
    "How much of the Rust ecosystem is ready for post-quantum cryptography, and how is it changing?",

  loading: "Loading data…",
  loadError: "The data could not be loaded.",
  noData: "No pass has been published yet.",

  pages: {
    label: "Pages",
    status: "Latest pass",
    algorithms: "Algorithms",
  },

  latestPass: {
    heading: "Latest pass",
    scope: (population: string, date: string, detector: string) =>
      `The ${population} most downloaded crates on crates.io over the last 90 days, as of the ${date} dump, analysed by detector ${detector}.`,
    reading:
      "Each crate gets a status based on what the detector found in it, with no threshold and no verdict. N1 and N2 are two measurements of the same ecosystem, with different reliability: their figures can be compared, not added up.",
  },

  levels: {
    N1: {
      name: "N1 — manifest",
      description:
        "Algorithms inferred from declared dependencies. Fast, but overestimates: depending on a library is not using it.",
    },
    N2: {
      name: "N2 — source code",
      description:
        "Algorithms actually referenced in the compiled code. More reliable, but misses what a crate implements itself.",
    },
  },

  chart: {
    scope: (noCrypto: string, notScanned: string) =>
      `Crates in which cryptography was detected. The others: ${noCrypto} with no cryptography detected, ${notScanned} not scanned.`,
    label: (level: string) => `Number of crates by status, level ${level}`,
    tooltip: (status: string, count: string, share: string) =>
      `${status}\n${count} crates (${share})`,
  },

  table: {
    show: "Show the figures",
    status: "Status",
    crates: "Crates",
    share: "Share",
  },

  precision: {
    summary: (precision: string, interval: string) =>
      `Precision on the corpus: ${precision} (95% CI: ${interval})`,
    recall: (recall: string, interval: string) => `recall: ${recall} (${interval})`,
    caveat: (crates: string) =>
      `Measured on ${crates} hand-labelled crates the detector was tuned on: these figures are optimistic. The honest estimate is the first encounter, at the bottom of the “Latest pass” page.`,
  },

  firstContact: {
    heading: "Honest estimate: the first encounter",
    intro:
      "Each randomly drawn batch of crates is measured before any fix to the detector, and that result is frozen. It is the best estimate of how the detector performs on crates it has never seen. The samples are still small, so the confidence intervals are wide.",
    batch: "Batch",
    measuredOn: "Measured on",
    crates: "Crates",
    precision: (level: string) => `${level} precision`,
    recall: (level: string) => `${level} recall`,
  },

  algorithms: {
    heading: "Detected algorithms",
    intro: (population: string, date: string) =>
      `For each algorithm in the knowledge base, the number of crates in which it is detected, among the ${population} of the latest pass (${date} dump). A crate counts once per algorithm, however many places it appears in, and once for each algorithm it uses.`,
    levelPicker: "Detection level",
    none: "No algorithm of this class is detected.",
    undetected: (names: string) => `In the knowledge base, never detected: ${names}.`,
    chartLabel: (classification: string, level: string) =>
      `Number of crates by algorithm, ${classification}, level ${level}`,
  },

  footer: {
    source: "Source code and method",
    results: "All detector measurements",
  },

  classifications: {
    "classically-broken": {
      short: "Already broken",
      description: "Broken without any quantum computer (MD5, SHA-1, 3DES…): the most urgent risk.",
    },
    "quantum-vulnerable": {
      short: "Quantum-vulnerable",
      description:
        "Asymmetric algorithms broken by Shor's algorithm on a quantum computer (RSA, ECDSA, ECDH, Ed25519, X25519…).",
    },
    "quantum-weakened": {
      short: "Quantum-weakened",
      description:
        "Symmetric or hash algorithms left with less than 128 bits of security after Grover's algorithm (AES-128, SHA-224…): to keep an eye on.",
    },
    hybrid: {
      short: "Hybrid",
      description:
        "A classical and a post-quantum algorithm combined (X25519MLKEM768…): the smooth transition.",
    },
    "quantum-resistant": {
      short: "Post-quantum",
      description: "Designed to withstand a quantum computer (ML-KEM, ML-DSA, SLH-DSA…).",
    },
    "quantum-safe-symmetric": {
      short: "Symmetric with enough margin",
      description:
        "Symmetric or hash algorithms keeping at least 128 bits of security after Grover's algorithm (AES-256, ChaCha20, SHA-256…).",
    },
  },

  algorithmNames: {
    "rsa-signature": "RSA (signature)",
    "rsa-encryption": "RSA (encryption)",
    "schnorr-bip340": "Schnorr (BIP-340)",
    dh: "Diffie-Hellman (finite field)",
    kyber: "Kyber (ML-KEM pre-standard)",
    dilithium: "Dilithium (ML-DSA pre-standard)",
    "sphincs-plus": "SPHINCS+ (SLH-DSA pre-standard)",
    falcon: "Falcon (future FN-DSA)",
    sntrup761: "sntrup761 (NTRU Prime)",
  },

  statuses: {
    "classically-broken": {
      short: "Already broken",
      description: "Already-broken algorithm detected (MD5, SHA-1, 3DES…)",
    },
    "vulnerable-without-pq": {
      short: "Vulnerable, no post-quantum",
      description:
        "Quantum-vulnerable asymmetric cryptography detected, with no post-quantum or hybrid alternative detected",
    },
    "vulnerable-with-pq": {
      short: "Vulnerable, with post-quantum",
      description:
        "Quantum-vulnerable asymmetric cryptography detected, with a post-quantum or hybrid alternative detected",
    },
    "weakened-symmetric": {
      short: "Weakened symmetric",
      description: "Symmetric or hash algorithm weakened by Grover detected (AES-128, SHA-224…)",
    },
    "pq-without-vulnerable": {
      short: "Post-quantum, nothing vulnerable",
      description:
        "Post-quantum or hybrid cryptography detected, with no vulnerable asymmetric cryptography detected",
    },
    "safe-symmetric-only": {
      short: "Safe symmetric only",
      description: "Only symmetric or hash algorithms with a sufficient margin detected",
    },
    "no-crypto-detected": {
      short: "No crypto detected",
      description: "No cryptography detected",
    },
    "not-scanned": {
      short: "Not scanned",
      description: "This version was not scanned by this detector",
    },
  },
};
