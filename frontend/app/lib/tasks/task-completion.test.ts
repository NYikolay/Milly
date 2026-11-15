import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";

import {
  applyCompletionFields,
  findTaskByTarget,
  replaceTaskInList,
  sameTaskTarget,
} from "./completion-cache";
import {
  completeTask,
  completeTaskOccurrence,
  uncompleteTask,
} from "./tasks-api";
import {
  UNCOMPLETE_VIRTUAL_TASK_ERROR,
  completeTaskTarget,
  createTaskCompletionMutationOptions,
  uncompleteTaskTarget,
  type TaskCompletionHaptics,
} from "./task-completion";
import type { TaskTarget } from "./task-target";
import type { TaskResponse } from "./types";

vi.mock("./tasks-api", () => ({
  completeTask: vi.fn(),
  completeTaskOccurrence: vi.fn(),
  uncompleteTask: vi.fn(),
}));

interface ListData {
  items: TaskResponse[];
}

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-08",
    due_time: "11:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-08T08:00:00.000Z",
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
    created_at: "2026-11-08T07:00:00.000Z",
    updated_at: "2026-11-08T07:00:00.000Z",
    ...overrides,
  };
}

const OCCURRENCE_TARGET: TaskTarget = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-08",
};
const TASK_TARGET: TaskTarget = { kind: "task", taskId: 1 };

function virtualTask(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return task({
    id: null,
    series_id: 7,
    occurrence_on: "2026-11-08",
    ...overrides,
  });
}

const queryKey = ["tasks", "test"] as const;

let queryClient: QueryClient;
let haptics: TaskCompletionHaptics;

beforeEach(() => {
  queryClient = new QueryClient();
  haptics = { selection: vi.fn(), notification: vi.fn() };
  vi.mocked(completeTask).mockReset();
  vi.mocked(completeTaskOccurrence).mockReset();
  vi.mocked(uncompleteTask).mockReset();
});

function createOptions(onPastDueError?: () => void) {
  return createTaskCompletionMutationOptions<ListData>({
    queryClient,
    haptics,
    queryKey,
    onPastDueError,
    findTask: (data, target) => findTaskByTarget(data?.items ?? [], target),
    applyOptimistic: (data, target, completedAt) =>
      data
        ? {
            items: data.items.map((item) =>
              sameTaskTarget(item, target)
                ? applyCompletionFields(item, completedAt)
                : item,
            ),
          }
        : data,
    applySuccess: (data, updatedTask) =>
      data
        ? { items: replaceTaskInList(data.items, updatedTask) }
        : data,
  });
}

describe("completeTaskTarget", () => {
  it("completes a persisted task through the task endpoint", async () => {
    vi.mocked(completeTask).mockResolvedValue(task());

    await completeTaskTarget({ kind: "task", taskId: 5 });

    expect(completeTask).toHaveBeenCalledWith(5);
    expect(completeTaskOccurrence).not.toHaveBeenCalled();
  });

  it("completes a virtual occurrence through the occurrence endpoint", async () => {
    vi.mocked(completeTaskOccurrence).mockResolvedValue(task());

    await completeTaskTarget(OCCURRENCE_TARGET);

    expect(completeTaskOccurrence).toHaveBeenCalledWith(7, "2026-11-08");
    expect(completeTask).not.toHaveBeenCalled();
  });
});

describe("uncompleteTaskTarget", () => {
  it("uncompletes a persisted task by its id", async () => {
    vi.mocked(uncompleteTask).mockResolvedValue(task());

    await uncompleteTaskTarget(TASK_TARGET, { id: 1 });

    expect(uncompleteTask).toHaveBeenCalledWith(1);
  });

  it("uncompletes a persisted occurrence by the task id", async () => {
    vi.mocked(uncompleteTask).mockResolvedValue(task());

    await uncompleteTaskTarget(OCCURRENCE_TARGET, { id: 42 });

    expect(uncompleteTask).toHaveBeenCalledWith(42);
  });

  it("rejects a virtual task without a request", async () => {
    await expect(
      uncompleteTaskTarget(OCCURRENCE_TARGET, { id: null }),
    ).rejects.toThrow(UNCOMPLETE_VIRTUAL_TASK_ERROR);

    expect(uncompleteTask).not.toHaveBeenCalled();
  });
});

describe("createTaskCompletionMutationOptions", () => {
  it("optimistically completes a persisted task, rolls back and reports haptics", async () => {
    const data: ListData = { items: [task()] };
    queryClient.setQueryData(queryKey, data);
    const options = createOptions();

    const context = await options.onMutate({
      target: TASK_TARGET,
      nextCompleted: true,
    });

    expect(context.previous).toBe(data);
    expect(haptics.selection).toHaveBeenCalledTimes(1);
    expect(
      queryClient.getQueryData<ListData>(queryKey)?.items[0].completed_at,
    ).toEqual(expect.any(String));

    options.onError(
      new Error("failed"),
      { target: TASK_TARGET, nextCompleted: true },
      context,
    );

    expect(queryClient.getQueryData(queryKey)).toEqual(data);
    expect(haptics.notification).toHaveBeenCalledWith("error");
  });

  it("optimistically completes a virtual occurrence without inventing an id", async () => {
    const data: ListData = { items: [virtualTask()] };
    queryClient.setQueryData(queryKey, data);
    const options = createOptions();

    await options.onMutate({
      target: OCCURRENCE_TARGET,
      nextCompleted: true,
    });

    const optimistic = queryClient.getQueryData<ListData>(queryKey)?.items[0];

    expect(optimistic?.id).toBeNull();
    expect(optimistic?.completed_at).toEqual(expect.any(String));
  });

  it("calls onPastDueError for a past-due uncomplete after rollback", async () => {
    const data: ListData = { items: [task()] };
    queryClient.setQueryData(queryKey, data);
    const onPastDueError = vi.fn();
    const options = createOptions(onPastDueError);
    const context = await options.onMutate({
      target: TASK_TARGET,
      nextCompleted: false,
    });

    options.onError(
      new ApiError("Task due date is in the past", {
        status: 400,
        code: "bad_request",
        requestId: "request-1",
      }),
      { target: TASK_TARGET, nextCompleted: false },
      context,
    );

    expect(queryClient.getQueryData(queryKey)).toEqual(data);
    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onPastDueError).toHaveBeenCalledTimes(1);
  });

  it("does not call onPastDueError for a generic failure", async () => {
    const data: ListData = { items: [task()] };
    queryClient.setQueryData(queryKey, data);
    const onPastDueError = vi.fn();
    const options = createOptions(onPastDueError);
    const context = await options.onMutate({
      target: TASK_TARGET,
      nextCompleted: false,
    });

    options.onError(
      new Error("request failed"),
      { target: TASK_TARGET, nextCompleted: false },
      context,
    );

    expect(onPastDueError).not.toHaveBeenCalled();
  });

  it("replaces the persisted task with the server response on success", () => {
    const data: ListData = { items: [task()] };
    queryClient.setQueryData(queryKey, data);
    const options = createOptions();
    const updated = task({ completed_at: "2026-11-08T10:00:00.000Z" });

    options.onSuccess(updated);

    expect(queryClient.getQueryData<ListData>(queryKey)?.items[0]).toEqual(
      updated,
    );
    expect(haptics.notification).toHaveBeenCalledWith("success");
  });

  it("replaces a virtual occurrence with the persisted response on success", () => {
    const data: ListData = { items: [virtualTask(), task({ id: 2 })] };
    queryClient.setQueryData(queryKey, data);
    const options = createOptions();
    const updated = task({
      id: 42,
      series_id: 7,
      occurrence_on: "2026-11-08",
      completed_at: "2026-11-08T10:00:00.000Z",
    });

    options.onSuccess(updated);

    const next = queryClient.getQueryData<ListData>(queryKey);

    expect(next?.items[0]).toEqual(updated);
    expect(next?.items[1]).toBe(data.items[1]);
  });

  it("calls task endpoints for persisted tasks", async () => {
    vi.mocked(completeTask).mockResolvedValue(task());
    vi.mocked(uncompleteTask).mockResolvedValue(task());
    queryClient.setQueryData(queryKey, { items: [task({ id: 5 })] });
    const options = createOptions();

    await options.mutationFn({
      target: { kind: "task", taskId: 5 },
      nextCompleted: true,
    });
    await options.mutationFn({
      target: { kind: "task", taskId: 5 },
      nextCompleted: false,
    });

    expect(completeTask).toHaveBeenCalledWith(5);
    expect(uncompleteTask).toHaveBeenCalledWith(5);
    expect(completeTaskOccurrence).not.toHaveBeenCalled();
  });

  it("calls the occurrence endpoint to complete a virtual task", async () => {
    vi.mocked(completeTaskOccurrence).mockResolvedValue(task());
    queryClient.setQueryData(queryKey, { items: [virtualTask()] });
    const options = createOptions();

    await options.mutationFn({
      target: OCCURRENCE_TARGET,
      nextCompleted: true,
    });

    expect(completeTaskOccurrence).toHaveBeenCalledWith(7, "2026-11-08");
    expect(completeTask).not.toHaveBeenCalled();
  });

  it("does not request an uncomplete for a virtual task", async () => {
    queryClient.setQueryData(queryKey, { items: [virtualTask()] });
    const options = createOptions();

    await expect(
      options.mutationFn({
        target: OCCURRENCE_TARGET,
        nextCompleted: false,
      }),
    ).rejects.toThrow(UNCOMPLETE_VIRTUAL_TASK_ERROR);

    expect(uncompleteTask).not.toHaveBeenCalled();
  });

  it("invalidates tasks and projects, not task-series, after settling", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createOptions();

    options.onSettled();

    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["tasks"],
    });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: ["task-series"],
    });
  });
});
