// Client de l'API GraphQL de Dagster, pour la console d'exploitation locale.
//
// GraphQL : une seule adresse (/graphql), à laquelle on envoie une requête qui décrit
// exactement les champs voulus ; la réponse a la même forme que la requête. Une requête
// (`query`) lit, une mutation (`mutation`) agit : ici, lancer un job.
//
// Les erreurs prévues par Dagster (job introuvable, code Python qui ne se charge pas…) ne
// sont pas des erreurs HTTP : elles arrivent dans la réponse, comme un type à part
// (`__typename`) qui porte un `message`. On les transforme en exceptions, pour qu'aucune ne
// passe pour un état vide.

/** Envoie une requête GraphQL et rend la réponse JSON brute ({ data } ou { errors }). */
export type Post = (request: { query: string; variables?: object }) => Promise<unknown>;

// Le serveur de développement de Vite relaie /dagster vers Dagster (vite.config.ts) : le
// navigateur ne parle qu'à une seule adresse, sans réglage CORS côté Dagster.
export function httpPost(url = "/dagster/graphql"): Post {
  return async (request) => {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    if (!response.ok) {
      throw new Error(`Dagster a répondu HTTP ${response.status}`);
    }
    return response.json();
  };
}

// Les jobs qu'on lance à la main. crate_scan_job porte sur une crate précise (une partition) :
// c'est le sensor scan_sensor qui le lance, crate par crate.
export const LAUNCHABLE_JOBS = ["refresh_population", "build_warehouse"] as const;
export type LaunchableJob = (typeof LAUNCHABLE_JOBS)[number];

// Les assets dont la console montre la dernière matérialisation : le dump, la population (et
// le nombre de crates qui restent à scanner), et l'export du tableau de bord, dernière
// étape de build_warehouse.
export const WATCHED_ASSETS = ["crates_io_dump", "population", "dashboard_data"] as const;

/** Le dépôt de code où vivent les jobs : Dagster le demande pour lancer un job. */
export interface RepositoryRef {
  repositoryLocationName: string;
  repositoryName: string;
}

export interface Automation {
  kind: "schedule" | "sensor";
  name: string;
  running: boolean; // actif dans le démon de `dagster dev`
}

export interface Run {
  runId: string;
  jobName: string;
  status: string; // RunStatus de Dagster : QUEUED, STARTED, SUCCESS, FAILURE…
  startedAt: number | null; // millisecondes
  endedAt: number | null;
}

export interface AssetState {
  key: string;
  materializedAt: number | null; // millisecondes ; null si jamais matérialisé
  metadata: Record<string, number>; // métadonnées entières de la dernière matérialisation
}

export interface Overview {
  repository: RepositoryRef;
  jobs: string[];
  automations: Automation[];
  runs: Run[];
  assets: AssetState[];
}

const RUN_COUNT = 15;

const OVERVIEW_QUERY = `
  query Overview($assetKeys: [AssetKeyInput!]) {
    repositoriesOrError {
      __typename
      ... on RepositoryConnection {
        nodes {
          name
          location { name }
          jobs { name }
          schedules { name scheduleState { status } }
          sensors { name sensorState { status } }
        }
      }
      ... on Error { message }
    }
    runsOrError(limit: ${RUN_COUNT}) {
      __typename
      ... on Runs { results { runId jobName status startTime endTime } }
      ... on Error { message }
    }
    assetNodes(assetKeys: $assetKeys) {
      assetKey { path }
      assetMaterializations(limit: 1) {
        timestamp
        metadataEntries { label ... on IntMetadataEntry { intValue } }
      }
    }
  }
`;

const LAUNCH_MUTATION = `
  mutation Launch($params: ExecutionParams!) {
    launchRun(executionParams: $params) {
      __typename
      ... on LaunchRunSuccess { run { runId } }
      ... on Error { message }
    }
  }
`;

// Les formes de réponse utilisées (GraphQL ne rend que les champs demandés).
interface Failure {
  __typename: string;
  message?: string;
}

interface RawOverview {
  repositoriesOrError: Failure & {
    nodes?: {
      name: string;
      location: { name: string };
      jobs: { name: string }[];
      schedules: { name: string; scheduleState: { status: string } }[];
      sensors: { name: string; sensorState: { status: string } }[];
    }[];
  };
  runsOrError: Failure & {
    results?: {
      runId: string;
      jobName: string;
      status: string;
      startTime: number | null; // secondes
      endTime: number | null;
    }[];
  };
  assetNodes: {
    assetKey: { path: string[] };
    assetMaterializations: {
      timestamp: string; // millisecondes, en texte
      metadataEntries: { label: string; intValue?: number }[];
    }[];
  }[];
}

async function request<T>(post: Post, query: string, variables?: object): Promise<T> {
  const response = (await post({ query, variables })) as {
    data?: T;
    errors?: { message: string }[];
  };
  if (response.errors !== undefined && response.errors.length > 0) {
    throw new Error(response.errors.map((error) => error.message).join("\n"));
  }
  if (response.data === undefined) {
    throw new Error("Réponse de Dagster sans données.");
  }
  return response.data;
}

// Une erreur prévue par Dagster, rendue en exception.
function failIfError(result: Failure, expected: string): void {
  if (result.__typename !== expected) {
    throw new Error(result.message ?? result.__typename);
  }
}

const seconds = (value: number | null) => (value === null ? null : Math.round(value * 1000));

export async function fetchOverview(post: Post): Promise<Overview> {
  const data = await request<RawOverview>(post, OVERVIEW_QUERY, {
    assetKeys: WATCHED_ASSETS.map((key) => ({ path: [key] })),
  });

  failIfError(data.repositoriesOrError, "RepositoryConnection");
  failIfError(data.runsOrError, "Runs");
  // Le pipeline n'a qu'un dépôt de code (definitions.py).
  const [repository] = data.repositoriesOrError.nodes ?? [];
  if (repository === undefined) {
    throw new Error("Aucun dépôt de code chargé dans Dagster.");
  }

  return {
    repository: {
      repositoryLocationName: repository.location.name,
      repositoryName: repository.name,
    },
    // __ASSET_JOB : job interne de Dagster (matérialisations lancées depuis le graphe).
    jobs: repository.jobs.map((job) => job.name).filter((name) => !name.startsWith("__")),
    automations: [
      ...repository.schedules.map((s) => ({
        kind: "schedule" as const,
        name: s.name,
        running: s.scheduleState.status === "RUNNING",
      })),
      ...repository.sensors.map((s) => ({
        kind: "sensor" as const,
        name: s.name,
        running: s.sensorState.status === "RUNNING",
      })),
    ],
    runs: (data.runsOrError.results ?? []).map((run) => ({
      runId: run.runId,
      jobName: run.jobName,
      status: run.status,
      startedAt: seconds(run.startTime),
      endedAt: seconds(run.endTime),
    })),
    // Dans l'ordre du pipeline (WATCHED_ASSETS), pas dans celui de la réponse (alphabétique).
    assets: [...data.assetNodes]
      .sort(
        (a, b) =>
          WATCHED_ASSETS.indexOf(a.assetKey.path.join("/") as (typeof WATCHED_ASSETS)[number]) -
          WATCHED_ASSETS.indexOf(b.assetKey.path.join("/") as (typeof WATCHED_ASSETS)[number]),
      )
      .map((node) => {
      const [last] = node.assetMaterializations;
      return {
        key: node.assetKey.path.join("/"),
        materializedAt: last === undefined ? null : Number(last.timestamp),
        metadata: Object.fromEntries(
          (last?.metadataEntries ?? [])
            .filter((entry) => entry.intValue !== undefined)
            .map((entry) => [entry.label, entry.intValue as number]),
        ),
      };
    }),
  };
}

/** Lance un job manuel ; rend l'identifiant de l'exécution créée. */
export async function launchJob(
  post: Post,
  repository: RepositoryRef,
  jobName: string,
): Promise<string> {
  if (!(LAUNCHABLE_JOBS as readonly string[]).includes(jobName)) {
    throw new Error(`${jobName} ne se lance pas depuis la console.`);
  }
  const data = await request<{ launchRun: Failure & { run?: { runId: string } } }>(
    post,
    LAUNCH_MUTATION,
    // runConfigData vide : les jobs du pipeline n'ont pas de configuration à fournir.
    { params: { selector: { ...repository, jobName }, runConfigData: {} } },
  );
  failIfError(data.launchRun, "LaunchRunSuccess");
  return data.launchRun.run!.runId;
}
