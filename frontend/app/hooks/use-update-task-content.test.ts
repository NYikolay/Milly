import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import { updateTask, updateTaskOccurrence } from "~/lib/tasks/tasks-api";
import type { TaskResponse } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createUpdateTaskContentMutationOptions } from "./use-update-task-content";

vi.mock("~/lib/tasks/tasks-api", () => ({
  updateTask: vi.fn(),
  updateTaskOccurrence: vi.fn(),
}));

const updateTaskMock = vi.mocked(updateTask);
const updateTaskOccurrenceMock = vi.mocked(updateTaskOccurrence);
const TASK_ID = 42;
const queryKey = taskDetailQueryKey(TASK_ID);
const OCCURRENCE_TARGET = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
} as const;

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: TASK_ID,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-08",
    due_time: "16:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-08T13:00:00.000Z",
    deadline_at: null,
    repeat: null,
    occurrence_on: null,
    is_virtual: false,
    is_exception: false,
    recurrence_locked: false,
    completed_at: null,
    reminders_enabled: false,
    labels: [],
    reminders: [],
    created_at: "2026-11-08T09:00:00.000Z",
    updated_at: "2026-11-08T09:00:00.000Z",
    ...overrides,
  };
}

let queryClient: QueryClient;
let haptics: TelegramHaptics;

beforeEach(() => {
  queryClient = new QueryClient();
  haptics = { impact: vi.fn(), notification: vi.fn(), selection: vi.fn() };
  updateTaskMock.mockReset();
  updateTaskOccurrenceMock.mockReset();
});

describe("createUpdateTaskContentMutationOptions", () => {
  it("calls PATCH with only title and description", async () => {
    updateTaskMock.mockResolvedValue(task({ title: "Новое" }));
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: () => undefined,
    });

    await options.mutationFn({ title: "Новое", description: null });

    expect(updateTaskMock).toHaveBeenCalledWith(TASK_ID, {
      title: "Новое",
      description: null,
    });
  });

  it("passes scope=this and strips all-scope-only fields", async () => {
    updateTaskMock.mockResolvedValue(task({ title: "Новое" }));
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      scope: "this",
      onUpdated: vi.fn(),
    });

    await options.mutationFn({
      title: "Новое",
      description: null,
      project_id: 10,
      timezone: "Europe/Moscow",
      deadline_at: "2026-11-09T13:00:00.000Z",
      repeat: { period: "day", interval: 1, end: { type: "never" } },
    });

    expect(updateTaskMock).toHaveBeenCalledWith(
      TASK_ID,
      { title: "Новое", description: null },
      "this",
    );
  });

  it("passes scope=all to PATCH", async () => {
    updateTaskMock.mockResolvedValue(task({ title: "Новое" }));
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      scope: "all",
      onUpdated: vi.fn(),
    });

    await options.mutationFn({ title: "Новое", description: null });

    expect(updateTaskMock).toHaveBeenCalledWith(
      TASK_ID,
      { title: "Новое", description: null },
      "all",
    );
  });

  it("updates the detail cache and invalidates task queries", async () => {
    const updated = task({ title: "Новое" });
    queryClient.setQueryData(queryKey, task());
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const onUpdated = vi.fn();
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated,
    });

    options.onSuccess(updated);

    expect(queryClient.getQueryData(queryKey)).toEqual(updated);
    expect(invalidate).toHaveBeenCalledWith({ queryKey });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ["task-series"] });
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(onUpdated).toHaveBeenCalledWith(updated);
  });

  it("does not invalidate project queries", () => {
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: () => undefined,
    });

    options.onSuccess(task());

    const invalidatedRoots = invalidate.mock.calls.map(
      ([filters]) => filters?.queryKey?.[0],
    );

    expect(invalidatedRoots).not.toContain("projects");
  });

  it("does not overwrite the detail cache when the response has another id", () => {
    const current = task();
    const updated = task({ id: 99, title: "Новое" });
    queryClient.setQueryData(queryKey, current);
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: () => undefined,
    });

    options.onSuccess(updated);

    expect(queryClient.getQueryData(queryKey)).toEqual(current);
  });

  it("invalidates details on a 404 and emits an error haptic", () => {
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: () => undefined,
    });

    options.onError(
      new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    );

    expect(invalidate).toHaveBeenCalledWith({ queryKey });
    expect(haptics.notification).toHaveBeenCalledWith("error");
  });

  it("only emits an error haptic for a non-404 error", () => {
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: () => undefined,
    });

    options.onError(
      new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
    );

    expect(invalidate).not.toHaveBeenCalled();
    expect(haptics.notification).toHaveBeenCalledWith("error");
  });

  it("uses the occurrence endpoint with scope=this", async () => {
    updateTaskOccurrenceMock.mockResolvedValue(
      task({ id: null, series_id: 7, occurrence_on: "2026-11-06" }),
    );
    const options = createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId: OCCURRENCE_TARGET,
      scope: "this",
      onUpdated: () => undefined,
    });

    await options.mutationFn({ title: "Новое", description: null });

    expect(updateTaskOccurrenceMock).toHaveBeenCalledWith(
      7,
      "2026-11-06",
      { title: "Новое", description: null },
      "this",
    );
    expect(updateTaskMock).not.toHaveBeenCalled();
  });
});
