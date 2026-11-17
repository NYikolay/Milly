import { describe, expect, it } from "vitest";

import {
  CALENDAR_SWIPE_FLICK_PX,
  CALENDAR_SWIPE_TRIGGER_PX,
  getCalendarSwipeDirection,
  isCalendarSwipePointer,
  resolveCalendarMonthSwipe,
  shouldCancelCalendarSwipe,
} from "./calendar-swipe";

describe("getCalendarSwipeDirection", () => {
  it("returns next month for a left swipe beyond the distance threshold", () => {
    expect(
      getCalendarSwipeDirection(-CALENDAR_SWIPE_TRIGGER_PX, 0, 500),
    ).toBe(1);
  });

  it("returns previous month for a right swipe beyond the distance threshold", () => {
    expect(getCalendarSwipeDirection(CALENDAR_SWIPE_TRIGGER_PX, 0, 500)).toBe(
      -1,
    );
  });

  it("returns null below the distance and flick thresholds", () => {
    expect(
      getCalendarSwipeDirection(-(CALENDAR_SWIPE_FLICK_PX - 1), 0, 10),
    ).toBeNull();
  });

  it("triggers on a short fast flick", () => {
    expect(getCalendarSwipeDirection(-CALENDAR_SWIPE_FLICK_PX, 0, 40)).toBe(1);
  });

  it("returns null for a slow short drag", () => {
    expect(
      getCalendarSwipeDirection(-(CALENDAR_SWIPE_TRIGGER_PX - 1), 0, 5000),
    ).toBeNull();
  });

  it("returns null when vertical movement dominates", () => {
    expect(
      getCalendarSwipeDirection(-CALENDAR_SWIPE_TRIGGER_PX, 40, 500),
    ).toBeNull();
  });

  it("treats zero elapsed time as one millisecond", () => {
    expect(getCalendarSwipeDirection(-CALENDAR_SWIPE_FLICK_PX, 0, 0)).toBe(1);
  });
});

describe("isCalendarSwipePointer", () => {
  it("accepts the primary touch pointer", () => {
    expect(isCalendarSwipePointer("touch", true)).toBe(true);
  });

  it("rejects mouse and pen pointers", () => {
    expect(isCalendarSwipePointer("mouse", true)).toBe(false);
    expect(isCalendarSwipePointer("pen", true)).toBe(false);
  });

  it("rejects secondary pointers", () => {
    expect(isCalendarSwipePointer("touch", false)).toBe(false);
  });
});

describe("shouldCancelCalendarSwipe", () => {
  it("cancels the active pointer", () => {
    expect(shouldCancelCalendarSwipe(3, 3)).toBe(true);
  });

  it("ignores other pointers", () => {
    expect(shouldCancelCalendarSwipe(3, 4)).toBe(false);
  });

  it("ignores events without an active gesture", () => {
    expect(shouldCancelCalendarSwipe(null, 3)).toBe(false);
  });
});

describe("resolveCalendarMonthSwipe", () => {
  it("passes the swipe through when the target month exists", () => {
    expect(resolveCalendarMonthSwipe(1, true, true)).toBe(1);
    expect(resolveCalendarMonthSwipe(-1, true, true)).toBe(-1);
  });

  it("blocks the next month at the maximum bound", () => {
    expect(resolveCalendarMonthSwipe(1, true, false)).toBeNull();
  });

  it("blocks the previous month at the minimum bound", () => {
    expect(resolveCalendarMonthSwipe(-1, false, true)).toBeNull();
  });

  it("passes null through", () => {
    expect(resolveCalendarMonthSwipe(null, true, true)).toBeNull();
  });
});
