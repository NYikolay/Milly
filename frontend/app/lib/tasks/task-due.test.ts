import { describe, expect, it } from "vitest";

import { buildTaskDueUpdate, getTaskDueDraft } from "./task-due";
import type { TaskDueSource } from "./task-due";
import { createPresetRepeat } from "./repeat";

const TIME_ZONE = "Europe/Moscow";
const NOW = new Date("2026-11-08T10:00:00.000Z");

function task(overrides: Partial<TaskDueSource> = {}): TaskDueSource {
  return {
    due_at: "2026-11-08T13:00:00.000Z",
    due_date: "2026-11-08",
    due_time: "16:00:00",
    all_day: false,
    deadline_at: null,
    repeat: null,
    ...overrides,
  };
}

describe("getTaskDueDraft", () => {
  it("reads a timed task date and time", () => {
    expect(getTaskDueDraft(task(), TIME_ZONE, NOW)).toEqual({
      dueDate: "2026-11-08",
      dueTime: "16:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-08",
      deadlineTime: "16:00",
    });
  });

  it("keeps the all-day flag and only fills a default input time", () => {
    expect(
      getTaskDueDraft(
        task({ all_day: true, due_time: null }),
        TIME_ZONE,
        NOW,
      ),
    ).toEqual({
      dueDate: "2026-11-08",
      dueTime: "14:00",
      allDay: true,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-08",
      deadlineTime: "14:00",
    });
  });

  it("reads repeat and deadline values", () => {
    const weekly = createPresetRepeat("week");

    expect(
      getTaskDueDraft(
        task({
          repeat: weekly,
          deadline_at: "2026-11-09T13:00:00.000Z",
        }),
        TIME_ZONE,
        NOW,
      ),
    ).toEqual({
      dueDate: "2026-11-08",
      dueTime: "16:00",
      allDay: false,
      repeat: weekly,
      deadlineEnabled: true,
      deadlineDate: "2026-11-09",
      deadlineTime: "16:00",
    });
  });

  it("derives transitional fields from due_at", () => {
    expect(
      getTaskDueDraft(
        { due_at: "2026-11-08T13:00:00.000Z" },
        TIME_ZONE,
        NOW,
      ),
    ).toEqual({
      dueDate: "2026-11-08",
      dueTime: "16:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-08",
      deadlineTime: "16:00",
    });
  });
});

describe("buildTaskDueUpdate", () => {
  it("returns null when the draft matches the task", () => {
    const current = task();

    expect(
      buildTaskDueUpdate(
        current,
        getTaskDueDraft(current, TIME_ZONE, NOW),
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("sends the date, time and all-day fields together when the date changes", () => {
    const current = task();

    expect(
      buildTaskDueUpdate(
        current,
        {
          ...getTaskDueDraft(current, TIME_ZONE, NOW),
          dueDate: "2026-11-09",
        },
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-09",
      due_time: "16:00:00",
      all_day: false,
    });
  });

  it("sends an all-day triple with a null time", () => {
    const current = task();

    expect(
      buildTaskDueUpdate(
        current,
        {
          ...getTaskDueDraft(current, TIME_ZONE, NOW),
          allDay: true,
        },
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-08",
      due_time: null,
      all_day: true,
    });
  });

  it("updates the deadline instant", () => {
    const current = task();

    expect(
      buildTaskDueUpdate(
        current,
        {
          ...getTaskDueDraft(current, TIME_ZONE, NOW),
          deadlineEnabled: true,
          deadlineDate: "2026-11-09",
          deadlineTime: "10:30",
        },
        TIME_ZONE,
      ),
    ).toEqual({
      deadline_at: "2026-11-09T07:30:00.000Z",
    });
  });

  it("clears the deadline", () => {
    const current = task({ deadline_at: "2026-11-09T07:30:00.000Z" });
    const draft = getTaskDueDraft(current, TIME_ZONE, NOW);

    expect(buildTaskDueUpdate(current, draft, TIME_ZONE)).toBeNull();
    expect(
      buildTaskDueUpdate(
        current,
        { ...draft, deadlineEnabled: false },
        TIME_ZONE,
      ),
    ).toEqual({ deadline_at: null });
  });

  it("sends a repeat change and clears the deadline when repeating starts", () => {
    const current = task({ deadline_at: "2026-11-09T07:30:00.000Z" });

    expect(
      buildTaskDueUpdate(
        current,
        {
          ...getTaskDueDraft(current, TIME_ZONE, NOW),
          repeat: createPresetRepeat("day"),
        },
        TIME_ZONE,
      ),
    ).toEqual({
      deadline_at: null,
      repeat: createPresetRepeat("day"),
    });
  });

  it("clamps an until date that moved before the due date", () => {
    const current = task({
      repeat: {
        period: "day",
        interval: 1,
        end: { type: "until", date: "2026-11-08" },
      },
    });

    expect(
      buildTaskDueUpdate(
        current,
        {
          ...getTaskDueDraft(current, TIME_ZONE, NOW),
          dueDate: "2026-11-10",
        },
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-10",
      due_time: "16:00:00",
      all_day: false,
      repeat: {
        period: "day",
        interval: 1,
        end: { type: "until", date: "2026-11-10" },
      },
    });
  });

  it("compares local fields instead of due_at instants", () => {
    const current = task({ due_at: "2026-11-08T16:00:00+03:00" });

    expect(
      buildTaskDueUpdate(
        current,
        getTaskDueDraft(current, TIME_ZONE, NOW),
        TIME_ZONE,
      ),
    ).toBeNull();
  });
});
