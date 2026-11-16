import { describe, expect, it } from "vitest";

import {
  applyCompletionFields,
  findTaskByTarget,
  hasCompletionChanged,
  replaceTaskInList,
  sameTask,
  taskKeyForTarget,
} from "./completion-cache";
import type { TaskTarget } from "./task-target";
import type { TaskResponse } from "./types";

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

function virtualTask(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return task({
    id: null,
    series_id: 7,
    occurrence_on: "2026-11-08",
    ...overrides,
  });
}

describe("hasCompletionChanged", () => {
  it("detects only transitions between active and completed", () => {
    expect(hasCompletionChanged(task(), "2026-11-08T10:00:00.000Z")).toBe(true);
    expect(
      hasCompletionChanged(
        task({ completed_at: "2026-11-08T09:00:00.000Z" }),
        null,
      ),
    ).toBe(true);
    expect(hasCompletionChanged(task(), null)).toBe(false);
    expect(
      hasCompletionChanged(
        task({ completed_at: "2026-11-08T09:00:00.000Z" }),
        "2026-11-08T10:00:00.000Z",
      ),
    ).toBe(false);
  });
});

describe("applyCompletionFields", () => {
  it("sets completed_at and updated_at when completing", () => {
    expect(
      applyCompletionFields(task(), "2026-11-08T10:00:00.000Z"),
    ).toMatchObject({
      completed_at: "2026-11-08T10:00:00.000Z",
      updated_at: "2026-11-08T10:00:00.000Z",
    });
  });

  it("clears completed_at and preserves updated_at when uncompleting", () => {
    expect(
      applyCompletionFields(
        task({
          completed_at: "2026-11-08T09:00:00.000Z",
          updated_at: "2026-11-08T09:00:00.000Z",
        }),
        null,
      ),
    ).toMatchObject({
      completed_at: null,
      updated_at: "2026-11-08T09:00:00.000Z",
    });
  });
});

describe("taskKeyForTarget", () => {
  it("builds the same keys as taskKey for both target kinds", () => {
    expect(taskKeyForTarget({ kind: "task", taskId: 42 })).toBe("task:42");
    expect(taskKeyForTarget(OCCURRENCE_TARGET)).toBe(
      "occurrence:7:2026-11-08",
    );
  });
});

describe("sameTask", () => {
  it("compares persisted tasks by id", () => {
    expect(sameTask(task({ id: 1 }), task({ id: 1 }))).toBe(true);
    expect(sameTask(task({ id: 1 }), task({ id: 2 }))).toBe(false);
  });

  it("compares virtual tasks by series and occurrence date", () => {
    expect(sameTask(virtualTask(), virtualTask())).toBe(true);
    expect(
      sameTask(virtualTask(), virtualTask({ occurrence_on: "2026-11-09" })),
    ).toBe(false);
    expect(
      sameTask(virtualTask(), virtualTask({ series_id: 8 })),
    ).toBe(false);
  });

  it("matches a virtual task with its persisted occurrence response", () => {
    expect(
      sameTask(
        virtualTask(),
        task({
          id: 42,
          series_id: 7,
          occurrence_on: "2026-11-08",
        }),
      ),
    ).toBe(true);
  });

  it("never matches tasks without a valid identity", () => {
    expect(sameTask(task({ id: null }), task({ id: null }))).toBe(false);
    expect(
      sameTask(task({ id: null, series_id: 7 }), task({ id: null, series_id: 7 })),
    ).toBe(false);
  });
});

describe("findTaskByTarget", () => {
  it("finds persisted tasks by id", () => {
    const first = task({ id: 1 });
    const second = task({ id: 2 });

    expect(
      findTaskByTarget([first, second], { kind: "task", taskId: 2 }),
    ).toBe(second);
    expect(
      findTaskByTarget([first, second], { kind: "task", taskId: 99 }),
    ).toBeUndefined();
  });

  it("finds virtual tasks by occurrence", () => {
    const virtual = virtualTask();
    const other = task({ id: 2 });

    expect(findTaskByTarget([other, virtual], OCCURRENCE_TARGET)).toBe(virtual);
  });

  it("falls back to series and occurrence for a persisted occurrence", () => {
    const persistedOccurrence = task({
      id: 42,
      series_id: 7,
      occurrence_on: "2026-11-08",
    });

    expect(findTaskByTarget([persistedOccurrence], OCCURRENCE_TARGET)).toBe(
      persistedOccurrence,
    );
  });
});

describe("replaceTaskInList", () => {
  it("replaces only the matching persisted task and keeps order", () => {
    const first = task({ id: 1 });
    const second = task({ id: 2 });
    const updated = task({ id: 2, title: "Обновлённая" });

    expect(replaceTaskInList([first, second], updated)).toEqual([first, updated]);
  });

  it("replaces a virtual occurrence with the persisted response", () => {
    const virtual = virtualTask({ title: "Виртуальная" });
    const other = task({ id: 2 });
    const updated = task({
      id: 42,
      series_id: 7,
      occurrence_on: "2026-11-08",
      title: "Виртуальная",
      completed_at: "2026-11-08T10:00:00.000Z",
    });

    expect(replaceTaskInList([virtual, other], updated)).toEqual([
      updated,
      other,
    ]);
  });

  it("does not replace an unrelated task", () => {
    const first = task({ id: 1 });
    const updated = task({ id: 2 });

    expect(replaceTaskInList([first], updated)).toEqual([first]);
  });
});
