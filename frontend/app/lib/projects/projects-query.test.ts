import { describe, expect, it, vi } from "vitest";

import { fetchProjectOverview, fetchProjects } from "./projects-api";
import {
  PROJECTS_QUERY_KEY,
  PROJECT_OVERVIEW_QUERY_KEY,
  projectsOverviewQueryOptions,
  projectsQueryOptions,
} from "./projects-query";

vi.mock("./projects-api", () => ({
  fetchProjects: vi.fn(),
  fetchProjectOverview: vi.fn(),
}));

describe("projectsQueryOptions", () => {
  it("uses the shared projects key and fetcher", async () => {
    const projects = [{ id: 1 }];
    vi.mocked(fetchProjects).mockResolvedValue(projects as never);
    const signal = new AbortController().signal;
    const queryFn = projectsQueryOptions.queryFn;

    expect(PROJECTS_QUERY_KEY).toEqual(["projects"]);
    expect(projectsQueryOptions.queryKey).toEqual(PROJECTS_QUERY_KEY);

    if (!queryFn) throw new Error("queryFn is missing");

    await expect(queryFn({ signal } as never)).resolves.toBe(projects);
    expect(fetchProjects).toHaveBeenCalledWith(signal);
  });
});

describe("projectsOverviewQueryOptions", () => {
  it("uses the overview key and fetcher", async () => {
    const project = { id: 1 };
    vi.mocked(fetchProjectOverview).mockResolvedValue([project] as never);

    const signal = new AbortController().signal;
    const queryFn = projectsOverviewQueryOptions.queryFn;

    expect(PROJECT_OVERVIEW_QUERY_KEY).toEqual(["projects", "overview"]);
    expect(projectsOverviewQueryOptions.queryKey).toEqual(
      PROJECT_OVERVIEW_QUERY_KEY,
    );

    if (!queryFn) throw new Error("queryFn is missing");

    await expect(queryFn({ signal } as never)).resolves.toEqual([project]);
    expect(fetchProjectOverview).toHaveBeenCalledWith(signal);
  });
});
