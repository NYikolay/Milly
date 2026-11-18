import { useEffect, useRef, useState } from "react";
import type {
  PointerEvent as ReactPointerEvent,
  ReactElement,
} from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import chevronLeftIcon from "~/assets/icons/chevron-left.svg";
import chevronRightIcon from "~/assets/icons/chevron-right.svg";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import {
  formatMonthTitle,
  getMonthGrid,
  isDateInRange,
} from "~/lib/tasks/date-time";
import type { MonthCell } from "~/lib/tasks/date-time";
import {
  getCalendarSwipeDirection,
  isCalendarSwipePointer,
  resolveCalendarMonthSwipe,
  shouldCancelCalendarSwipe,
} from "~/lib/ui/calendar-swipe";

const DEFAULT_MIN_DATE = "2025-01-01";
const DEFAULT_MAX_DATE = "2100-12-31";
const WEEKDAYS = ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"];
const DAYS_PER_WEEK = 7;

interface MonthView {
  year: number;
  month: number;
}

interface CalendarSwipeGesture {
  pointerId: number;
  startX: number;
  startY: number;
  startedAt: number;
}

export interface CalendarProps {
  value: string;
  today?: string;
  minDate?: string;
  maxDate?: string;
  onSelect: (date: string) => void;
  className?: string;
}

function toMonth(date: string): MonthView {
  const [year, month] = date.split("-").map(Number);

  return { year, month };
}

function compareMonths(left: MonthView, right: MonthView): number {
  return left.year * 12 + left.month - (right.year * 12 + right.month);
}

function shiftMonth(view: MonthView, delta: number): MonthView {
  const index = view.year * 12 + (view.month - 1) + delta;

  return {
    year: Math.floor(index / 12),
    month: (index % 12) + 1,
  };
}

function chunkWeeks(cells: MonthCell[]): MonthCell[][] {
  const weeks: MonthCell[][] = [];

  for (let index = 0; index < cells.length; index += DAYS_PER_WEEK) {
    weeks.push(cells.slice(index, index + DAYS_PER_WEEK));
  }

  return weeks;
}

const NAVIGATION_BUTTON_CLASSES =
  "flex size-11 -m-[10px] items-center justify-center rounded-full text-app-accent active:opacity-70 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export function Calendar({
  value,
  today,
  minDate = DEFAULT_MIN_DATE,
  maxDate = DEFAULT_MAX_DATE,
  onSelect,
  className,
}: CalendarProps): ReactElement {
  const [view, setView] = useState<MonthView>(() => toMonth(value));
  const [direction, setDirection] = useState<1 | -1>(1);
  const viewRef = useRef(view);
  const swipeGestureRef = useRef<CalendarSwipeGesture | null>(null);
  const shouldReduceMotion = useReducedMotion();

  useEffect(() => {
    viewRef.current = view;
  }, [view]);

  useEffect(() => {
    const current = viewRef.current;
    const next = toMonth(value);

    if (compareMonths(current, next) === 0) {
      return;
    }

    setDirection(compareMonths(next, current) > 0 ? 1 : -1);
    setView(next);
  }, [value]);

  const title = formatMonthTitle(view.year, view.month);
  const weeks = chunkWeeks(getMonthGrid(view.year, view.month));
  const minView = toMonth(minDate);
  const maxView = toMonth(maxDate);
  const canGoPrevious = compareMonths(view, minView) > 0;
  const canGoNext = compareMonths(view, maxView) < 0;

  function goToMonth(delta: 1 | -1) {
    setDirection(delta);
    setView((current) => shiftMonth(current, delta));
  }

  function handleSelect(cell: MonthCell) {
    if (!isDateInRange(cell.date, minDate, maxDate)) {
      return;
    }

    if (!cell.inCurrentMonth) {
      const next = toMonth(cell.date);
      setDirection(compareMonths(next, view) > 0 ? 1 : -1);
      setView(next);
    }

    onSelect(cell.date);
  }

  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (!isCalendarSwipePointer(event.pointerType, event.isPrimary)) {
      return;
    }

    swipeGestureRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      startedAt: performance.now(),
    };
  }

  function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>) {
    const gesture = swipeGestureRef.current;

    if (!gesture || gesture.pointerId !== event.pointerId) {
      return;
    }

    swipeGestureRef.current = null;

    const delta = resolveCalendarMonthSwipe(
      getCalendarSwipeDirection(
        event.clientX - gesture.startX,
        event.clientY - gesture.startY,
        performance.now() - gesture.startedAt,
      ),
      canGoPrevious,
      canGoNext,
    );

    if (delta !== null) {
      goToMonth(delta);
    }
  }

  function cancelSwipeForPointer(pointerId: number) {
    if (
      shouldCancelCalendarSwipe(
        swipeGestureRef.current?.pointerId ?? null,
        pointerId,
      )
    ) {
      swipeGestureRef.current = null;
    }
  }

  function handlePointerCancel(event: ReactPointerEvent<HTMLDivElement>) {
    cancelSwipeForPointer(event.pointerId);
  }

  function handlePointerLeave(event: ReactPointerEvent<HTMLDivElement>) {
    cancelSwipeForPointer(event.pointerId);
  }

  return (
    <div className={cn("w-full", className)}>
      <div className="flex items-center justify-between">
        <button
          aria-label="Предыдущий месяц"
          className={NAVIGATION_BUTTON_CLASSES}
          disabled={!canGoPrevious}
          onClick={() => goToMonth(-1)}
          type="button"
        >
          <AssetIcon className="size-6" src={chevronLeftIcon} />
        </button>
        <h3 className="text-[17px] font-semibold leading-[1.4] text-app-text">
          {title}
        </h3>
        <button
          aria-label="Следующий месяц"
          className={NAVIGATION_BUTTON_CLASSES}
          disabled={!canGoNext}
          onClick={() => goToMonth(1)}
          type="button"
        >
          <AssetIcon className="size-6" src={chevronRightIcon} />
        </button>
      </div>
      <div
        className="relative mt-4 touch-pan-y overflow-hidden"
        onPointerCancel={handlePointerCancel}
        onPointerDown={handlePointerDown}
        onPointerLeave={handlePointerLeave}
        onPointerUp={handlePointerUp}
      >
        <AnimatePresence custom={direction} initial={false} mode="wait">
          <motion.div
            animate="center"
            className="bg-app-card"
            custom={direction}
            exit="exit"
            initial="enter"
            key={`${view.year}-${view.month}`}
            transition={{
              duration: shouldReduceMotion ? 0 : 0.18,
              ease: "easeOut",
            }}
            variants={{
              enter: (dir: number) => ({
                opacity: 0,
                x: shouldReduceMotion ? 0 : dir * 24,
              }),
              center: { opacity: 1, x: 0 },
              exit: (dir: number) => ({
                opacity: 0,
                x: shouldReduceMotion ? 0 : dir * -24,
              }),
            }}
          >
            <div aria-label={title} role="grid">
              <div className="grid grid-cols-7" role="row">
                {WEEKDAYS.map((weekday) => (
                  <span
                    className="flex h-[18px] items-center justify-center text-[11px] text-app-text-secondary"
                    key={weekday}
                    role="columnheader"
                  >
                    {weekday}
                  </span>
                ))}
              </div>
              {weeks.map((week) => (
                <div className="grid grid-cols-7" key={week[0]?.date} role="row">
                  {week.map((cell) => {
                    const isSelected = cell.date === value;
                    const isDisabled = !isDateInRange(
                      cell.date,
                      minDate,
                      maxDate,
                    );

                    return (
                      <button
                        aria-current={cell.date === today ? "date" : undefined}
                        aria-selected={isSelected}
                        className={cn(
                          "mx-auto flex h-9 w-12 max-w-full items-center justify-center rounded-full bg-app-card text-[15px] active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:cursor-not-allowed",
                          isSelected
                            ? "font-semibold text-white"
                            : cell.inCurrentMonth
                              ? "text-app-text"
                              : "text-app-faint",
                          isDisabled && "opacity-40",
                        )}
                        disabled={isDisabled}
                        key={cell.date}
                        onClick={() => handleSelect(cell)}
                        role="gridcell"
                        type="button"
                      >
                        <span
                          className={cn(
                            "flex size-9 items-center justify-center rounded-full",
                            isSelected ? "bg-app-accent" : "bg-app-card",
                          )}
                        >
                          {cell.day}
                        </span>
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
