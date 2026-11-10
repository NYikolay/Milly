import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { createProject } from "~/lib/projects/projects-api";
import { showProjectCreatedToast } from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createCreateProjectMutationOptions } from "./use-create-project";

vi.mock("~/lib/projects/projects-api", () => ({ createProject: vi.fn() }));
vi.mock("~/lib/projects/project-toasts", () => ({
  showProjectCreatedToast: vi.fn(),
}));

const createProjectMock = vi.mocked(createProject);
const toastMock = vi.mocked(showProjectCreatedToast);

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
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
  createProjectMock.mockReset();
  toastMock.mockReset();
});

describe("createCreateProjectMutationOptions", () => {
  it("posts the project payload", async () => {
    const created = project();
    const input = {
      name: "Работа",
      description: null,
      color_id: 4,
      icon: "briefcase",
    };
    createProjectMock.mockResolvedValue(created);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    await expect(options.mutationFn(input)).resolves.toBe(created);
    expect(createProjectMock).toHaveBeenCalledWith(input);
  });

  it("inserts the created project into both caches and reports success", () => {
    const work = project({ id: 5, name: "Работа" });
    const archived = project({
      id: 1,
      name: "Архив",
      archived_at: "2026-11-09T10:00:00.000Z",
    });
    const created = project({ id: 7, name: "Альфа" });
    const onCreated = vi.fn();
    queryClient.setQueryData(["projects"], [work]);
    queryClient.setQueryData(["projects", "overview"], [archived, work]);
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError: vi.fn(),
    });

    options.onSuccess(created);

    expect(queryClient.getQueryData(["projects"])).toEqual([created, work]);
    expect(queryClient.getQueryData(["projects", "overview"])).toEqual([
      created,
      work,
      archived,
    ]);
    expect(invalidateQueries).toHaveBeenCalledTimes(1);
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(toastMock).toHaveBeenCalledTimes(1);
    expect(onCreated).toHaveBeenCalledWith(created);
  });

  it("leaves absent caches absent and still invalidates projects", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(project());

    expect(queryClient.getQueryData(["projects"])).toBeUndefined();
    expect(queryClient.getQueryData(["projects", "overview"])).toBeUndefined();
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
  });

  it("does not touch tasks or series caches", () => {
    const tasksKey = ["tasks"] as const;
    const seriesKey = ["task-series"] as const;
    queryClient.setQueryData(tasksKey, [{ id: 1 }]);
    queryClient.setQueryData(seriesKey, [{ id: 2 }]);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(project());

    expect(queryClient.getQueryData(tasksKey)).toEqual([{ id: 1 }]);
    expect(queryClient.getQueryData(seriesKey)).toEqual([{ id: 2 }]);
  });

  it("reports an error without touching caches or invalidating", () => {
    const onError = vi.fn();
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    queryClient.setQueryData(["projects"], [project({ id: 5 })]);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError,
    });
    const error = new ApiError("Conflict", {
      status: 409,
      code: "conflict",
      requestId: "test",
    });

    options.onError(error);

    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onError).toHaveBeenCalledWith(error);
    expect(toastMock).not.toHaveBeenCalled();
    expect(invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(["projects"])).toEqual([
      project({ id: 5 }),
    ]);
  });
});
