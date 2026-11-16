import { describe, expect, it } from "vitest";

import { createDefaultSearchFilters } from "./search-filters";
import {
  applySearchTaskCompletionToPages,
  findSearchTask,
  flattenSearchTasks,
  replaceSearchTaskInPages,
  searchTasksQueryKey,
  type SearchTasksData,
} from "./search-tasks-cache";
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

function data(): SearchTasksData {
  return {
    pages: [
      { items: [task({ id: 1 })], next_cursor: "p2" },
      { items: [task({ id: 2 })], next_cursor: null },
    ],
    pageParams: [null, "p2"],
  };
}

function virtualTask(): TaskResponse {
  return task({
    id: null,
    series_id: 7,
    occurrence_on: "2026-11-06",
    is_virtual: true,
  });
}

function persistedOccurrence(): TaskResponse {
  return task({
    id: 42,
    series_id: 7,
    occurrence_on: "2026-11-06",
    is_exception: true,
  });
}

const TODAY = "2026-11-08";
const OCCURRENCE_TARGET: TaskTarget = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
};

describe("searchTasksQueryKey", () => {
  it("keeps the search key under the tasks prefix", () => {
    expect(
      searchTasksQueryKey(
        "Europe/Moscow",
        "2026-11-06",
        "отчёт",
        createDefaultSearchFilters(),
      ),
    ).toEqual([
      "tasks",
      "search",
      "Europe/Moscow",
      "2026-11-06",
      "отчёт",
      "p:|pr:|s:all|r:all",
    ]);
  });

  it("builds the search query key with the filters fingerprint", () => {
    const key = searchTasksQueryKey("Europe/Moscow", TODAY, "созвон", {
      ...createDefaultSearchFilters(),
      projectIds: [2, 1],
    });

    expect(key).toEqual([
      "tasks",
      "search",
      "Europe/Moscow",
      TODAY,
      "созвон",
      "p:1,2|pr:|s:all|r:all",
    ]);
  });

  it("keeps the same server key when only labels change", () => {
    const base = createDefaultSearchFilters();

    expect(
      searchTasksQueryKey("Europe/Moscow", TODAY, "созвон", {
        ...base,
        labelIds: [1],
      }),
    ).toEqual(
      searchTasksQueryKey("Europe/Moscow", TODAY, "созвон", {
        ...base,
        labelIds: [2],
      }),
    );
  });
});

describe("flattenSearchTasks", () => {
  it("flattens all pages in order", () => {
    expect(flattenSearchTasks(data()).map((item) => item.id)).toEqual([1, 2]);
    expect(flattenSearchTasks(undefined)).toEqual([]);
  });
});

describe("findSearchTask", () => {
  it("finds a task on a later page", () => {
    expect(findSearchTask(data(), { kind: "task", taskId: 2 })?.id).toBe(2);
  });
});

describe("applySearchTaskCompletionToPages", () => {
  it("updates only the matching page and preserves page params and cursors", () => {
    const source = data();
    const next = applySearchTaskCompletionToPages(
      source,
      { kind: "task", taskId: 2 },
      "2026-11-16T10:00:00.000Z",
    );

    expect(next?.pages[0]).toBe(source.pages[0]);
    expect(next?.pages[1].next_cursor).toBeNull();
    expect(next?.pageParams).toEqual([null, "p2"]);
    expect(next?.pages[1].items[0].completed_at).toBe(
      "2026-11-16T10:00:00.000Z",
    );
    expect(next?.pages[1].items[0].updated_at).toBe(
      "2026-11-16T10:00:00.000Z",
    );
  });

  it("uncompletes a persisted task", () => {
    const source: SearchTasksData = {
      pages: [
        {
          items: [task({ id: 2, completed_at: "2026-11-06T09:00:00.000Z" })],
          next_cursor: null,
        },
      ],
      pageParams: [null],
    };

    expect(
      applySearchTaskCompletionToPages(
        source,
        { kind: "task", taskId: 2 },
        null,
      )?.pages[0].items[0].completed_at,
    ).toBeNull();
  });

  it("completes a virtual occurrence without changing identity", () => {
    const source: SearchTasksData = {
      pages: [{ items: [virtualTask()], next_cursor: null }],
      pageParams: [null],
    };

    const next = applySearchTaskCompletionToPages(
      source,
      OCCURRENCE_TARGET,
      "2026-11-06T10:00:00.000Z",
    );

    expect(next?.pages[0].items[0].id).toBeNull();
    expect(next?.pages[0].items[0].completed_at).toBe(
      "2026-11-06T10:00:00.000Z",
    );
  });

  it("returns the same data when the task is absent or unchanged", () => {
    const source = data();

    expect(
      applySearchTaskCompletionToPages(
        source,
        { kind: "task", taskId: 99 },
        null,
      ),
    ).toBe(source);
    expect(
      applySearchTaskCompletionToPages(source, { kind: "task", taskId: 1 }, null),
    ).toBe(source);
    expect(
      applySearchTaskCompletionToPages(
        undefined,
        { kind: "task", taskId: 1 },
        null,
      ),
    ).toBeUndefined();
  });
});

describe("replaceSearchTaskInPages", () => {
  it("replaces a virtual occurrence with its persisted version across pages", () => {
    const source: SearchTasksData = {
      pages: [
        { items: [task({ id: 1 }), virtualTask()], next_cursor: "p2" },
        { items: [task({ id: 2 })], next_cursor: null },
      ],
      pageParams: [null, "p2"],
    };

    const next = replaceSearchTaskInPages(source, persistedOccurrence());

    expect(next?.pages[0].items[1].id).toBe(42);
    expect(next?.pages[0].next_cursor).toBe("p2");
    expect(next?.pages[1]).toBe(source.pages[1]);
    expect(next?.pageParams).toEqual([null, "p2"]);
  });

  it("returns the same data when no page changes", () => {
    const source = data();

    expect(replaceSearchTaskInPages(source, task({ id: 99 }))).toBe(source);
    expect(replaceSearchTaskInPages(undefined, task({ id: 99 }))).toBeUndefined();
  });
});
