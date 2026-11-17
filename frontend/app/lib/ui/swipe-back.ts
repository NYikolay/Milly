export const SWIPE_BACK_EDGE_PX = 40;
export const SWIPE_BACK_ACTIVATE_PX = 8;
export const SWIPE_BACK_CANCEL_PX = 12;
export const SWIPE_BACK_REVERSE_CANCEL_PX = 16;
export const SWIPE_BACK_HORIZONTAL_RATIO = 1.25;
export const SWIPE_BACK_PROGRESS_PX = 96;
export const SWIPE_BACK_TRIGGER_PX = 72;
export const SWIPE_BACK_FLICK_PX = 32;
export const SWIPE_BACK_FLICK_VELOCITY = 0.5;
export const SWIPE_BACK_INDICATOR_MIN_PROGRESS = 0.7;
export const SWIPE_BACK_TOP_LEVEL_PATHS: readonly string[] = [
  "/",
  "/tasks",
  "/tasks/search",
  "/tasks/projects",
];
export const SWIPE_BACK_OVERLAY_SELECTOR =
  '[role="dialog"][aria-modal="true"], [role="listbox"], [role="menu"]';

export type SwipeBackPhase = "idle" | "pending" | "active";

export interface SwipeBackGesture {
  phase: SwipeBackPhase;
  pointerId: number;
  startX: number;
  startY: number;
  startedAt: number;
  progress: number;
}

export function isSwipeBackStart(clientX: number): boolean {
  return clientX <= SWIPE_BACK_EDGE_PX;
}

export function isSwipeBackRoute(pathname: string): boolean {
  return !SWIPE_BACK_TOP_LEVEL_PATHS.includes(pathname);
}

export function isSwipeBackOverlayOpen(
  root: Pick<ParentNode, "querySelector"> | null,
): boolean {
  if (!root) {
    return false;
  }

  return root.querySelector(SWIPE_BACK_OVERLAY_SELECTOR) !== null;
}

export function swipeBackProgress(distance: number): number {
  return Math.min(1, Math.max(0, distance / SWIPE_BACK_PROGRESS_PX));
}

export function swipeBackIndicatorProgress(progress: number): number {
  return Math.max(SWIPE_BACK_INDICATOR_MIN_PROGRESS, Math.min(1, progress));
}

export function didSwipeBackActivate(
  previous: SwipeBackGesture,
  next: SwipeBackGesture,
): boolean {
  return previous.phase !== "active" && next.phase === "active";
}

export function shouldPreventSwipeBackTouchMove(
  gesture: SwipeBackGesture,
  x: number,
  y: number,
): boolean {
  if (gesture.phase === "idle") {
    return false;
  }

  if (gesture.phase === "active") {
    return x - gesture.startX > -SWIPE_BACK_REVERSE_CANCEL_PX;
  }

  const dx = x - gesture.startX;
  const dy = y - gesture.startY;

  return (
    dx >= SWIPE_BACK_ACTIVATE_PX &&
    dx > Math.abs(dy) * SWIPE_BACK_HORIZONTAL_RATIO
  );
}

export function shouldDetachSwipeBackScrollGuard(
  gesture: SwipeBackGesture,
): boolean {
  return gesture.phase === "idle";
}

export function shouldTriggerSwipeBack(
  distance: number,
  elapsedMs: number,
): boolean {
  if (distance >= SWIPE_BACK_TRIGGER_PX) {
    return true;
  }

  return (
    distance >= SWIPE_BACK_FLICK_PX &&
    distance / Math.max(elapsedMs, 1) >= SWIPE_BACK_FLICK_VELOCITY
  );
}

export function cancelSwipeBack(): SwipeBackGesture {
  return {
    phase: "idle",
    pointerId: -1,
    startX: 0,
    startY: 0,
    startedAt: 0,
    progress: 0,
  };
}

export function startSwipeBack(
  pointerId: number,
  x: number,
  y: number,
  now: number,
): SwipeBackGesture {
  return {
    phase: "pending",
    pointerId,
    startX: x,
    startY: y,
    startedAt: now,
    progress: 0,
  };
}

export function moveSwipeBack(
  gesture: SwipeBackGesture,
  pointerId: number,
  x: number,
  y: number,
): SwipeBackGesture {
  if (gesture.phase === "idle" || gesture.pointerId !== pointerId) {
    return gesture;
  }

  const dx = x - gesture.startX;
  const dy = y - gesture.startY;

  if (gesture.phase === "pending") {
    if (dx < 0) {
      return cancelSwipeBack();
    }

    if (Math.abs(dy) >= SWIPE_BACK_CANCEL_PX && Math.abs(dy) > dx) {
      return cancelSwipeBack();
    }

    if (
      dx < SWIPE_BACK_ACTIVATE_PX ||
      dx <= Math.abs(dy) * SWIPE_BACK_HORIZONTAL_RATIO
    ) {
      return gesture;
    }

    return { ...gesture, phase: "active", progress: swipeBackProgress(dx) };
  }

  if (dx <= -SWIPE_BACK_REVERSE_CANCEL_PX) {
    return cancelSwipeBack();
  }

  return { ...gesture, progress: swipeBackProgress(dx) };
}

export function releaseSwipeBack(
  gesture: SwipeBackGesture,
  pointerId: number,
  x: number,
  y: number,
  now: number,
): { gesture: SwipeBackGesture; trigger: boolean } {
  if (gesture.phase === "idle" || gesture.pointerId !== pointerId) {
    return { gesture: cancelSwipeBack(), trigger: false };
  }

  const moved = moveSwipeBack(gesture, pointerId, x, y);

  if (moved.phase !== "active") {
    return { gesture: cancelSwipeBack(), trigger: false };
  }

  const distance = x - moved.startX;
  const elapsedMs = now - moved.startedAt;

  return {
    gesture: cancelSwipeBack(),
    trigger: shouldTriggerSwipeBack(distance, elapsedMs),
  };
}
