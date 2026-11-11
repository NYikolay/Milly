import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import {
  PROJECT_OVERVIEW_QUERY_KEY,
  PROJECTS_QUERY_KEY,
  projectDetailQueryKey,
} from "~/lib/projects/projects-query";
import { updateProject } from "~/lib/projects/projects-api";
import { showProjectUpdatedToast } from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createUpdateProjectMutationOptions } from "./use-update-project";

vi.mock("~/lib/projects/projects-api", () => ({ updateProject: vi.fn() }));
vi.mock("~/lib/projects/project-toasts", () => ({
  showProjectUpdatedToast: vi.fn(),
}));

const updateProjectMock = vi.mocked(updateProject);
const showProjectUpdatedToastMock = vi.mocked(showProjectUpdatedToast);

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 7,
    name: "Работа",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#2563EB" },
    progress: { total: 0, completed: 0, remaining: 0 },
    archived_at: null,
    created_at: "2026-11-10T10:00:00.000Z",
    updated_at: "2026-11-10T10:00:00.000Z",
    ...overrides,
  };
}

let queryClient: QueryClient;
let haptics: TelegramHaptics;

beforeEach(() => {
  queryClient = new QueryClient();
  haptics = { impact: vi.fn(), notification: vi.fn(), selection: vi.fn() };
  updateProjectMock.mockReset();
  showProjectUpdatedToastMock.mockReset();
});

describe("createUpdateProjectMutationOptions", () => {
  it("calls PATCH and updates all project caches", async () => {
    const updated = project({ name: "Работа и карьера" });
    updateProjectMock.mockResolvedValue(updated);
    queryClient.setQueryData(PROJECTS_QUERY_KEY, [project()]);
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, [project()]);
    queryClient.setQueryData(projectDetailQueryKey(7), project());
    const onUpdated = vi.fn();
    const options = createUpdateProjectMutationOptions({
      queryClient,
      haptics,
      projectId: 7,
      onUpdated,
      onError: () => undefined,
    });

    await options.mutationFn({ name: "Работа и карьера" });
    options.onSuccess(updated);

    expect(updateProjectMock).toHaveBeenCalledWith(7, {
      name: "Работа и карьера",
    });
    expect(queryClient.getQueryData(projectDetailQueryKey(7))).toEqual(updated);
    expect(queryClient.getQueryData(PROJECTS_QUERY_KEY)).toEqual([updated]);
    expect(queryClient.getQueryData(PROJECT_OVERVIEW_QUERY_KEY)).toEqual([
      updated,
    ]);
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(showProjectUpdatedToastMock).toHaveBeenCalledTimes(1);
    expect(onUpdated).toHaveBeenCalledWith(updated);
  });

  it("keeps absent list caches absent while setting the detail", () => {
    const updated = project({ name: "Работа и карьера" });
    const options = createUpdateProjectMutationOptions({
      queryClient,
      haptics,
      projectId: 7,
      onUpdated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(updated);

    expect(queryClient.getQueryData(projectDetailQueryKey(7))).toEqual(updated);
    expect(queryClient.getQueryData(PROJECTS_QUERY_KEY)).toBeUndefined();
    expect(queryClient.getQueryData(PROJECT_OVERVIEW_QUERY_KEY)).toBeUndefined();
  });

  it("does not invalidate tasks on success", () => {
    const invalidate = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createUpdateProjectMutationOptions({
      queryClient,
      haptics,
      projectId: 7,
      onUpdated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(project());

    expect(invalidate).toHaveBeenCalledWith({ queryKey: PROJECTS_QUERY_KEY });
    expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ["task-series"] });
  });

  it("invalidates projects and details on a 404", () => {
    const onError = vi.fn();
    const invalidate = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createUpdateProjectMutationOptions({
      queryClient,
      haptics,
      projectId: 7,
      onUpdated: vi.fn(),
      onError,
    });
    const error = new ApiError("Not found", {
      status: 404,
      code: "not_found",
      requestId: "test",
    });

    options.onError(error);

    expect(invalidate).toHaveBeenCalledWith({ queryKey: PROJECTS_QUERY_KEY });
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: projectDetailQueryKey(7),
    });
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onError).toHaveBeenCalledWith(error);
  });

  it("reports non-404 errors without invalidating caches", () => {
    const onError = vi.fn();
    const invalidate = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createUpdateProjectMutationOptions({
      queryClient,
      haptics,
      projectId: 7,
      onUpdated: vi.fn(),
      onError,
    });
    const error = new ApiError("Conflict", {
      status: 409,
      code: "conflict",
      requestId: "test",
    });

    options.onError(error);

    expect(invalidate).not.toHaveBeenCalled();
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onError).toHaveBeenCalledWith(error);
  });
});
