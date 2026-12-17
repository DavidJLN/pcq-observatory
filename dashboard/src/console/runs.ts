// Présentation des exécutions Dagster dans la console (en français : la console est locale,
// pour l'exploitant du pipeline).

// Les statuts d'une exécution (enum RunStatus de l'API GraphQL de Dagster).
const LABELS: Record<string, string> = {
  QUEUED: "En file d'attente",
  NOT_STARTED: "Pas commencée",
  MANAGED: "Gérée ailleurs",
  STARTING: "Démarrage",
  STARTED: "En cours",
  SUSPENDED: "Suspendue",
  SUCCESS: "Réussie",
  FAILURE: "Échouée",
  CANCELING: "Annulation",
  CANCELED: "Annulée",
};

const ACTIVE = new Set(["QUEUED", "NOT_STARTED", "STARTING", "STARTED", "CANCELING"]);

export function statusLabel(status: string): string {
  return LABELS[status] ?? status;
}

/** Une exécution qui peut encore changer d'état : la console continue de la suivre. */
export function isActive(status: string): boolean {
  return ACTIVE.has(status);
}

export type Tone = "success" | "failure" | "active" | "neutral";

/** Le ton d'un statut, pour sa pastille ; toujours affiché avec son libellé. */
export function statusTone(status: string): Tone {
  if (status === "SUCCESS") return "success";
  if (status === "FAILURE") return "failure";
  if (isActive(status)) return "active";
  return "neutral";
}

export function formatDuration(milliseconds: number): string {
  const total = Math.round(milliseconds / 1000);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  if (hours > 0) return `${hours} h ${minutes} min`;
  if (minutes > 0) return `${minutes} min ${seconds} s`;
  return `${seconds} s`;
}
