import { MutationObserver, QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { deleteProject } from "~/lib/projects/projects-api";
import { PROJECT_OVERVIEW_QUERY_KEY } from "~/lib/projects/projects-query";
import { showProjectDeletedToast } from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createDeleteProjectMutationOptions } from "./use-delete-project";

vi.mock("~/lib/projects/projects-api", () => ({ deleteProject: vi.fn() }));
vi.mock("~/lib/projects/project-toasts", () => ({
  showProjectDeletedToast: vi.fn(),
}));

const deleteProjectMock = vi.mocked(deleteProject);
const deletedToastMock = vi.mocked(showProjectDeletedToast);
const onDeleted = vi.fn<() => void>();

const PROJECT_ID = 10;

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: PROJECT_ID,
    name: "Дом",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#007AFF" },
    progress: { total: 10, completed: 4, remaining: 6 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

function serverError(): ApiError {
  return new ApiError("Server error", {
    status: 500,
    code: "internal_error",
    requestId: "test",
  });
}

function notFoundError(): ApiError {
  return new ApiError("Not found", {
    status: 404,
    code: "not_found",
    requestId: "test",
  });
}

let queryClient: QueryClient;
let haptics: TelegramHaptics;

beforeEach(() => {
  queryClient = new QueryClient();
  haptics = { impact: vi.fn(), notification: vi.fn(), selection: vi.fn() };
  onDeleted.mockReset();
  deleteProjectMock.mockReset();
  deletedToastMock.mockReset();
});

function createOptions() {
  return createDeleteProjectMutationOptions({
    queryClient,
    haptics,
    onDeleted,
  });
}

describe("createDeleteProjectMutationOptions", () => {
  it("calls deleteProject with the project id", async () => {
    deleteProjectMock.mockResolvedValue(undefined);
    const options = createOptions();

    await options.mutationFn(PROJECT_ID);

    expect(deleteProjectMock).toHaveBeenCalledWith(PROJECT_ID);
  });

  it("invokes deleteProject with only the project id through React Query", async () => {
    deleteProjectMock.mockResolvedValue(undefined);
    const options = createOptions();

    await new MutationObserver(queryClient, options).mutate(PROJECT_ID);

    expect(deleteProjectMock).toHaveBeenCalledWith(PROJECT_ID);
  });

  it("removes the project from the overview optimistically and returns the previous snapshot", async () => {
    const current = [
      project({ id: 1 }),
      project({ id: PROJECT_ID }),
      project({ id: 2 }),
    ];
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, current);
    const options = createOptions();

    const context = await options.onMutate(PROJECT_ID);

    const projects = queryClient.getQueryData<ProjectResponse[]>(
      PROJECT_OVERVIEW_QUERY_KEY,
    );
    expect(projects?.map((item) => item.id)).toEqual([1, 2]);
    expect(context.previous).toEqual(current);
  });

  it("rolls the cache back and reports an error when deletion fails", async () => {
    const current = [project({ id: 1 }), project()];
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, current);
    const options = createOptions();
    const context = await options.onMutate(PROJECT_ID);

    options.onError(serverError(), PROJECT_ID, context);

    expect(
      queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      ),
    ).toEqual(current);
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(deletedToastMock).not.toHaveBeenCalled();
    expect(onDeleted).not.toHaveBeenCalled();
  });

  it("treats a 404 as a successful deletion", async () => {
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, [
      project({ id: 1 }),
      project(),
    ]);
    const options = createOptions();
    const context = await options.onMutate(PROJECT_ID);

    options.onError(notFoundError(), PROJECT_ID, context);

    const projects = queryClient.getQueryData<ProjectResponse[]>(
      PROJECT_OVERVIEW_QUERY_KEY,
    );
    expect(projects?.map((item) => item.id)).toEqual([1]);
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(deletedToastMock).toHaveBeenCalledTimes(1);
    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("finishes deletion on success", () => {
    const options = createOptions();

    options.onSuccess();

    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(deletedToastMock).toHaveBeenCalledTimes(1);
    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("invalidates projects, tasks and task series after settling", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createOptions();

    options.onSettled();

    expect(invalidateQueries).toHaveBeenCalledTimes(3);
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["task-series"],
    });
  });
});
