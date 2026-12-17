import { describe, expect, it, vi } from "vitest";
import { fetchOverview, LAUNCHABLE_JOBS, launchJob, type Post } from "./dagster";

// Réponses de l'API GraphQL de Dagster (1.13), réduites aux champs demandés. Les formes ont
// été relevées sur un serveur Dagster local.
const OVERVIEW = {
  repositoriesOrError: {
    __typename: "RepositoryConnection",
    nodes: [
      {
        name: "__repository__",
        location: { name: "pqcobs_pipeline.definitions" },
        jobs: [
          { name: "__ASSET_JOB" },
          { name: "build_warehouse" },
          { name: "crate_scan_job" },
          { name: "refresh_population" },
        ],
        schedules: [
          { name: "weekly_refresh", scheduleState: { status: "RUNNING" } },
          { name: "weekly_warehouse", scheduleState: { status: "STOPPED" } },
        ],
        sensors: [{ name: "scan_sensor", sensorState: { status: "RUNNING" } }],
      },
    ],
  },
  runsOrError: {
    __typename: "Runs",
    results: [
      {
        runId: "run-2",
        jobName: "build_warehouse",
        status: "STARTED",
        startTime: 1_766_000_000.5, // secondes
        endTime: null,
      },
    ],
  },
  // Dagster rend les assets par ordre alphabétique : dashboard_data avant population.
  assetNodes: [
    { assetKey: { path: ["dashboard_data"] }, assetMaterializations: [] },
    {
      assetKey: { path: ["population"] },
      assetMaterializations: [
        {
          timestamp: "1766000000000", // millisecondes, en texte
          metadataEntries: [
            { label: "crates", intValue: 2000 },
            { label: "pending", intValue: 12 },
            { label: "detector" },
          ],
        },
      ],
    },
  ],
};

function answering(data: unknown): Post {
  return vi.fn(async () => ({ data }));
}

describe("fetchOverview", () => {
  it("lit le dépôt de code, ses jobs et l'état de l'automatisation", async () => {
    const overview = await fetchOverview(answering(OVERVIEW));

    expect(overview.repository).toEqual({
      repositoryLocationName: "pqcobs_pipeline.definitions",
      repositoryName: "__repository__",
    });
    // __ASSET_JOB est un job interne de Dagster, pas un job du pipeline.
    expect(overview.jobs).toEqual(["build_warehouse", "crate_scan_job", "refresh_population"]);
    expect(overview.automations).toEqual([
      { kind: "schedule", name: "weekly_refresh", running: true },
      { kind: "schedule", name: "weekly_warehouse", running: false },
      { kind: "sensor", name: "scan_sensor", running: true },
    ]);
  });

  it("lit les exécutions, dates en millisecondes", async () => {
    const overview = await fetchOverview(answering(OVERVIEW));

    expect(overview.runs).toEqual([
      {
        runId: "run-2",
        jobName: "build_warehouse",
        status: "STARTED",
        startedAt: 1_766_000_000_500,
        endedAt: null,
      },
    ]);
  });

  it("lit la dernière matérialisation des assets suivis, dans l'ordre du pipeline", async () => {
    const overview = await fetchOverview(answering(OVERVIEW));

    expect(overview.assets).toEqual([
      { key: "population", materializedAt: 1_766_000_000_000, metadata: { crates: 2000, pending: 12 } },
      { key: "dashboard_data", materializedAt: null, metadata: {} },
    ]);
  });

  it("signale une erreur de l'API au lieu de renvoyer un état vide", async () => {
    const post: Post = vi.fn(async () => ({ errors: [{ message: "Cannot query field" }] }));
    await expect(fetchOverview(post)).rejects.toThrow("Cannot query field");
  });

  it("signale un dépôt de code qui ne se charge pas", async () => {
    const post = answering({
      ...OVERVIEW,
      repositoriesOrError: { __typename: "PythonError", message: "ImportError: boom" },
    });
    await expect(fetchOverview(post)).rejects.toThrow("ImportError: boom");
  });
});

describe("launchJob", () => {
  const repository = {
    repositoryLocationName: "pqcobs_pipeline.definitions",
    repositoryName: "__repository__",
  };

  it("ne propose que les jobs qu'on lance à la main", () => {
    // crate_scan_job porte sur une crate (partition) : c'est le sensor qui le lance.
    expect(LAUNCHABLE_JOBS).toEqual(["refresh_population", "build_warehouse"]);
  });

  it("lance le job demandé dans le dépôt de code, et rend l'identifiant de l'exécution", async () => {
    const post = answering({ launchRun: { __typename: "LaunchRunSuccess", run: { runId: "run-3" } } });

    expect(await launchJob(post, repository, "build_warehouse")).toBe("run-3");
    expect(post).toHaveBeenCalledWith(
      expect.objectContaining({
        variables: {
          params: { selector: { ...repository, jobName: "build_warehouse" }, runConfigData: {} },
        },
      }),
    );
  });

  it("refuse un job qu'on ne lance pas à la main, sans rien envoyer", async () => {
    const post = answering({});
    await expect(launchJob(post, repository, "crate_scan_job")).rejects.toThrow("crate_scan_job");
    expect(post).not.toHaveBeenCalled();
  });

  it("rend le message d'un lancement refusé par Dagster", async () => {
    const post = answering({
      launchRun: { __typename: "PipelineNotFoundError", message: "Could not find Pipeline" },
    });
    await expect(launchJob(post, repository, "build_warehouse")).rejects.toThrow(
      "Could not find Pipeline",
    );
  });
});
