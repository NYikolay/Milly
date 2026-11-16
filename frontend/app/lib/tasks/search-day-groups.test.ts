import { describe, expect, it } from "vitest";

import type { TaskResponse } from "./types";
import {
  SEARCH_DAY_PREVIEW_LIMIT,
  groupSearchTasksByDate,
} from "./search-day-groups";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-16",
    due_time: null,
    all_day: true,
    timezone: "Europe/Moscow",
    due_at: "2026-11-16T00:00:00.000Z",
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
    created_at: "2026-11-16T07:00:00.000Z",
    updated_at: "2026-11-16T07:00:00.000Z",
    ...overrides,
  };
}

describe("groupSearchTasksByDate", () => {
  it("groups tasks by due_date preserving input order", () => {
    const groups = groupSearchTasksByDate([
      task({ id: 1, due_date: "2026-11-16" }),
      task({ id: 2, due_date: "2026-11-16" }),
      task({ id: 3, due_date: "2026-11-17" }),
    ]);

    expect(groups).toEqual([
      {
        date: "2026-11-16",
        tasks: [
          expect.objectContaining({ id: 1 }),
          expect.objectContaining({ id: 2 }),
        ],
      },
      { date: "2026-11-17", tasks: [expect.objectContaining({ id: 3 })] },
    ]);
  });

  it("merges a date split across pages even when input repeats it later", () => {
    const groups = groupSearchTasksByDate([
      task({ id: 1, due_date: "2026-11-16" }),
      task({ id: 2, due_date: "2026-11-17" }),
      task({ id: 3, due_date: "2026-11-16" }),
    ]);

    expect(groups.map((group) => group.date)).toEqual([
      "2026-11-16",
      "2026-11-17",
    ]);
    expect(groups[0].tasks.map((item) => item.id)).toEqual([1, 3]);
  });

  it("returns no empty days for an empty list", () => {
    expect(groupSearchTasksByDate([])).toEqual([]);
  });

  it("uses a preview limit of 4", () => {
    expect(SEARCH_DAY_PREVIEW_LIMIT).toBe(4);
  });
});
