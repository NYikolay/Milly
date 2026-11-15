import { describe, expect, expectTypeOf, it } from "vitest";

import type {
  TaskCreateInput,
  TaskResponse,
  TaskUpdateInput,
} from "./types";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-08",
    due_time: "09:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-08T09:00:00Z",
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
    created_at: "2026-11-08T08:00:00Z",
    updated_at: "2026-11-08T08:00:00Z",
    ...overrides,
  };
}

describe("task contract", () => {
  it("describes a task with final schedule fields and no legacy recurrence", () => {
    const value = task();

    expect(value.due_date).toBe("2026-11-08");
    expect(value.due_time).toBe("09:00:00");
    expect(value.all_day).toBe(false);
    expect(value.timezone).toBe("Europe/Moscow");
    expect(value.deadline_at).toBeNull();
    expect(value.repeat).toBeNull();
    expect(value.occurrence_on).toBeNull();
    expect(value.is_virtual).toBe(false);
    expect(value.is_exception).toBe(false);
    expect(value.recurrence_locked).toBe(false);
    expect(value).not.toHaveProperty("recurrence");
    expectTypeOf<TaskResponse["id"]>().toEqualTypeOf<number | null>();
  });

  it("requires due_date in the create input", () => {
    // @ts-expect-error due_date is required
    const missingDueDate: TaskCreateInput = { title: "Задача" };

    expect(missingDueDate).not.toHaveProperty("due_date");
  });

  it("rejects legacy due_at and recurrence fields", () => {
    const createInput: TaskCreateInput = {
      title: "Задача",
      due_date: "2026-11-08",
      // @ts-expect-error due_at was removed from the create input
      due_at: "2026-11-08T09:00:00Z",
    };
    // @ts-expect-error recurrence was removed from the update input
    const updateInput: TaskUpdateInput = { recurrence: "regular" };

    expect(createInput).toHaveProperty("due_at");
    expect(updateInput).toHaveProperty("recurrence");
  });
});
