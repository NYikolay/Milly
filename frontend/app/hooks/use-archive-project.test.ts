import { MutationObserver, QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { archiveProject, unarchiveProject } from "~/lib/projects/projects-api";
import { PROJECT_OVERVIEW_QUERY_KEY } from "~/lib/projects/projects-query";
import {
  showProjectArchivedToast,
  showProjectArchiveErrorToast,
  showProjectUnarchivedToast,
  showProjectUnarchiveErrorToast,
} from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import {
  createArchiveProjectMutationOptions,
  createUnarchiveProjectMutationOptions,
} from "./use-archive-project";

vi.mock("~/lib/projects/projects-api", () => ({
  archiveProject: vi.fn(),
  unarchiveProject: vi.fn(),
}));
vi.mock("~/lib/projects/project-toasts", () => ({
  showProjectArchivedToast: vi.fn(),
  showProjectArchiveErrorToast: vi.fn(),
  showProjectUnarchivedToast: vi.fn(),
  showProjectUnarchiveErrorToast: vi.fn(),
}));

const archiveProjectMock = vi.mocked(archiveProject);
const unarchiveProjectMock = vi.mocked(unarchiveProject);
const archivedToastMock = vi.mocked(showProjectArchivedToast);
const archiveErrorToastMock = vi.mocked(showProjectArchiveErrorToast);
const unarchivedToastMock = vi.mocked(showProjectUnarchivedToast);
const unarchiveErrorToastMock = vi.mocked(showProjectUnarchiveErrorToast);

const PROJECT_ID = 10;
const ARCHIVED_AT = "2026-10-01T10:00:00.000Z";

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
  archiveProjectMock.mockReset();
  unarchiveProjectMock.mockReset();
  archivedToastMock.mockReset();
  archiveErrorToastMock.mockReset();
  unarchivedToastMock.mockReset();
  unarchiveErrorToastMock.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("createArchiveProjectMutationOptions", () => {
  it("calls archiveProject with the project id", async () => {
    archiveProjectMock.mockResolvedValue(project({ archived_at: ARCHIVED_AT }));
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    await options.mutationFn(PROJECT_ID);

    expect(archiveProjectMock).toHaveBeenCalledWith(PROJECT_ID);
  });

  it("invokes archiveProject with only the project id through React Query", async () => {
    archiveProjectMock.mockResolvedValue(project({ archived_at: ARCHIVED_AT }));
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    await new MutationObserver(queryClient, options).mutate(PROJECT_ID);

    expect(archiveProjectMock).toHaveBeenCalledWith(PROJECT_ID);
  });

  it("marks the project archived optimistically and returns the previous snapshot", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-10T12:00:00.000Z"));
    const current = [
      project({ id: 1 }),
      project({ id: PROJECT_ID }),
      project({ id: 2 }),
    ];
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, current);
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    const context = await options.onMutate(PROJECT_ID);

    const projects = queryClient.getQueryData<ProjectResponse[]>(
      PROJECT_OVERVIEW_QUERY_KEY,
    );
    expect(projects?.find((item) => item.id === PROJECT_ID)?.archived_at).toBe(
      "2026-11-10T12:00:00.000Z",
    );
    expect(
      projects
        ?.filter((item) => item.id !== PROJECT_ID)
        .map((item) => item.archived_at),
    ).toEqual([null, null]);
    expect(context.previous).toEqual(current);
  });

  it("rolls the cache back and reports an error when archiving fails", async () => {
    const current = [project()];
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, current);
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });
    const context = await options.onMutate(PROJECT_ID);

    options.onError(serverError(), PROJECT_ID, context);

    expect(
      queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      ),
    ).toEqual(current);
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(archiveErrorToastMock).toHaveBeenCalledTimes(1);
    expect(archivedToastMock).not.toHaveBeenCalled();
  });

  it("keeps the optimistic cache and skips the error toast on 404", async () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, [project()]);
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });
    const context = await options.onMutate(PROJECT_ID);

    options.onError(notFoundError(), PROJECT_ID, context);

    const projects = queryClient.getQueryData<ProjectResponse[]>(
      PROJECT_OVERVIEW_QUERY_KEY,
    );
    expect(projects?.[0]?.archived_at).not.toBeNull();
    expect(haptics.notification).not.toHaveBeenCalled();
    expect(archiveErrorToastMock).not.toHaveBeenCalled();
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
  });

  it("replaces the project with the server response on success", () => {
    const other = project({ id: 1, name: "Работа" });
    const updated = project({
      archived_at: ARCHIVED_AT,
      updated_at: "2026-11-10T12:00:00.000Z",
    });
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, [
      other,
      project({ archived_at: "2026-11-10T12:00:00.000Z" }),
    ]);
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    options.onSuccess(updated);

    expect(
      queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      ),
    ).toEqual([other, updated]);
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(archivedToastMock).toHaveBeenCalledTimes(1);
    expect(archiveErrorToastMock).not.toHaveBeenCalled();
  });

  it("invalidates projects, tasks and task series after settling", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createArchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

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

describe("createUnarchiveProjectMutationOptions", () => {
  it("invokes unarchiveProject with only the project id through React Query", async () => {
    unarchiveProjectMock.mockResolvedValue(project({ archived_at: null }));
    const options = createUnarchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    await new MutationObserver(queryClient, options).mutate(PROJECT_ID);

    expect(unarchiveProjectMock).toHaveBeenCalledWith(PROJECT_ID);
  });

  it("calls unarchiveProject and clears archived_at optimistically", async () => {
    unarchiveProjectMock.mockResolvedValue(project({ archived_at: null }));
    const current = [project({ archived_at: ARCHIVED_AT })];
    queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, current);
    const options = createUnarchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    await options.mutationFn(PROJECT_ID);
    const context = await options.onMutate(PROJECT_ID);

    expect(unarchiveProjectMock).toHaveBeenCalledWith(PROJECT_ID);
    const projects = queryClient.getQueryData<ProjectResponse[]>(
      PROJECT_OVERVIEW_QUERY_KEY,
    );
    expect(projects?.[0]?.archived_at).toBeNull();
    expect(context.previous).toEqual(current);
  });

  it("uses the unarchive success and error toasts", () => {
    const options = createUnarchiveProjectMutationOptions({
      queryClient,
      haptics,
    });

    options.onSuccess(project({ archived_at: null }));

    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(unarchivedToastMock).toHaveBeenCalledTimes(1);
    expect(archivedToastMock).not.toHaveBeenCalled();

    options.onError(serverError(), PROJECT_ID, undefined);

    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(unarchiveErrorToastMock).toHaveBeenCalledTimes(1);
    expect(archiveErrorToastMock).not.toHaveBeenCalled();
  });
});
