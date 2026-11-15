import { describe, expect, it } from "vitest";

import { createQuickTaskDefaults } from "./quick-task-schema";
import {
  buildReminderInputs,
  toTaskCreateInput,
} from "./quick-task-payload";
import { createPresetRepeat } from "./repeat";

const now = new Date("2026-11-05T13:07:42Z");
const moscow = "Europe/Moscow";

function draft(overrides: Partial<ReturnType<typeof createQuickTaskDefaults>> = {}) {
  return {
    ...createQuickTaskDefaults(now, moscow),
    title: "  Позвонить врачу  ",
    dueDate: "2026-11-06",
    dueTime: "10:00",
    ...overrides,
  };
}

describe("toTaskCreateInput", () => {
  it("builds a timed task with the schedule fields and deduped labels", () => {
    const input = toTaskCreateInput(
      draft({ labelIds: [3, 3, 4], priority: "urgent_important" }),
      moscow,
    );

    expect(input).toEqual({
      title: "Позвонить врачу",
      due_date: "2026-11-06",
      due_time: "10:00:00",
      all_day: false,
      timezone: moscow,
      repeat: null,
      priority: "urgent_important",
      project_id: null,
      label_ids: [3, 4],
      reminders_enabled: true,
      reminders: [{ kind: "before_due", enabled: true, offset_minutes: 60 }],
    });
    expect(input).not.toHaveProperty("due_at");
  });

  it("builds an all-day task without a due time", () => {
    const input = toTaskCreateInput(
      draft({ allDay: true, dueTime: "18:00" }),
      moscow,
    );

    expect(input.due_date).toBe("2026-11-06");
    expect(input.due_time).toBeNull();
    expect(input.all_day).toBe(true);
  });

  it("passes the project id from the draft", () => {
    expect(toTaskCreateInput(draft({ projectId: 10 }), moscow).project_id).toBe(
      10,
    );
  });

  it("adds the deadline only for a one-off task", () => {
    const input = toTaskCreateInput(
      draft({
        deadlineEnabled: true,
        deadlineDate: "2026-11-06",
        deadlineTime: "12:00",
      }),
      moscow,
    );

    expect(input.deadline_at).toBe("2026-11-06T09:00:00.000Z");
    expect(toTaskCreateInput(draft(), moscow)).not.toHaveProperty(
      "deadline_at",
    );
  });

  it("passes the repeat and drops the deadline when repeating", () => {
    const weekly = createPresetRepeat("week");
    const input = toTaskCreateInput(
      draft({
        repeat: weekly,
        deadlineEnabled: true,
        deadlineDate: "2026-11-06",
        deadlineTime: "12:00",
      }),
      moscow,
    );

    expect(input.repeat).toEqual(weekly);
    expect(input).not.toHaveProperty("deadline_at");
  });

  it("does not submit an invalid timed deadline time", () => {
    const input = toTaskCreateInput(
      draft({
        deadlineEnabled: true,
        deadlineDate: "2026-11-06",
        deadlineTime: "",
      }),
      moscow,
    );

    expect(input).not.toHaveProperty("deadline_at");
  });

  it("does not submit an invalid all-day deadline time", () => {
    const input = toTaskCreateInput(
      draft({
        allDay: true,
        deadlineEnabled: true,
        deadlineDate: "2026-11-06",
        deadlineTime: "",
      }),
      moscow,
    );

    expect(input).not.toHaveProperty("deadline_at");
  });
});

describe("buildReminderInputs", () => {
  it("converts hours and days to minutes", () => {
    expect(
      buildReminderInputs(draft({ beforeDueAmount: 2, beforeDueUnit: "days" })),
    ).toEqual({
      enabled: true,
      reminders: [
        { kind: "before_due", enabled: true, offset_minutes: 2880 },
      ],
    });
  });

  it("adds the scheduled rule when enabled", () => {
    expect(
      buildReminderInputs(
        draft({
          scheduledEnabled: true,
          scheduledIntervalDays: 7,
          scheduledTime: "09:30",
        }),
      ),
    ).toEqual({
      enabled: true,
      reminders: [
        { kind: "before_due", enabled: true, offset_minutes: 60 },
        {
          kind: "scheduled",
          enabled: true,
          interval_days: 7,
          time_of_day: "09:30:00",
        },
      ],
    });
  });

  it("disables reminders when the master or both rules are off", () => {
    expect(
      buildReminderInputs(draft({ remindersEnabled: false })),
    ).toEqual({ enabled: false, reminders: [] });
    expect(
      buildReminderInputs(
        draft({ beforeDueEnabled: false, scheduledEnabled: false }),
      ),
    ).toEqual({ enabled: false, reminders: [] });
  });

  it("clamps the offset to the API maximum", () => {
    expect(
      buildReminderInputs(
        draft({ beforeDueAmount: 999999, beforeDueUnit: "days" }),
      ).reminders[0]?.offset_minutes,
    ).toBe(525600);
  });
});
