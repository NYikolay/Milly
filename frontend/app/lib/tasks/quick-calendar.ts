import { addDays } from "./date-time";

export const QUICK_CALENDAR_DAYS = 90;
export const QUICK_CALENDAR_PILL_WIDTH = 56;
export const QUICK_CALENDAR_GAP = 10;
export const QUICK_CALENDAR_PITCH =
  QUICK_CALENDAR_PILL_WIDTH + QUICK_CALENDAR_GAP;
export const QUICK_CALENDAR_INSET = 15;

interface QuickCalendarViewport {
  scrollLeft: number;
  clientWidth: number;
  scrollWidth: number;
}

export function buildQuickCalendarDates(
  today: string,
  selectedDate: string | null,
): string[] {
  const dates = Array.from({ length: QUICK_CALENDAR_DAYS + 1 }, (_, index) =>
    addDays(today, index),
  );

  if (selectedDate !== null && !dates.includes(selectedDate)) {
    dates.push(selectedDate);
    dates.sort();
  }

  return dates;
}

export function resolveQuickCalendarDate(
  current: string | null,
  tapped: string,
): string | null {
  return current === tapped ? null : tapped;
}

export function getQuickCalendarAnchorIndex(scrollLeft: number): number {
  return Math.max(
    0,
    Math.ceil((scrollLeft - QUICK_CALENDAR_INSET) / QUICK_CALENDAR_PITCH),
  );
}

export function shouldShowQuickCalendarRightFade(
  state: QuickCalendarViewport,
): boolean {
  return state.scrollLeft + state.clientWidth < state.scrollWidth - 1;
}
