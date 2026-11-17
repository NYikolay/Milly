export const CALENDAR_SWIPE_TRIGGER_PX = 40;
export const CALENDAR_SWIPE_FLICK_PX = 20;
export const CALENDAR_SWIPE_FLICK_VELOCITY = 0.35;
export const CALENDAR_SWIPE_HORIZONTAL_RATIO = 1.25;

export function isCalendarSwipePointer(
  pointerType: string,
  isPrimary: boolean,
): boolean {
  return isPrimary && pointerType === "touch";
}

export function shouldCancelCalendarSwipe(
  activePointerId: number | null,
  pointerId: number,
): boolean {
  return activePointerId === pointerId;
}

export function getCalendarSwipeDirection(
  dx: number,
  dy: number,
  elapsedMs: number,
): -1 | 1 | null {
  const distance = Math.abs(dx);

  if (distance < CALENDAR_SWIPE_FLICK_PX) {
    return null;
  }

  if (distance <= Math.abs(dy) * CALENDAR_SWIPE_HORIZONTAL_RATIO) {
    return null;
  }

  const isTriggered =
    distance >= CALENDAR_SWIPE_TRIGGER_PX ||
    distance / Math.max(elapsedMs, 1) >= CALENDAR_SWIPE_FLICK_VELOCITY;

  if (!isTriggered) {
    return null;
  }

  return dx < 0 ? 1 : -1;
}

export function resolveCalendarMonthSwipe(
  direction: -1 | 1 | null,
  canGoPrevious: boolean,
  canGoNext: boolean,
): -1 | 1 | null {
  if (direction === 1) {
    return canGoNext ? direction : null;
  }

  if (direction === -1) {
    return canGoPrevious ? direction : null;
  }

  return null;
}
