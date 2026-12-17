import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConsoleApp } from "./ConsoleApp";
import type { Post } from "./dagster";

const OVERVIEW = {
  repositoriesOrError: {
    __typename: "RepositoryConnection",
    nodes: [
      {
        name: "__repository__",
        location: { name: "pqcobs_pipeline.definitions" },
        jobs: [{ name: "build_warehouse" }, { name: "crate_scan_job" }, { name: "refresh_population" }],
        schedules: [],
        sensors: [],
      },
    ],
  },
  runsOrError: { __typename: "Runs", results: [] },
  assetNodes: [],
};

// Un faux Dagster : répond à l'état, et enregistre les lancements.
function fakeDagster(): Post {
  return vi.fn(async (request: { query: string }) =>
    request.query.includes("launchRun")
      ? { data: { launchRun: { __typename: "LaunchRunSuccess", run: { runId: "run-9" } } } }
      : { data: OVERVIEW },
  );
}

const launches = (post: Post) =>
  vi.mocked(post).mock.calls.filter(([request]) => request.query.includes("launchRun"));

describe("ConsoleApp", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("propose de lancer les jobs manuels, pas celui des scans", async () => {
    render(<ConsoleApp post={fakeDagster()} />);

    expect(await screen.findByRole("button", { name: /refresh_population/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /build_warehouse/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /crate_scan_job/ })).toBeNull();
  });

  it("lance un job après confirmation", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const post = fakeDagster();
    render(<ConsoleApp post={post} />);

    fireEvent.click(await screen.findByRole("button", { name: /build_warehouse/ }));

    await waitFor(() => expect(launches(post)).toHaveLength(1));
    expect(await screen.findByText(/run-9/)).toBeTruthy();
  });

  it("ne lance rien si la confirmation est refusée", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const post = fakeDagster();
    render(<ConsoleApp post={post} />);

    fireEvent.click(await screen.findByRole("button", { name: /refresh_population/ }));

    expect(launches(post)).toHaveLength(0);
  });

  it("dit clairement quand Dagster ne répond pas", async () => {
    const post: Post = vi.fn(async () => {
      throw new Error("Failed to fetch");
    });
    render(<ConsoleApp post={post} />);

    expect((await screen.findByRole("alert")).textContent).toMatch(/dagster dev/);
  });
});
