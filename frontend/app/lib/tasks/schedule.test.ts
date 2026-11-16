import { describe, expect, it } from "vitest";

import { getDefaultDue, zonedDateTimeToIso } from "./date-time";
import { createPresetRepeat } from "./repeat";
import {
  buildScheduleCreateFields,
  buildScheduleUpdate,
  getScheduleDraft,
  scheduleUpdateRequiresAllScope,
  validateScheduleDraft,
} from "./schedule";
import type { ScheduleDraft, ScheduleSource } from "./schedule";
import type { RepeatEnd, RepeatPeriod, TaskRepeat } from "./types";

const TIME_ZONE = "Europe/Moscow";
const NOW = new Date("2026-11-05T13:07:42Z");
const DEFAULT_TIME = getDefaultDue(NOW, TIME_ZONE).time;

function repeat(
  period: RepeatPeriod,
  interval: number,
  end: RepeatEnd,
): TaskRepeat {
  return { period, interval, end };
}

function source(overrides: Partial<ScheduleSource> = {}): ScheduleSource {
  return {
    due_date: "2026-11-06",
    due_time: "10:00:00",
    all_day: false,
    deadline_at: null,
    repeat: null,
    ...overrides,
  };
}

function draft(overrides: Partial<ScheduleDraft> = {}): ScheduleDraft {
  return {
    dueDate: "2026-11-06",
    dueTime: "10:00",
    allDay: false,
    repeat: null,
    deadlineEnabled: false,
    deadlineDate: "2026-11-06",
    deadlineTime: "10:00",
    ...overrides,
  };
}

describe("getScheduleDraft", () => {
  it("builds a timed draft from the task schedule", () => {
    const task = source({ deadline_at: "2026-11-06T12:00:00.000Z" });

    expect(getScheduleDraft(task, TIME_ZONE, NOW)).toEqual({
      dueDate: "2026-11-06",
      dueTime: "10:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: true,
      deadlineDate: "2026-11-06",
      deadlineTime: "15:00",
    });
  });

  it("uses the default time for an all-day task without a stored time", () => {
    const weekly = createPresetRepeat("week");
    const task = source({
      due_time: null,
      all_day: true,
      repeat: weekly,
    });

    expect(getScheduleDraft(task, TIME_ZONE, NOW)).toEqual({
      dueDate: "2026-11-06",
      dueTime: DEFAULT_TIME,
      allDay: true,
      repeat: weekly,
      deadlineEnabled: false,
      deadlineDate: "2026-11-06",
      deadlineTime: DEFAULT_TIME,
    });
  });

  it("keeps a retained time for an all-day task", () => {
    const task = source({ due_time: "09:30:00", all_day: true });

    expect(getScheduleDraft(task, TIME_ZONE, NOW).dueTime).toBe("09:30");
  });

  it("defaults the deadline to the task due date and time", () => {
    const task = source({ due_time: "10:30:00" });

    expect(getScheduleDraft(task, TIME_ZONE, NOW)).toEqual({
      dueDate: "2026-11-06",
      dueTime: "10:30",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-06",
      deadlineTime: "10:30",
    });
  });
});

describe("buildScheduleUpdate", () => {
  it("returns null when nothing changed", () => {
    expect(buildScheduleUpdate(source(), draft(), TIME_ZONE)).toBeNull();
  });

  it("returns null for an unchanged all-day task with a fallback time", () => {
    const task = source({ due_time: null, all_day: true });

    expect(
      buildScheduleUpdate(task, getScheduleDraft(task, TIME_ZONE, NOW), TIME_ZONE),
    ).toBeNull();
  });

  it("sends the date triple when the date changes", () => {
    expect(
      buildScheduleUpdate(source(), draft({ dueDate: "2026-11-07" }), TIME_ZONE),
    ).toEqual({
      due_date: "2026-11-07",
      due_time: "10:00:00",
      all_day: false,
    });
  });

  it("sends the date triple when only the time changes", () => {
    expect(
      buildScheduleUpdate(source(), draft({ dueTime: "11:30" }), TIME_ZONE),
    ).toEqual({
      due_date: "2026-11-06",
      due_time: "11:30:00",
      all_day: false,
    });
  });

  it("sends a null time when the task becomes all-day", () => {
    expect(
      buildScheduleUpdate(source(), draft({ allDay: true }), TIME_ZONE),
    ).toEqual({
      due_date: "2026-11-06",
      due_time: null,
      all_day: true,
    });
  });

  it("sends only the repeat when the rule changes", () => {
    const monthly = createPresetRepeat("month");

    expect(
      buildScheduleUpdate(source(), draft({ repeat: monthly }), TIME_ZONE),
    ).toEqual({ repeat: monthly });
  });

  it("clears the deadline when a repeat is enabled", () => {
    const daily = createPresetRepeat("day");
    const task = source({ deadline_at: "2026-11-06T12:00:00.000Z" });

    expect(
      buildScheduleUpdate(
        task,
        draft({
          repeat: daily,
          deadlineEnabled: true,
          deadlineTime: "15:00",
        }),
        TIME_ZONE,
      ),
    ).toEqual({ repeat: daily, deadline_at: null });
  });

  it("clears a removed deadline", () => {
    const task = source({ deadline_at: "2026-11-06T12:00:00.000Z" });

    expect(
      buildScheduleUpdate(task, draft({ deadlineEnabled: false }), TIME_ZONE),
    ).toEqual({ deadline_at: null });
  });

  it("sends a changed deadline as a timezone-aware instant", () => {
    const task = source({ deadline_at: "2026-11-06T12:00:00.000Z" });

    expect(
      buildScheduleUpdate(
        task,
        draft({
          deadlineEnabled: true,
          deadlineDate: "2026-11-06",
          deadlineTime: "16:00",
        }),
        TIME_ZONE,
      ),
    ).toEqual({
      deadline_at: zonedDateTimeToIso("2026-11-06", "16:00", TIME_ZONE),
    });
  });

  it("ignores an empty deadline time instead of throwing", () => {
    expect(() =>
      buildScheduleUpdate(
        source(),
        draft({ deadlineEnabled: true, deadlineTime: "" }),
        TIME_ZONE,
      ),
    ).not.toThrow();
    expect(
      buildScheduleUpdate(
        source(),
        draft({ deadlineEnabled: true, deadlineTime: "" }),
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("keeps an existing deadline when the draft deadline time is incomplete", () => {
    const task = source({ deadline_at: "2026-11-06T12:00:00.000Z" });

    expect(
      buildScheduleUpdate(
        task,
        draft({ deadlineEnabled: true, deadlineTime: "1" }),
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("still sends due changes when the deadline time is invalid", () => {
    expect(
      buildScheduleUpdate(
        source(),
        draft({
          dueDate: "2026-11-07",
          deadlineEnabled: true,
          deadlineTime: "",
        }),
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-07",
      due_time: "10:00:00",
      all_day: false,
    });
  });

  it("ignores an invalid deadline time for an all-day draft", () => {
    const task = source({ due_time: null, all_day: true });

    expect(() =>
      buildScheduleUpdate(
        task,
        draft({ allDay: true, deadlineEnabled: true, deadlineTime: "" }),
        TIME_ZONE,
      ),
    ).not.toThrow();
    expect(
      buildScheduleUpdate(
        task,
        draft({ allDay: true, deadlineEnabled: true, deadlineTime: "" }),
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("clamps an until date when the task date moves later", () => {
    const rule = repeat("day", 2, { type: "until", date: "2026-11-10" });
    const task = source({ repeat: rule });

    expect(
      buildScheduleUpdate(
        task,
        draft({ dueDate: "2026-11-15", repeat: rule }),
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-15",
      due_time: "10:00:00",
      all_day: false,
      repeat: repeat("day", 2, { type: "until", date: "2026-11-15" }),
    });
  });
});

describe("validateScheduleDraft", () => {
  it("accepts a valid timed draft", () => {
    expect(validateScheduleDraft(draft(), NOW, TIME_ZONE)).toBeNull();
  });

  it("requires a valid time for a timed task", () => {
    expect(validateScheduleDraft(draft({ dueTime: "" }), NOW, TIME_ZONE)).toBe(
      "Укажите время",
    );
    expect(
      validateScheduleDraft(draft({ dueTime: "9:00" }), NOW, TIME_ZONE),
    ).toBe("Укажите время");
  });

  it("rejects a deadline earlier than a timed due", () => {
    expect(
      validateScheduleDraft(
        draft({
          deadlineEnabled: true,
          deadlineDate: "2026-11-06",
          deadlineTime: "09:59",
        }),
        NOW,
        TIME_ZONE,
      ),
    ).toBe("Дедлайн не может быть раньше срока задачи.");
  });

  it("accepts a deadline equal to a timed due", () => {
    expect(
      validateScheduleDraft(
        draft({
          deadlineEnabled: true,
          deadlineDate: "2026-11-06",
          deadlineTime: "10:00",
        }),
        NOW,
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("requires a valid deadline time for a timed task", () => {
    expect(
      validateScheduleDraft(
        draft({ deadlineEnabled: true, deadlineTime: "" }),
        NOW,
        TIME_ZONE,
      ),
    ).toBe("Укажите время");
  });

  it("requires a valid deadline time for an all-day task", () => {
    for (const deadlineTime of ["", "1", "25:00"]) {
      expect(
        validateScheduleDraft(
          draft({
            allDay: true,
            deadlineEnabled: true,
            deadlineTime,
          }),
          NOW,
          TIME_ZONE,
        ),
      ).toBe("Укажите время");
    }
  });

  it("allows an all-day deadline on the due date", () => {
    expect(
      validateScheduleDraft(
        draft({
          allDay: true,
          dueTime: DEFAULT_TIME,
          deadlineEnabled: true,
          deadlineDate: "2026-11-06",
          deadlineTime: "00:00",
        }),
        NOW,
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("rejects an all-day deadline before the due date", () => {
    expect(
      validateScheduleDraft(
        draft({
          allDay: true,
          dueTime: DEFAULT_TIME,
          deadlineEnabled: true,
          deadlineDate: "2026-11-05",
          deadlineTime: "23:59",
        }),
        NOW,
        TIME_ZONE,
      ),
    ).toBe("Дедлайн не может быть раньше срока задачи.");
  });

  it("ignores the deadline while a repeat is enabled", () => {
    expect(
      validateScheduleDraft(
        draft({
          repeat: createPresetRepeat("day"),
          deadlineEnabled: true,
          deadlineDate: "2026-11-01",
          deadlineTime: "09:00",
        }),
        NOW,
        TIME_ZONE,
      ),
    ).toBeNull();
  });

  it("rejects an interval outside 1..99", () => {
    for (const interval of [0, 100, 1.5]) {
      expect(
        validateScheduleDraft(
          draft({ repeat: repeat("day", interval, { type: "never" }) }),
          NOW,
          TIME_ZONE,
        ),
      ).toBe("Укажите интервал от 1 до 99");
    }
  });

  it("accepts interval boundaries", () => {
    for (const interval of [1, 99]) {
      expect(
        validateScheduleDraft(
          draft({ repeat: repeat("day", interval, { type: "never" }) }),
          NOW,
          TIME_ZONE,
        ),
      ).toBeNull();
    }
  });

  it("rejects a count outside 1..99", () => {
    for (const count of [0, 100, 2.5]) {
      expect(
        validateScheduleDraft(
          draft({
            repeat: repeat("week", 2, { type: "after_count", count }),
          }),
          NOW,
          TIME_ZONE,
        ),
      ).toBe("Укажите количество от 1 до 99");
    }
  });

  it("accepts count boundaries", () => {
    for (const count of [1, 99]) {
      expect(
        validateScheduleDraft(
          draft({
            repeat: repeat("week", 2, { type: "after_count", count }),
          }),
          NOW,
          TIME_ZONE,
        ),
      ).toBeNull();
    }
  });

  it("rejects an until date before the task date", () => {
    expect(
      validateScheduleDraft(
        draft({ repeat: repeat("day", 1, { type: "until", date: "2026-11-05" }) }),
        NOW,
        TIME_ZONE,
      ),
    ).toBe("Дата окончания не может быть раньше даты задачи");
  });

  it("accepts an until date equal to the task date", () => {
    expect(
      validateScheduleDraft(
        draft({ repeat: repeat("day", 1, { type: "until", date: "2026-11-06" }) }),
        NOW,
        TIME_ZONE,
      ),
    ).toBeNull();
  });
});

describe("buildScheduleCreateFields", () => {
  it("builds timed create fields with a deadline", () => {
    expect(
      buildScheduleCreateFields(
        draft({
          deadlineEnabled: true,
          deadlineDate: "2026-11-06",
          deadlineTime: "16:00",
        }),
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-06",
      due_time: "10:00:00",
      all_day: false,
      timezone: TIME_ZONE,
      deadline_at: zonedDateTimeToIso("2026-11-06", "16:00", TIME_ZONE),
      repeat: null,
    });
  });

  it("builds all-day create fields without a deadline", () => {
    expect(
      buildScheduleCreateFields(
        draft({ allDay: true, dueTime: "18:00", deadlineEnabled: false }),
        TIME_ZONE,
      ),
    ).toEqual({
      due_date: "2026-11-06",
      due_time: null,
      all_day: true,
      timezone: TIME_ZONE,
      repeat: null,
    });
  });

  it("omits the deadline when a repeat is set", () => {
    const weekly = createPresetRepeat("week");
    const fields = buildScheduleCreateFields(
      draft({
        repeat: weekly,
        deadlineEnabled: true,
        deadlineDate: "2026-11-06",
        deadlineTime: "16:00",
      }),
      TIME_ZONE,
    );

    expect(fields).not.toHaveProperty("deadline_at");
    expect(fields.repeat).toEqual(weekly);
  });

  it("sends a null time for all-day even with a retained draft time", () => {
    const fields = buildScheduleCreateFields(
      draft({ allDay: true, dueTime: "18:00" }),
      TIME_ZONE,
    );

    expect(fields.due_time).toBeNull();
    expect(fields.all_day).toBe(true);
  });

  it("omits the deadline when the timed deadline time is invalid", () => {
    for (const deadlineTime of ["", "1", "12:"]) {
      const fields = buildScheduleCreateFields(
        draft({ deadlineEnabled: true, deadlineTime }),
        TIME_ZONE,
      );

      expect(fields).not.toHaveProperty("deadline_at");
    }
  });

  it("omits the deadline when the all-day deadline time is invalid", () => {
    const fields = buildScheduleCreateFields(
      draft({ allDay: true, deadlineEnabled: true, deadlineTime: "" }),
      TIME_ZONE,
    );

    expect(fields).not.toHaveProperty("deadline_at");
    expect(fields.due_time).toBeNull();
  });
});

describe("scheduleUpdateRequiresAllScope", () => {
  it("requires all scope whenever the repeat field is present", () => {
    expect(
      scheduleUpdateRequiresAllScope(
        { repeat: null },
        { repeat: createPresetRepeat("day") },
      ),
    ).toBe(true);
    expect(
      scheduleUpdateRequiresAllScope(
        { repeat: createPresetRepeat("day") },
        { repeat: null },
      ),
    ).toBe(true);
  });

  it("does not require all scope for date, time or deadline updates", () => {
    expect(
      scheduleUpdateRequiresAllScope(
        { repeat: createPresetRepeat("day") },
        {
          due_date: "2026-11-07",
          due_time: "10:00:00",
          all_day: false,
        },
      ),
    ).toBe(false);
    expect(
      scheduleUpdateRequiresAllScope({ repeat: null }, { deadline_at: null }),
    ).toBe(false);
  });
});
