import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import type { TaskTarget } from "~/lib/tasks/task-target";
import {
  showTaskDeletedToast,
  showTasksDeletedToast,
} from "~/lib/tasks/task-toasts";
import {
  completeTask,
  completeTaskOccurrence,
  deleteTask,
  deleteTaskOccurrence,
  fetchTask,
  fetchTaskOccurrence,
  uncompleteTask,
} from "~/lib/tasks/tasks-api";
import type { TaskDeleteScope, TaskResponse } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import {
  createDeleteTaskMutationOptions,
  createTaskDetailQueryOptions,
  createToggleTaskDetailMutationOptions,
} from "./use-task-detail";

vi.mock("~/lib/tasks/tasks-api", () => ({
  completeTask: vi.fn(),
  completeTaskOccurrence: vi.fn(),
  deleteTask: vi.fn(),
  deleteTaskOccurrence: vi.fn(),
  fetchTask: vi.fn(),
  fetchTaskOccurrence: vi.fn(),
  uncompleteTask: vi.fn(),
}));
vi.mock("~/lib/tasks/task-toasts", () => ({
  showTaskCreatedToast: vi.fn(),
  showTaskDeletedToast: vi.fn(),
  showTasksDeletedToast: vi.fn(),
}));

const completeTaskMock = vi.mocked(completeTask);
const completeOccurrenceMock = vi.mocked(completeTaskOccurrence);
const deleteTaskMock = vi.mocked(deleteTask);
const deleteOccurrenceMock = vi.mocked(deleteTaskOccurrence);
const fetchTaskMock = vi.mocked(fetchTask);
const fetchOccurrenceMock = vi.mocked(fetchTaskOccurrence);
const uncompleteTaskMock = vi.mocked(uncompleteTask);
const taskDeletedToastMock = vi.mocked(showTaskDeletedToast);
const tasksDeletedToastMock = vi.mocked(showTasksDeletedToast);

const TASK_ID = 1;
const TARGET: TaskTarget = { kind: "task", taskId: TASK_ID };
const OCCURRENCE_TARGET: TaskTarget = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
};
const queryKey = taskDetailQueryKey(TARGET);
const occurrenceQueryKey = taskDetailQueryKey(OCCURRENCE_TARGET);

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: TASK_ID,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-06",
    due_time: "11:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-06T08:00:00.000Z",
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
    created_at: "2026-11-06T07:00:00.000Z",
    updated_at: "2026-11-06T07:00:00.000Z",
    ...overrides,
  };
}

function occurrenceTask(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return task({
    id: null,
    series_id: 7,
    occurrence_on: "2026-11-06",
    is_virtual: true,
    ...overrides,
  });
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
  completeTaskMock.mockReset();
  completeOccurrenceMock.mockReset();
  deleteTaskMock.mockReset();
  deleteOccurrenceMock.mockReset();
  fetchTaskMock.mockReset();
  fetchOccurrenceMock.mockReset();
  uncompleteTaskMock.mockReset();
  taskDeletedToastMock.mockReset();
  tasksDeletedToastMock.mockReset();
});

function getQueryFn(options: { queryFn?: unknown }) {
  const queryFn = options.queryFn;

  if (typeof queryFn !== "function") {
    throw new Error("queryFn is missing");
  }

  return queryFn as (context: { signal: AbortSignal }) => Promise<unknown>;
}

describe("createTaskDetailQueryOptions", () => {
  it("fetches a persisted task by id", async () => {
    const signal = new AbortController().signal;
    fetchTaskMock.mockResolvedValue(task());
    const options = createTaskDetailQueryOptions(TARGET);

    expect(options.queryKey).toEqual(queryKey);
    await getQueryFn(options)({ signal });

    expect(fetchTaskMock).toHaveBeenCalledWith(TASK_ID, signal);
  });

  it("fetches a virtual task through the occurrence endpoint", async () => {
    const signal = new AbortController().signal;
    fetchOccurrenceMock.mockResolvedValue(occurrenceTask());
    const options = createTaskDetailQueryOptions(OCCURRENCE_TARGET);

    expect(options.queryKey).toEqual(occurrenceQueryKey);
    await getQueryFn(options)({ signal });

    expect(fetchOccurrenceMock).toHaveBeenCalledWith(
      7,
      "2026-11-06",
      signal,
    );
  });
});

describe("createToggleTaskDetailMutationOptions", () => {
  it("snapshots and optimistically completes the detail task", async () => {
    const current = task();
    queryClient.setQueryData(queryKey, current);
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
    });

    const context = await options.onMutate({
      target: TARGET,
      nextCompleted: true,
    });

    expect(context.previous).toBe(current);
    expect(haptics.selection).toHaveBeenCalledTimes(1);
    expect(
      queryClient.getQueryData<TaskResponse>(queryKey)?.completed_at,
    ).toEqual(expect.any(String));
  });

  it("optimistically uncompletes the detail task", async () => {
    const current = task({ completed_at: "2026-11-06T09:00:00.000Z" });
    queryClient.setQueryData(queryKey, current);
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
    });

    await options.onMutate({ target: TARGET, nextCompleted: false });

    expect(
      queryClient.getQueryData<TaskResponse>(queryKey)?.completed_at,
    ).toBeNull();
  });

  it("completes a virtual occurrence through the occurrence endpoint", async () => {
    const updated = occurrenceTask({
      id: 99,
      is_virtual: false,
      completed_at: "2026-11-06T10:00:00.000Z",
    });
    completeOccurrenceMock.mockResolvedValue(updated);
    queryClient.setQueryData(occurrenceQueryKey, occurrenceTask());
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
    });

    const result = await options.mutationFn({
      target: OCCURRENCE_TARGET,
      nextCompleted: true,
    });
    options.onSuccess(result);

    expect(completeOccurrenceMock).toHaveBeenCalledWith(7, "2026-11-06");
    expect(completeTaskMock).not.toHaveBeenCalled();
    expect(queryClient.getQueryData<TaskResponse>(occurrenceQueryKey)).toEqual(
      updated,
    );
  });

  it("uncompletes a persisted occurrence by its task id", async () => {
    const cached = occurrenceTask({
      id: 77,
      is_virtual: false,
      completed_at: "2026-11-06T10:00:00.000Z",
    });
    uncompleteTaskMock.mockResolvedValue({ ...cached, completed_at: null });
    queryClient.setQueryData(occurrenceQueryKey, cached);
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
    });

    await options.mutationFn({
      target: OCCURRENCE_TARGET,
      nextCompleted: false,
    });

    expect(uncompleteTaskMock).toHaveBeenCalledWith(77);
    expect(completeOccurrenceMock).not.toHaveBeenCalled();
  });

  it("does not uncomplete a virtual occurrence", async () => {
    queryClient.setQueryData(occurrenceQueryKey, occurrenceTask());
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
    });

    await expect(
      options.mutationFn({
        target: OCCURRENCE_TARGET,
        nextCompleted: false,
      }),
    ).rejects.toThrow("Cannot uncomplete a virtual task");
    expect(uncompleteTaskMock).not.toHaveBeenCalled();
  });

  it("restores the snapshot and reports an error", async () => {
    const current = task();
    queryClient.setQueryData(queryKey, current);
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
    });
    const context = await options.onMutate({
      target: TARGET,
      nextCompleted: true,
    });

    options.onError(
      new Error("failed"),
      { target: TARGET, nextCompleted: true },
      context,
    );

    expect(queryClient.getQueryData(queryKey)).toEqual(current);
    expect(haptics.notification).toHaveBeenCalledWith("error");
  });

  it("invalidates the detail key on a 404", () => {
    queryClient.setQueryData(occurrenceQueryKey, occurrenceTask());
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
    });

    options.onError(
      new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
      { target: OCCURRENCE_TARGET, nextCompleted: true },
      undefined,
    );

    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: occurrenceQueryKey,
    });
    expect(haptics.notification).toHaveBeenCalledWith("error");
  });

  it("invalidates tasks and projects after settling", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createToggleTaskDetailMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
    });

    options.onSettled();

    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["projects"] });
  });
});

describe("createDeleteTaskMutationOptions", () => {
  it("deletes a one-off task without a scope", async () => {
    deleteTaskMock.mockResolvedValue(undefined);
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: false,
      onDeleted: vi.fn(),
    });

    await options.mutationFn();

    expect(deleteTaskMock).toHaveBeenCalledWith(TASK_ID);
  });

  it("passes every scope when deleting a series task", async () => {
    deleteTaskMock.mockResolvedValue(undefined);
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });
    const scopes: TaskDeleteScope[] = [
      "this",
      "this_and_following",
      "all",
    ];

    for (const scope of scopes) {
      await options.mutationFn(scope);
    }

    expect(deleteTaskMock).toHaveBeenNthCalledWith(1, TASK_ID, "this");
    expect(deleteTaskMock).toHaveBeenNthCalledWith(
      2,
      TASK_ID,
      "this_and_following",
    );
    expect(deleteTaskMock).toHaveBeenNthCalledWith(3, TASK_ID, "all");
  });

  it("requires a scope for a series task", async () => {
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });

    await expect(options.mutationFn()).rejects.toThrow(
      "Deletion scope is required for a series task",
    );
    expect(deleteTaskMock).not.toHaveBeenCalled();
  });

  it("deletes an occurrence through the scoped occurrence endpoint", async () => {
    deleteOccurrenceMock.mockResolvedValue(undefined);
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });
    const scopes: TaskDeleteScope[] = [
      "this",
      "this_and_following",
      "all",
    ];

    for (const scope of scopes) {
      await options.mutationFn(scope);
    }

    expect(deleteOccurrenceMock).toHaveBeenNthCalledWith(
      1,
      7,
      "2026-11-06",
      "this",
    );
    expect(deleteOccurrenceMock).toHaveBeenNthCalledWith(
      2,
      7,
      "2026-11-06",
      "this_and_following",
    );
    expect(deleteOccurrenceMock).toHaveBeenNthCalledWith(
      3,
      7,
      "2026-11-06",
      "all",
    );
    expect(deleteTaskMock).not.toHaveBeenCalled();
  });

  it("requires a scope for an occurrence", async () => {
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });

    await expect(options.mutationFn()).rejects.toThrow(
      "Deletion scope is required for a series task",
    );
    expect(deleteOccurrenceMock).not.toHaveBeenCalled();
  });

  it("removes the detail query and reports success on delete", () => {
    const onDeleted = vi.fn();
    queryClient.setQueryData(queryKey, task());
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: false,
      onDeleted,
    });
    const removeQueries = vi.spyOn(queryClient, "removeQueries");
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);

    options.onSuccess();

    expect(removeQueries).toHaveBeenCalledWith({ queryKey });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["tasks"] });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["task-series"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(taskDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(tasksDeletedToastMock).not.toHaveBeenCalled();
    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("removes the occurrence detail query on delete", () => {
    const onDeleted = vi.fn();
    queryClient.setQueryData(occurrenceQueryKey, occurrenceTask());
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: OCCURRENCE_TARGET,
      isSeries: true,
      onDeleted,
    });
    const removeQueries = vi.spyOn(queryClient, "removeQueries");

    options.onSuccess(undefined, "all");

    expect(removeQueries).toHaveBeenCalledWith({
      queryKey: occurrenceQueryKey,
    });
    expect(tasksDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("shows the single-task toast for scope=this", () => {
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });

    options.onSuccess(undefined, "this");

    expect(taskDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(tasksDeletedToastMock).not.toHaveBeenCalled();
  });

  it("shows the plural toast for this_and_following", () => {
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });

    options.onSuccess(undefined, "this_and_following");

    expect(tasksDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(taskDeletedToastMock).not.toHaveBeenCalled();
  });

  it("shows the plural toast for all", () => {
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted: vi.fn(),
    });

    options.onSuccess(undefined, "all");

    expect(tasksDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(taskDeletedToastMock).not.toHaveBeenCalled();
  });

  it("treats 404 as a successful deletion", () => {
    const onDeleted = vi.fn();
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted,
    });

    options.onError(
      new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
      "all",
    );

    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(tasksDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("treats a one-off 404 as a successful deletion", () => {
    const onDeleted = vi.fn();
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: false,
      onDeleted,
    });

    options.onError(
      new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    );

    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(taskDeletedToastMock).toHaveBeenCalledTimes(1);
    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("keeps the detail query on other delete failures", () => {
    const onDeleted = vi.fn();
    queryClient.setQueryData(queryKey, task());
    const options = createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target: TARGET,
      isSeries: true,
      onDeleted,
    });
    const removeQueries = vi.spyOn(queryClient, "removeQueries");

    options.onError(
      new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      "this_and_following",
    );

    expect(removeQueries).not.toHaveBeenCalled();
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(taskDeletedToastMock).not.toHaveBeenCalled();
    expect(tasksDeletedToastMock).not.toHaveBeenCalled();
    expect(onDeleted).not.toHaveBeenCalled();
  });
});
