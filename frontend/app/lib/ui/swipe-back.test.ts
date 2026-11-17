import { describe, expect, it, vi } from "vitest";

import {
  SWIPE_BACK_EDGE_PX,
  SWIPE_BACK_OVERLAY_SELECTOR,
  SWIPE_BACK_REVERSE_CANCEL_PX,
  SWIPE_BACK_TOP_LEVEL_PATHS,
  cancelSwipeBack,
  didSwipeBackActivate,
  isSwipeBackOverlayOpen,
  isSwipeBackRoute,
  isSwipeBackStart,
  moveSwipeBack,
  releaseSwipeBack,
  shouldDetachSwipeBackScrollGuard,
  shouldPreventSwipeBackTouchMove,
  shouldTriggerSwipeBack,
  startSwipeBack,
  swipeBackIndicatorProgress,
  swipeBackProgress,
} from "./swipe-back";

describe("isSwipeBackRoute", () => {
  it("disables every top-level route", () => {
    for (const path of ["/", "/tasks", "/tasks/search", "/tasks/projects"]) {
      expect(isSwipeBackRoute(path)).toBe(false);
    }
  });

  it("pins the top-level path list", () => {
    expect(SWIPE_BACK_TOP_LEVEL_PATHS).toEqual([
      "/",
      "/tasks",
      "/tasks/search",
      "/tasks/projects",
    ]);
  });

  it("enables nested routes", () => {
    for (const path of [
      "/tasks/42",
      "/tasks/42/edit",
      "/tasks/series/7/occurrences/2026-11-06",
      "/tasks/series/7/occurrences/2026-11-06/edit",
      "/tasks/42/reminders",
      "/tasks/42/priority",
      "/tasks/42/project",
      "/tasks/42/labels",
      "/tasks/projects/new",
      "/tasks/projects/archive",
      "/tasks/projects/7/edit",
    ]) {
      expect(isSwipeBackRoute(path)).toBe(true);
    }
  });
});

describe("isSwipeBackOverlayOpen", () => {
  it("is false without a root", () => {
    expect(isSwipeBackOverlayOpen(null)).toBe(false);
  });

  it("pins the overlay selector roles", () => {
    expect(SWIPE_BACK_OVERLAY_SELECTOR).toContain(
      '[role="dialog"][aria-modal="true"]',
    );
    expect(SWIPE_BACK_OVERLAY_SELECTOR).toContain('[role="listbox"]');
    expect(SWIPE_BACK_OVERLAY_SELECTOR).toContain('[role="menu"]');
  });

  it("queries the shared overlay selector", () => {
    const root = {
      querySelector: vi.fn(() => null),
    } as unknown as Pick<ParentNode, "querySelector">;

    expect(isSwipeBackOverlayOpen(root)).toBe(false);
    expect(root.querySelector).toHaveBeenCalledWith(
      SWIPE_BACK_OVERLAY_SELECTOR,
    );
  });

  it("detects an open overlay", () => {
    const root = {
      querySelector: vi.fn(() => ({})),
    } as unknown as Pick<ParentNode, "querySelector">;

    expect(isSwipeBackOverlayOpen(root)).toBe(true);
  });
});

describe("swipe thresholds", () => {
  it("uses the left edge zone", () => {
    expect(isSwipeBackStart(SWIPE_BACK_EDGE_PX)).toBe(true);
    expect(isSwipeBackStart(SWIPE_BACK_EDGE_PX + 1)).toBe(false);
  });

  it("maps distance to progress", () => {
    expect(swipeBackProgress(-5)).toBe(0);
    expect(swipeBackProgress(48)).toBe(0.5);
    expect(swipeBackProgress(200)).toBe(1);
  });

  it("pins trigger thresholds", () => {
    expect(shouldTriggerSwipeBack(72, 1000)).toBe(true);
    expect(shouldTriggerSwipeBack(71, 1000)).toBe(false);
    expect(shouldTriggerSwipeBack(32, 64)).toBe(true);
    expect(shouldTriggerSwipeBack(31, 62)).toBe(false);
    expect(shouldTriggerSwipeBack(32, 65)).toBe(false);
  });
});

describe("swipe gesture state machine", () => {
  const started = startSwipeBack(1, 10, 100, 1000);

  it("activates on horizontal movement", () => {
    const gesture = moveSwipeBack(started, 1, 30, 101);

    expect(gesture.phase).toBe("active");
    expect(gesture.progress).toBeCloseTo(20 / 96);
  });

  it("activates at exactly the activation distance", () => {
    expect(moveSwipeBack(started, 1, 18, 100).phase).toBe("active");
    expect(moveSwipeBack(started, 1, 17, 100).phase).toBe("pending");
  });

  it("cancels on vertical movement", () => {
    expect(moveSwipeBack(started, 1, 11, 130).phase).toBe("idle");
  });

  it("cancels at exactly the vertical cancel distance", () => {
    expect(moveSwipeBack(started, 1, 10, 112).phase).toBe("idle");
    expect(moveSwipeBack(started, 1, 10, 111).phase).toBe("pending");
  });

  it("cancels on leftward movement", () => {
    expect(moveSwipeBack(started, 1, 2, 100).phase).toBe("idle");
  });

  it("ignores another pointer while pending", () => {
    expect(moveSwipeBack(started, 2, 90, 100)).toEqual(started);
  });

  it("clamps active progress", () => {
    const gesture = moveSwipeBack(started, 1, 210, 100);

    expect(gesture.phase).toBe("active");
    expect(gesture.progress).toBe(1);
  });

  it("keeps the gesture active and clamps progress at zero", () => {
    const active = moveSwipeBack(started, 1, 90, 101);
    const back = moveSwipeBack(active, 1, 0, 101);

    expect(back.phase).toBe("active");
    expect(back.progress).toBe(0);
  });

  it("triggers by distance", () => {
    const gesture = moveSwipeBack(started, 1, 90, 101);

    expect(releaseSwipeBack(gesture, 1, 90, 101, 2000).trigger).toBe(true);
  });

  it("triggers on a fast flick", () => {
    const gesture = moveSwipeBack(started, 1, 50, 101);

    expect(releaseSwipeBack(gesture, 1, 50, 101, 1050).trigger).toBe(true);
  });

  it("does not trigger a slow short drag", () => {
    const gesture = moveSwipeBack(started, 1, 50, 101);

    expect(releaseSwipeBack(gesture, 1, 50, 101, 1500).trigger).toBe(false);
  });

  it("does not trigger from pending", () => {
    expect(releaseSwipeBack(started, 1, 16, 100, 1500).trigger).toBe(false);
  });

  it("uses the release position to activate without a move event", () => {
    expect(releaseSwipeBack(started, 1, 90, 100, 1100).trigger).toBe(true);
  });

  it("uses the release position to cancel a long drag", () => {
    const gesture = moveSwipeBack(started, 1, 90, 101);

    expect(releaseSwipeBack(gesture, 1, 20, 101, 2000).trigger).toBe(false);
  });

  it("ignores release from another pointer", () => {
    const result = releaseSwipeBack(started, 2, 200, 100, 2000);

    expect(result.trigger).toBe(false);
    expect(result.gesture.phase).toBe("idle");
  });

  it("is idempotent after release", () => {
    const gesture = moveSwipeBack(started, 1, 90, 101);
    const first = releaseSwipeBack(gesture, 1, 90, 101, 2000);
    const second = releaseSwipeBack(first.gesture, 1, 90, 101, 2001);

    expect(first.trigger).toBe(true);
    expect(second.trigger).toBe(false);
  });

  it("resets on cancel", () => {
    expect(cancelSwipeBack().phase).toBe("idle");
  });
});

describe("sticky indicator and reverse cancel", () => {
  it("pins the widened edge zone", () => {
    expect(SWIPE_BACK_EDGE_PX).toBe(40);
  });

  it("keeps the indicator visible once active", () => {
    expect(swipeBackIndicatorProgress(0)).toBe(0.7);
    expect(swipeBackIndicatorProgress(0.4)).toBe(0.7);
    expect(swipeBackIndicatorProgress(0.85)).toBe(0.85);
    expect(swipeBackIndicatorProgress(1)).toBe(1);
  });

  it("reports activation only on the active transition", () => {
    const pending = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(pending, 1, 30, 101);

    expect(didSwipeBackActivate(pending, active)).toBe(true);
    expect(didSwipeBackActivate(active, active)).toBe(false);
    expect(didSwipeBackActivate(pending, pending)).toBe(false);
    expect(didSwipeBackActivate(active, cancelSwipeBack())).toBe(false);
  });

  it("keeps the gesture active on a small return", () => {
    const started = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(started, 1, 90, 101);
    const returned = moveSwipeBack(active, 1, -5, 101);

    expect(returned.phase).toBe("active");
    expect(returned.progress).toBe(0);
  });

  it("cancels after a deliberate reverse swipe", () => {
    const started = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(started, 1, 90, 101);

    expect(SWIPE_BACK_REVERSE_CANCEL_PX).toBe(16);
    expect(moveSwipeBack(active, 1, -6, 101).phase).toBe("idle");
  });
});

describe("touchmove scroll guard", () => {
  const started = startSwipeBack(1, 10, 100, 1000);

  it("blocks scrolling for a horizontal pending gesture", () => {
    expect(shouldPreventSwipeBackTouchMove(started, 18, 101)).toBe(true);
    expect(shouldPreventSwipeBackTouchMove(started, 18, 108)).toBe(false);
    expect(shouldPreventSwipeBackTouchMove(started, 8, 100)).toBe(false);
  });

  it("keeps blocking while the active gesture is held", () => {
    const active = moveSwipeBack(started, 1, 90, 101);

    expect(shouldPreventSwipeBackTouchMove(active, 0, 100)).toBe(true);
    expect(shouldPreventSwipeBackTouchMove(active, -6, 100)).toBe(false);
  });

  it("never blocks an idle gesture", () => {
    expect(
      shouldPreventSwipeBackTouchMove(cancelSwipeBack(), 90, 100),
    ).toBe(false);
  });

  it("detaches the guard only when the gesture leaves for idle", () => {
    const pending = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(pending, 1, 30, 101);

    expect(shouldDetachSwipeBackScrollGuard(pending)).toBe(false);
    expect(shouldDetachSwipeBackScrollGuard(active)).toBe(false);
    expect(shouldDetachSwipeBackScrollGuard(cancelSwipeBack())).toBe(true);
  });
});
