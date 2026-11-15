import { describe, expect, it } from "vitest";

import { createPresetRepeat } from "./repeat";
import {
  createQuickTaskDefaults,
  isQuickTaskSubmittable,
  quickTaskResolver,
  quickTaskSchema,
} from "./quick-task-schema";
import { PRIORITY_OPTIONS, priorityShortLabel } from "./priority";
import type { TaskRepeat } from "./types";

const now = new Date("2026-11-05T13:07:42Z");
const timeZone = "Europe/Moscow";

function createBaseDraft(overrides: Record<string, unknown> = {}) {
  return {
    ...createQuickTaskDefaults(now, timeZone),
    title: "Задача",
    ...overrides,
  };
}

describe("quick task defaults", () => {
  it("uses the spec defaults", () => {
    expect(createQuickTaskDefaults(now, timeZone)).toEqual({
      title: "",
      dueDate: "2026-11-05",
      dueTime: "17:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-05",
      deadlineTime: "17:00",
      priority: "important_not_urgent",
      projectId: null,
      labelIds: [],
      remindersEnabled: true,
      beforeDueEnabled: true,
      beforeDueAmount: 1,
      beforeDueUnit: "hours",
      scheduledEnabled: false,
      scheduledIntervalDays: 1,
      scheduledTime: "14:00",
    });
  });
});

describe("quick task schema", () => {
  it("rejects empty and too-long titles", () => {
    const base = createQuickTaskDefaults(now, "Europe/Moscow");

    expect(
      quickTaskSchema.safeParse({ ...base, title: "   " }).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse({ ...base, title: "x".repeat(121) }).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse({ ...base, title: "Задача" }).success,
    ).toBe(true);
  });

  it("does not require a time for an all-day task", () => {
    expect(
      quickTaskSchema.safeParse(
        createBaseDraft({ allDay: true, dueTime: "" }),
      ).success,
    ).toBe(true);
    expect(
      quickTaskSchema.safeParse(
        createBaseDraft({ allDay: false, dueTime: "" }),
      ).success,
    ).toBe(false);
  });

  it("validates the deadline date and time for a one-off timed task", () => {
    const valid = createBaseDraft({
      dueDate: "2026-11-06",
      dueTime: "10:00",
      deadlineEnabled: true,
      deadlineDate: "2026-11-06",
      deadlineTime: "18:00",
    });

    expect(quickTaskSchema.safeParse(valid).success).toBe(true);
    expect(
      quickTaskSchema.safeParse({ ...valid, deadlineDate: "06.11.2026" })
        .success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse({ ...valid, deadlineTime: "25:00" }).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse({ ...valid, deadlineTime: "09:00" }).success,
    ).toBe(false);
  });

  it("requires a valid all-day deadline time and keeps the date order", () => {
    const base = createBaseDraft({
      dueDate: "2026-11-06",
      allDay: true,
      dueTime: "",
      deadlineEnabled: true,
      deadlineDate: "2026-11-06",
      deadlineTime: "17:00",
    });

    expect(quickTaskSchema.safeParse(base).success).toBe(true);
    expect(
      quickTaskSchema.safeParse({ ...base, deadlineTime: "" }).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse({ ...base, deadlineTime: "25:00" }).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse({ ...base, deadlineDate: "2026-11-05" })
        .success,
    ).toBe(false);
  });

  it("validates the repeat interval, count and end date", () => {
    const daily = createPresetRepeat("day");

    expect(
      quickTaskSchema.safeParse(createBaseDraft({ repeat: daily })).success,
    ).toBe(true);

    for (const interval of [0, 100]) {
      const repeat: TaskRepeat = { ...daily, interval };

      expect(
        quickTaskSchema.safeParse(createBaseDraft({ repeat })).success,
      ).toBe(false);
    }

    const afterCount: TaskRepeat = {
      ...daily,
      end: { type: "after_count", count: 10 },
    };

    expect(
      quickTaskSchema.safeParse(createBaseDraft({ repeat: afterCount })).success,
    ).toBe(true);
    expect(
      quickTaskSchema.safeParse(
        createBaseDraft({
          repeat: { ...daily, end: { type: "after_count", count: 0 } },
        }),
      ).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse(
        createBaseDraft({
          repeat: { ...daily, end: { type: "after_count", count: 100 } },
        }),
      ).success,
    ).toBe(false);

    expect(
      quickTaskSchema.safeParse(
        createBaseDraft({
          dueDate: "2026-11-06",
          repeat: { ...daily, end: { type: "until", date: "2026-11-05" } },
        }),
      ).success,
    ).toBe(false);
    expect(
      quickTaskSchema.safeParse(
        createBaseDraft({
          dueDate: "2026-11-06",
          repeat: { ...daily, end: { type: "until", date: "2026-11-06" } },
        }),
      ).success,
    ).toBe(true);
  });

  it("accepts a nullable positive project id", () => {
    const base = {
      ...createQuickTaskDefaults(now, "Europe/Moscow"),
      title: "Задача",
    };

    expect(
      quickTaskSchema.safeParse({ ...base, projectId: null }).success,
    ).toBe(true);
    expect(
      quickTaskSchema.safeParse({ ...base, projectId: 10 }).success,
    ).toBe(true);
    expect(
      quickTaskSchema.safeParse({ ...base, projectId: 0 }).success,
    ).toBe(false);
  });

  it("maps nested array issues to the top-level field", async () => {
    const base = {
      ...createQuickTaskDefaults(now, "Europe/Moscow"),
      title: "Задача",
      labelIds: [1, 1],
    };
    const result = await quickTaskResolver(base, undefined, {} as never);

    expect(result.errors.labelIds).toBeDefined();
    expect(result.errors).not.toHaveProperty("labelIds.0");
  });

  it("maps nested array element issues to the top-level field", async () => {
    const base = {
      ...createQuickTaskDefaults(now, "Europe/Moscow"),
      title: "Задача",
      labelIds: [0],
    };
    const result = await quickTaskResolver(base, undefined, {} as never);

    expect(result.errors.labelIds).toBeDefined();
    expect(result.errors).not.toHaveProperty("labelIds.0");
  });

  it("keeps the submit button disabled for empty titles and pending state", () => {
    expect(isQuickTaskSubmittable({ title: "  " }, false)).toBe(false);
    expect(isQuickTaskSubmittable({ title: "Задача" }, true)).toBe(false);
    expect(isQuickTaskSubmittable({ title: "Задача" }, false)).toBe(true);
  });
});

describe("priority mapping", () => {
  it("maps the four priorities to P1-P4 and the exact copy", () => {
    expect(PRIORITY_OPTIONS.map((option) => option.label)).toEqual([
      "Срочные и важные",
      "Важные, но не срочные",
      "Срочные, но не важные",
      "Не срочные и не важные",
    ]);
    expect(priorityShortLabel("urgent_important")).toBe("P1");
    expect(priorityShortLabel("important_not_urgent")).toBe("P2");
    expect(priorityShortLabel("urgent_not_important")).toBe("P3");
    expect(priorityShortLabel("neither")).toBe("P4");
  });
});
