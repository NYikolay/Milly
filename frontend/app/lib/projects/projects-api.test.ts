import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "~/lib/api/client";
import {
  archiveProject,
  createProject,
  deleteProject,
  fetchProject,
  fetchProjectOverview,
  fetchProjects,
  unarchiveProject,
  updateProject,
} from "./projects-api";
import type { ProjectResponse } from "./types";

vi.mock("~/lib/api/client", () => ({ apiRequest: vi.fn() }));

const apiRequestMock = vi.mocked(apiRequest);

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "Личное",
    description: null,
    icon: "leaf",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#007AFF" },
    progress: { total: 0, completed: 0, remaining: 0 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

beforeEach(() => apiRequestMock.mockReset());

describe("fetchProjects", () => {
  it("returns items from GET /projects?limit=100", async () => {
    const item = project();
    apiRequestMock.mockResolvedValue({ items: [item], next_cursor: null });

    await expect(fetchProjects()).resolves.toEqual([item]);
    expect(apiRequestMock).toHaveBeenCalledWith("/projects?limit=100", {
      signal: undefined,
    });
  });
});

describe("fetchProjectOverview", () => {
  it("fetches active and archived projects for the overview", async () => {
    const item = project();
    apiRequestMock.mockResolvedValue({ items: [item], next_cursor: null });

    await expect(fetchProjectOverview()).resolves.toEqual([item]);
    expect(apiRequestMock).toHaveBeenCalledWith(
      "/projects?limit=100&include_archived=true",
      { signal: undefined },
    );
  });
});

describe("createProject", () => {
  it("posts the project payload and returns the created project", async () => {
    const created = project({ id: 11, name: "Работа" });
    apiRequestMock.mockResolvedValue(created);
    const input = {
      name: "Работа",
      description: "Рабочие задачи",
      color_id: 4,
      icon: "briefcase",
    };

    await expect(createProject(input)).resolves.toEqual(created);
    expect(apiRequestMock).toHaveBeenCalledWith("/projects", {
      method: "POST",
      body: input,
      signal: undefined,
    });
  });
});

describe("fetchProject", () => {
  it("fetches a single project", async () => {
    apiRequestMock.mockResolvedValue(project());

    await fetchProject(7);

    expect(apiRequestMock).toHaveBeenCalledWith("/projects/7", {
      signal: undefined,
    });
  });
});

describe("updateProject", () => {
  it("updates a project with PATCH", async () => {
    apiRequestMock.mockResolvedValue(project());

    await updateProject(7, { name: "Работа" });

    expect(apiRequestMock).toHaveBeenCalledWith("/projects/7", {
      method: "PATCH",
      body: { name: "Работа" },
      signal: undefined,
    });
  });
});

describe("archiveProject", () => {
  it("archives a project with POST", async () => {
    apiRequestMock.mockResolvedValue(
      project({ archived_at: "2026-11-10T10:00:00.000Z" }),
    );

    await archiveProject(10);

    expect(apiRequestMock).toHaveBeenCalledWith("/projects/10/archive", {
      method: "POST",
      signal: undefined,
    });
  });
});

describe("unarchiveProject", () => {
  it("unarchives a project with POST", async () => {
    apiRequestMock.mockResolvedValue(project({ archived_at: null }));

    await unarchiveProject(10);

    expect(apiRequestMock).toHaveBeenCalledWith("/projects/10/unarchive", {
      method: "POST",
      signal: undefined,
    });
  });
});

describe("deleteProject", () => {
  it("deletes a project with DELETE", async () => {
    apiRequestMock.mockResolvedValue(undefined);

    await expect(deleteProject(10)).resolves.toBeUndefined();
    expect(apiRequestMock).toHaveBeenCalledWith("/projects/10", {
      method: "DELETE",
      signal: undefined,
    });
  });
});
