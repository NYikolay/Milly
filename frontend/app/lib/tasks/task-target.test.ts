import { describe, expect, it } from "vitest";

import {
  getTaskTarget,
  isDetachedTask,
  parseOccurrenceTarget,
  taskDetailQueryKey,
  taskKey,
  taskPath,
  taskTargetPath,
} from "./task-target";
import type { TaskResponse } from "./types";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 42,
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

const OCCURRENCE_TARGET = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
} as const;

describe("getTaskTarget", () => {
  it("returns a task target for a persisted task", () => {
    expect(getTaskTarget(task())).toEqual({ kind: "task", taskId: 42 });
  });

  it("returns an occurrence target for a virtual task", () => {
    expect(
      getTaskTarget(
        task({ id: null, series_id: 7, occurrence_on: "2026-11-06" }),
      ),
    ).toEqual(OCCURRENCE_TARGET);
  });

  it("returns null without a persisted id and occurrence details", () => {
    expect(getTaskTarget(task({ id: null }))).toBeNull();
    expect(
      getTaskTarget(task({ id: null, series_id: 7, occurrence_on: undefined })),
    ).toBeNull();
  });

  it("returns null for an invalid occurrence date", () => {
    expect(
      getTaskTarget(
        task({ id: null, series_id: 7, occurrence_on: "2026-02-31" }),
      ),
    ).toBeNull();
  });
});

describe("isDetachedTask", () => {
  it("detects a persisted task without a series", () => {
    expect(isDetachedTask(task())).toBe(true);
    expect(isDetachedTask(task({ id: 99, series_id: null }))).toBe(true);
  });

  it("does not treat virtual or attached tasks as detached", () => {
    expect(
      isDetachedTask(
        task({ id: null, series_id: 7, occurrence_on: "2026-11-06" }),
      ),
    ).toBe(false);
    expect(isDetachedTask(task({ id: 99, series_id: 7 }))).toBe(false);
  });
});

describe("taskKey", () => {
  it("uses the persisted id", () => {
    expect(taskKey(task())).toBe("task:42");
  });

  it("uses the occurrence series and date for a virtual task", () => {
    expect(
      taskKey(task({ id: null, series_id: 7, occurrence_on: "2026-11-06" })),
    ).toBe("occurrence:7:2026-11-06");
  });
});

describe("taskPath", () => {
  it("opens a persisted task by id", () => {
    expect(taskPath(task())).toBe("/tasks/42");
  });

  it("opens a virtual task by occurrence", () => {
    expect(
      taskPath(task({ id: null, series_id: 7, occurrence_on: "2026-11-06" })),
    ).toBe("/tasks/series/7/occurrences/2026-11-06");
  });

  it("falls back to the task list for invalid data", () => {
    expect(taskPath(task({ id: null }))).toBe("/tasks");
  });
});

describe("taskTargetPath", () => {
  it("builds persisted and occurrence paths", () => {
    expect(taskTargetPath({ kind: "task", taskId: 42 })).toBe("/tasks/42");
    expect(taskTargetPath(OCCURRENCE_TARGET)).toBe(
      "/tasks/series/7/occurrences/2026-11-06",
    );
  });
});

describe("parseOccurrenceTarget", () => {
  it("parses a valid series id and date", () => {
    expect(parseOccurrenceTarget("7", "2026-11-06")).toEqual(
      OCCURRENCE_TARGET,
    );
  });

  it("accepts the supported date boundaries", () => {
    expect(parseOccurrenceTarget("1", "2025-01-01")).not.toBeNull();
    expect(parseOccurrenceTarget("1", "2100-12-31")).not.toBeNull();
  });

  it("rejects an invalid series id", () => {
    expect(parseOccurrenceTarget(undefined, "2026-11-06")).toBeNull();
    expect(parseOccurrenceTarget("", "2026-11-06")).toBeNull();
    expect(parseOccurrenceTarget("abc", "2026-11-06")).toBeNull();
    expect(parseOccurrenceTarget("0", "2026-11-06")).toBeNull();
    expect(parseOccurrenceTarget("-3", "2026-11-06")).toBeNull();
    expect(parseOccurrenceTarget("1.5", "2026-11-06")).toBeNull();
  });

  it("rejects an invalid occurrence date", () => {
    expect(parseOccurrenceTarget("7", undefined)).toBeNull();
    expect(parseOccurrenceTarget("7", "")).toBeNull();
    expect(parseOccurrenceTarget("7", "06.11.2026")).toBeNull();
    expect(parseOccurrenceTarget("7", "2026-13-01")).toBeNull();
    expect(parseOccurrenceTarget("7", "2026-02-31")).toBeNull();
    expect(parseOccurrenceTarget("7", "2101-01-01")).toBeNull();
  });
});

describe("taskDetailQueryKey", () => {
  it("keeps the legacy numeric task key", () => {
    expect(taskDetailQueryKey(42)).toEqual(["tasks", "detail", 42]);
  });

  it("uses the same key for a task target", () => {
    expect(taskDetailQueryKey({ kind: "task", taskId: 42 })).toEqual([
      "tasks",
      "detail",
      42,
    ]);
  });

  it("uses a dedicated occurrence key", () => {
    expect(taskDetailQueryKey(OCCURRENCE_TARGET)).toEqual([
      "tasks",
      "detail",
      "occurrence",
      7,
      "2026-11-06",
    ]);
  });
});
