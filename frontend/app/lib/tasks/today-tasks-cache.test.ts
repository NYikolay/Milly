import { describe, expect, it } from "vitest";

import type { TaskTarget } from "./task-target";
import {
  applyTaskCompletion,
  todayProgressQueryKey,
} from "./today-tasks-cache";
import type { TodayTasksData } from "./today-tasks-cache";
import type { TaskResponse } from "./types";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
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

const data: TodayTasksData = {
  tasks: [
    task({ id: 1 }),
    task({ id: 2, completed_at: "2026-11-06T09:00:00.000Z" }),
  ],
  progress: { total: 2, completed: 1, remaining: 1 },
};

const OCCURRENCE_TARGET: TaskTarget = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
};

function virtualData(): TodayTasksData {
  return {
    tasks: [
      task({ id: null, series_id: 7, occurrence_on: "2026-11-06" }),
      task({ id: 2 }),
    ],
    progress: { total: 2, completed: 0, remaining: 2 },
  };
}

describe("todayProgressQueryKey", () => {
  it("stays under the tasks query prefix so invalidations refresh the card", () => {
    const key = todayProgressQueryKey("Europe/Moscow", "2026-11-06");

    expect(key.slice(0, 2)).toEqual(["tasks", "today"]);
    expect(key).toEqual([
      "tasks",
      "today",
      "progress",
      "Europe/Moscow",
      "2026-11-06",
    ]);
  });
});

describe("applyTaskCompletion", () => {
  it("completes a persisted task and increments progress", () => {
    const next = applyTaskCompletion(
      data,
      { kind: "task", taskId: 1 },
      "2026-11-06T10:00:00.000Z",
    );

    expect(next?.tasks[0].completed_at).toBe("2026-11-06T10:00:00.000Z");
    expect(next?.progress).toEqual({
      total: 2,
      completed: 2,
      remaining: 0,
    });
  });

  it("uncompletes a persisted task and decrements progress", () => {
    const next = applyTaskCompletion(data, { kind: "task", taskId: 2 }, null);

    expect(next?.tasks[1].completed_at).toBeNull();
    expect(next?.progress).toEqual({
      total: 2,
      completed: 0,
      remaining: 2,
    });
  });

  it("completes a virtual occurrence by its series and date", () => {
    const next = applyTaskCompletion(
      virtualData(),
      OCCURRENCE_TARGET,
      "2026-11-06T10:00:00.000Z",
    );

    expect(next?.tasks[0].id).toBeNull();
    expect(next?.tasks[0].completed_at).toBe("2026-11-06T10:00:00.000Z");
    expect(next?.tasks[1].completed_at).toBeNull();
    expect(next?.progress).toEqual({
      total: 2,
      completed: 1,
      remaining: 1,
    });
  });

  it("falls back to series and occurrence for a persisted occurrence entry", () => {
    const persistedOccurrence = task({
      id: 42,
      series_id: 7,
      occurrence_on: "2026-11-06",
    });
    const withOccurrence: TodayTasksData = {
      tasks: [persistedOccurrence],
      progress: { total: 1, completed: 0, remaining: 1 },
    };

    const next = applyTaskCompletion(
      withOccurrence,
      OCCURRENCE_TARGET,
      "2026-11-06T10:00:00.000Z",
    );

    expect(next?.tasks[0].completed_at).toBe("2026-11-06T10:00:00.000Z");
    expect(next?.progress.completed).toBe(1);
  });

  it("returns the same data for unknown tasks and no-op transitions", () => {
    expect(
      applyTaskCompletion(data, { kind: "task", taskId: 99 }, null),
    ).toBe(data);
    expect(
      applyTaskCompletion(data, { kind: "task", taskId: 1 }, null),
    ).toBe(data);
    expect(
      applyTaskCompletion(undefined, { kind: "task", taskId: 1 }, null),
    ).toBeUndefined();
  });
});
