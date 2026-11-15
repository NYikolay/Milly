import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import { showRepeatStoppedToast } from "~/lib/tasks/task-toasts";
import { updateTask, updateTaskOccurrence } from "~/lib/tasks/tasks-api";
import type { TaskResponse } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createUpdateTaskDueMutationOptions } from "./use-update-task-due";

vi.mock("~/lib/tasks/tasks-api", () => ({
  updateTask: vi.fn(),
  updateTaskOccurrence: vi.fn(),
}));
vi.mock("~/lib/tasks/task-toasts", () => ({
  showRepeatStoppedToast: vi.fn(),
}));

const updateTaskMock = vi.mocked(updateTask);
const updateTaskOccurrenceMock = vi.mocked(updateTaskOccurrence);
const stopToastMock = vi.mocked(showRepeatStoppedToast);
const TASK_ID = 42;
const queryKey = taskDetailQueryKey(TASK_ID);
const OCCURRENCE_TARGET = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
} as const;
const occurrenceKey = taskDetailQueryKey(OCCURRENCE_TARGET);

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
  haptics = {
    impact: vi.fn(),
    notification: vi.fn(),
    selection: vi.fn(),
  };
  updateTaskMock.mockReset();
  updateTaskOccurrenceMock.mockReset();
  stopToastMock.mockReset();
});

describe("createUpdateTaskDueMutationOptions", () => {
  it("calls PATCH with the schedule update", async () => {
    updateTaskMock.mockResolvedValue(task());
    const input = {
      due_date: "2026-11-09",
      due_time: "16:00:00",
      all_day: false,
      deadline_at: null,
      repeat: {
        period: "day" as const,
        interval: 1,
        end: { type: "never" as const },
      },
    };
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: vi.fn(),
    });

    await options.mutationFn(input);

    expect(updateTaskMock).toHaveBeenCalledWith(TASK_ID, input);
  });

  it("passes scope=all to PATCH", async () => {
    updateTaskMock.mockResolvedValue(task());
    const input = { due_date: "2026-11-09", due_time: "16:00:00" };
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      scope: "all",
      onUpdated: vi.fn(),
    });

    await options.mutationFn(input);

    expect(updateTaskMock).toHaveBeenCalledWith(TASK_ID, input, "all");
  });

  it("strips all-scope-only fields for scope=this", async () => {
    updateTaskMock.mockResolvedValue(task());
    const input = {
      due_date: "2026-11-09",
      due_time: "16:00:00",
      project_id: 10,
      timezone: "Europe/Moscow",
      deadline_at: "2026-11-09T13:00:00.000Z",
      repeat: { period: "day" as const, interval: 1, end: { type: "never" as const } },
    };
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      scope: "this",
      onUpdated: vi.fn(),
    });

    await options.mutationFn(input);

    expect(updateTaskMock).toHaveBeenCalledWith(
      TASK_ID,
      { due_date: "2026-11-09", due_time: "16:00:00" },
      "this",
    );
  });

  it("shows the repeat-stopped toast when the series repeat is cleared with scope=all", () => {
    const updated = task();
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      scope: "all",
      onUpdated: vi.fn(),
    });

    options.onSuccess(updated, { repeat: null });

    expect(stopToastMock).toHaveBeenCalledTimes(1);
  });

  it("does not show the repeat-stopped toast for a date-only update", () => {
    const updated = task();
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      scope: "all",
      onUpdated: vi.fn(),
    });

    options.onSuccess(updated, { due_date: "2026-11-09" });

    expect(stopToastMock).not.toHaveBeenCalled();
  });

  it("updates the detail cache, invalidates related keys and reports success", () => {
    const updated = task({ title: "Обновлённая задача" });
    const onUpdated = vi.fn();
    queryClient.setQueryData(queryKey, task());
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated,
    });

    options.onSuccess(updated);

    expect(queryClient.getQueryData(queryKey)).toEqual(updated);
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["task-series"],
    });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(onUpdated).toHaveBeenCalledWith(updated);
  });

  it("does not overwrite the current detail when the response has another id", () => {
    const current = task();
    const updated = task({ id: 99 });
    queryClient.setQueryData(queryKey, current);
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated: vi.fn(),
    });

    options.onSuccess(updated);

    expect(queryClient.getQueryData(queryKey)).toEqual(current);
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey });
  });

  it("invalidates the detail on 404 and reports an error", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const onUpdated = vi.fn();
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated,
    });

    options.onError(
      new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    );

    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["task-series"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onUpdated).not.toHaveBeenCalled();
  });

  it("keeps the detail query on other errors", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const onUpdated = vi.fn();
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: TASK_ID,
      onUpdated,
    });

    options.onError(
      new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
    );

    expect(invalidateQueries).not.toHaveBeenCalledWith({ queryKey });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["tasks"],
    });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["task-series"],
    });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onUpdated).not.toHaveBeenCalled();
  });

  it("uses the occurrence endpoint with scope=this", async () => {
    updateTaskOccurrenceMock.mockResolvedValue(
      task({ id: null, series_id: 7, occurrence_on: "2026-11-06" }),
    );
    const onUpdated = vi.fn();
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: OCCURRENCE_TARGET,
      scope: "this",
      onUpdated,
    });

    const updated = await options.mutationFn({ due_date: "2026-11-09" });
    options.onSuccess(updated, { due_date: "2026-11-09" });

    expect(updateTaskOccurrenceMock).toHaveBeenCalledWith(
      7,
      "2026-11-06",
      { due_date: "2026-11-09" },
      "this",
    );
    expect(updateTaskMock).not.toHaveBeenCalled();
    expect(onUpdated).toHaveBeenCalledTimes(1);
  });

  it("removes the occurrence cache when stopping repetition detaches the task", () => {
    const updated = task({
      id: 99,
      series_id: null,
      occurrence_on: null,
    });
    const onUpdated = vi.fn();
    const previous = task({
      id: null,
      series_id: 7,
      occurrence_on: "2026-11-06",
    });
    queryClient.setQueryData(occurrenceKey, previous);
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId: OCCURRENCE_TARGET,
      scope: "all",
      onUpdated,
    });

    options.onSuccess(updated, { repeat: null });

    expect(queryClient.getQueryData(occurrenceKey)).toBeUndefined();
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: occurrenceKey,
    });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(stopToastMock).toHaveBeenCalledTimes(1);
    expect(onUpdated).toHaveBeenCalledWith(updated);
  });
});
