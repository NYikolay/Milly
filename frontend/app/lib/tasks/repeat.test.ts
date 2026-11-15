import { describe, expect, it } from "vitest";

import {
  clampRepeatUntil,
  createPresetRepeat,
  formatRepeatHint,
  formatRepeatSummary,
  getRepeatPreset,
  isRepeatEqual,
} from "./repeat";
import type { RepeatEnd, RepeatPeriod, TaskRepeat } from "./types";

function repeat(
  period: RepeatPeriod,
  interval: number,
  end: RepeatEnd,
): TaskRepeat {
  return { period, interval, end };
}

describe("createPresetRepeat", () => {
  it("creates a daily preset", () => {
    expect(createPresetRepeat("day")).toEqual({
      period: "day",
      interval: 1,
      end: { type: "never" },
    });
  });

  it("creates a weekly preset", () => {
    expect(createPresetRepeat("week")).toEqual({
      period: "week",
      interval: 1,
      end: { type: "never" },
    });
  });

  it("creates a monthly preset", () => {
    expect(createPresetRepeat("month")).toEqual({
      period: "month",
      interval: 1,
      end: { type: "never" },
    });
  });

  it("creates a yearly preset", () => {
    expect(createPresetRepeat("year")).toEqual({
      period: "year",
      interval: 1,
      end: { type: "never" },
    });
  });
});

describe("getRepeatPreset", () => {
  it("returns none for a missing repeat", () => {
    expect(getRepeatPreset(null)).toBe("none");
  });

  it("returns the matching preset for every period", () => {
    expect(getRepeatPreset(createPresetRepeat("day"))).toBe("day");
    expect(getRepeatPreset(createPresetRepeat("week"))).toBe("week");
    expect(getRepeatPreset(createPresetRepeat("month"))).toBe("month");
    expect(getRepeatPreset(createPresetRepeat("year"))).toBe("year");
  });

  it("returns custom for a non-preset interval", () => {
    expect(
      getRepeatPreset(repeat("week", 2, { type: "never" })),
    ).toBe("custom");
  });

  it("returns custom for a preset period with an end", () => {
    expect(
      getRepeatPreset(repeat("day", 1, { type: "after_count", count: 10 })),
    ).toBe("custom");
    expect(
      getRepeatPreset(repeat("day", 1, { type: "until", date: "2026-12-31" })),
    ).toBe("custom");
  });
});

describe("formatRepeatSummary", () => {
  it("handles a missing repeat", () => {
    expect(formatRepeatSummary(null)).toBe("Не повторяется");
  });

  it("formats interval 1 summaries", () => {
    expect(formatRepeatSummary(repeat("day", 1, { type: "never" }))).toBe(
      "Каждый день",
    );
    expect(formatRepeatSummary(repeat("week", 1, { type: "never" }))).toBe(
      "Каждую неделю",
    );
    expect(formatRepeatSummary(repeat("month", 1, { type: "never" }))).toBe(
      "Каждый месяц",
    );
    expect(formatRepeatSummary(repeat("year", 1, { type: "never" }))).toBe(
      "Каждый год",
    );
  });

  it("formats interval summaries with Russian pluralization", () => {
    expect(formatRepeatSummary(repeat("day", 14, { type: "never" }))).toBe(
      "Каждые 14 дней",
    );
    expect(formatRepeatSummary(repeat("week", 2, { type: "never" }))).toBe(
      "Каждые 2 недели",
    );
    expect(formatRepeatSummary(repeat("month", 3, { type: "never" }))).toBe(
      "Каждые 3 месяца",
    );
    expect(formatRepeatSummary(repeat("year", 5, { type: "never" }))).toBe(
      "Каждые 5 лет",
    );
  });
});

describe("formatRepeatHint", () => {
  it("formats the never ending", () => {
    expect(
      formatRepeatHint(
        repeat("day", 14, { type: "never" }),
        "2026-11-15",
      ),
    ).toBe(
      "Задачи будут создаваться каждые 14 дней от выбранной даты бесконечно. Вы сможете изменить это свойство в дальнейшем.",
    );
  });

  it("formats the after_count ending", () => {
    expect(
      formatRepeatHint(
        repeat("day", 14, { type: "after_count", count: 10 }),
        "2026-11-15",
      ),
    ).toBe(
      "Будет создано ровно 10 задач с шагом в 14 дней, после чего повторение остановится",
    );
  });

  it("formats the until ending with a numeric date", () => {
    expect(
      formatRepeatHint(
        repeat("week", 2, { type: "until", date: "2026-12-31" }),
        "2026-11-15",
      ),
    ).toBe(
      "Задачи будут создаваться каждые 2 недели до 31.12.2026 включительно",
    );
  });

  it("clamps a past until date to the due date", () => {
    expect(
      formatRepeatHint(
        repeat("day", 3, { type: "until", date: "2026-11-10" }),
        "2026-11-15",
      ),
    ).toBe(
      "Задачи будут создаваться каждые 3 дня до 15.11.2026 включительно",
    );
  });

  it("pluralizes a single task and a single-day interval", () => {
    expect(
      formatRepeatHint(
        repeat("day", 1, { type: "after_count", count: 1 }),
        "2026-11-15",
      ),
    ).toBe(
      "Будет создано ровно 1 задача с шагом в 1 день, после чего повторение остановится",
    );
  });
});

describe("clampRepeatUntil", () => {
  it("raises an earlier until date to the due date", () => {
    const source = repeat("day", 3, {
      type: "until",
      date: "2026-11-10",
    });

    expect(clampRepeatUntil(source, "2026-11-15")).toEqual(
      repeat("day", 3, { type: "until", date: "2026-11-15" }),
    );
    expect(source.end).toEqual({ type: "until", date: "2026-11-10" });
  });

  it("keeps a later until date", () => {
    expect(
      clampRepeatUntil(
        repeat("week", 2, { type: "until", date: "2026-11-20" }),
        "2026-11-15",
      ),
    ).toEqual(repeat("week", 2, { type: "until", date: "2026-11-20" }));
  });

  it("keeps an equal until date", () => {
    expect(
      clampRepeatUntil(
        repeat("month", 1, { type: "until", date: "2026-11-15" }),
        "2026-11-15",
      ),
    ).toEqual(repeat("month", 1, { type: "until", date: "2026-11-15" }));
  });

  it("leaves non-until endings unchanged", () => {
    expect(
      clampRepeatUntil(repeat("year", 1, { type: "never" }), "2026-11-15"),
    ).toEqual(repeat("year", 1, { type: "never" }));
    expect(
      clampRepeatUntil(
        repeat("day", 5, { type: "after_count", count: 3 }),
        "2026-11-15",
      ),
    ).toEqual(repeat("day", 5, { type: "after_count", count: 3 }));
  });
});

describe("isRepeatEqual", () => {
  it("treats two missing repeats as equal", () => {
    expect(isRepeatEqual(null, null)).toBe(true);
  });

  it("treats a missing repeat and an existing repeat as different", () => {
    expect(isRepeatEqual(null, createPresetRepeat("day"))).toBe(false);
    expect(isRepeatEqual(createPresetRepeat("day"), null)).toBe(false);
  });

  it("compares period, interval and a never ending", () => {
    expect(
      isRepeatEqual(
        repeat("week", 2, { type: "never" }),
        repeat("week", 2, { type: "never" }),
      ),
    ).toBe(true);
    expect(
      isRepeatEqual(
        repeat("week", 2, { type: "never" }),
        repeat("day", 2, { type: "never" }),
      ),
    ).toBe(false);
    expect(
      isRepeatEqual(
        repeat("week", 2, { type: "never" }),
        repeat("week", 3, { type: "never" }),
      ),
    ).toBe(false);
  });

  it("distinguishes ending types", () => {
    expect(
      isRepeatEqual(
        repeat("day", 1, { type: "never" }),
        repeat("day", 1, { type: "after_count", count: 1 }),
      ),
    ).toBe(false);
  });

  it("compares after_count endings by count", () => {
    expect(
      isRepeatEqual(
        repeat("day", 1, { type: "after_count", count: 10 }),
        repeat("day", 1, { type: "after_count", count: 10 }),
      ),
    ).toBe(true);
    expect(
      isRepeatEqual(
        repeat("day", 1, { type: "after_count", count: 10 }),
        repeat("day", 1, { type: "after_count", count: 11 }),
      ),
    ).toBe(false);
  });

  it("compares until endings by date", () => {
    expect(
      isRepeatEqual(
        repeat("month", 2, { type: "until", date: "2026-12-31" }),
        repeat("month", 2, { type: "until", date: "2026-12-31" }),
      ),
    ).toBe(true);
    expect(
      isRepeatEqual(
        repeat("month", 2, { type: "until", date: "2026-12-31" }),
        repeat("month", 2, { type: "until", date: "2027-01-01" }),
      ),
    ).toBe(false);
  });
});
