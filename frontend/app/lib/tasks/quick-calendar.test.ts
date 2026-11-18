import { describe, expect, it } from "vitest";

import { addDays } from "./date-time";
import {
  QUICK_CALENDAR_DAYS,
  buildQuickCalendarDates,
  getQuickCalendarAnchorIndex,
  resolveQuickCalendarDate,
  shouldShowQuickCalendarRightFade,
} from "./quick-calendar";

describe("buildQuickCalendarDates", () => {
  it("builds today plus 90 days inclusive", () => {
    const dates = buildQuickCalendarDates("2026-11-18", null);

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 1);
    expect(dates[0]).toBe("2026-11-18");
    expect(dates.at(-1)).toBe(addDays("2026-11-18", QUICK_CALENDAR_DAYS));
  });

  it("keeps an in-range selected date exactly once", () => {
    const dates = buildQuickCalendarDates("2026-11-18", "2026-11-20");

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 1);
    expect(dates.filter((date) => date === "2026-11-20")).toHaveLength(1);
  });

  it("prepends a selected date before today", () => {
    const dates = buildQuickCalendarDates("2026-11-18", "2026-11-17");

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 2);
    expect(dates[0]).toBe("2026-11-17");
    expect(dates[1]).toBe("2026-11-18");
  });

  it("appends a selected date after the window", () => {
    const dates = buildQuickCalendarDates("2026-11-18", "2027-03-01");

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 2);
    expect(dates.at(-1)).toBe("2027-03-01");
  });
});

describe("resolveQuickCalendarDate", () => {
  it("selects a new date", () => {
    expect(resolveQuickCalendarDate(null, "2026-11-20")).toBe("2026-11-20");
  });

  it("clears the same date", () => {
    expect(resolveQuickCalendarDate("2026-11-20", "2026-11-20")).toBeNull();
  });

  it("switches to another date", () => {
    expect(resolveQuickCalendarDate("2026-11-20", "2026-11-21")).toBe(
      "2026-11-21",
    );
  });
});

describe("getQuickCalendarAnchorIndex", () => {
  it("finds the first fully visible pill", () => {
    expect(getQuickCalendarAnchorIndex(0)).toBe(0);
    expect(getQuickCalendarAnchorIndex(15)).toBe(0);
    expect(getQuickCalendarAnchorIndex(16)).toBe(1);
    expect(getQuickCalendarAnchorIndex(81)).toBe(1);
    expect(getQuickCalendarAnchorIndex(82)).toBe(2);
  });
});

describe("shouldShowQuickCalendarRightFade", () => {
  it("shows the fade while content remains to the right", () => {
    expect(
      shouldShowQuickCalendarRightFade({
        scrollLeft: 0,
        clientWidth: 350,
        scrollWidth: 6000,
      }),
    ).toBe(true);
  });

  it("hides the fade at the end", () => {
    expect(
      shouldShowQuickCalendarRightFade({
        scrollLeft: 5650,
        clientWidth: 350,
        scrollWidth: 6000,
      }),
    ).toBe(false);
  });
});
