import { useEffect, useRef, useState } from "react";
import type { ReactElement, UIEvent } from "react";
import { useReducedMotion } from "motion/react";

import calendarTaskIcon from "~/assets/icons/calendar-task.svg?no-inline";
import calendarIcon from "~/assets/icons/calendar.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import {
  formatQuickCalendarMonthTitle,
  formatQuickCalendarWeekday,
  formatScheduleDate,
} from "~/lib/tasks/date-time";
import {
  buildQuickCalendarDates,
  getQuickCalendarAnchorIndex,
  QUICK_CALENDAR_PITCH,
  shouldShowQuickCalendarRightFade,
} from "~/lib/tasks/quick-calendar";

export interface QuickCalendarProps {
  today: string;
  selectedDate: string | null;
  onSelectDate: (date: string) => void;
  onOpenCalendar: () => void;
}

export function QuickCalendar({
  today,
  selectedDate,
  onSelectDate,
  onOpenCalendar,
}: QuickCalendarProps): ReactElement {
  const dates = buildQuickCalendarDates(today, selectedDate);
  const activeIndex =
    selectedDate === null ? null : dates.indexOf(selectedDate);
  const reduceMotion = useReducedMotion();
  const scrollRef = useRef<HTMLDivElement>(null);
  const [monthIndex, setMonthIndex] = useState(0);
  const [rightFade, setRightFade] = useState(true);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      left: Math.max(0, activeIndex ?? 0) * QUICK_CALENDAR_PITCH,
      behavior: reduceMotion ? "auto" : "smooth",
    });
  }, [selectedDate, today, reduceMotion]);

  useEffect(() => {
    const container = scrollRef.current;

    if (!container) {
      return;
    }

    const update = () => {
      setRightFade(
        shouldShowQuickCalendarRightFade({
          scrollLeft: container.scrollLeft,
          clientWidth: container.clientWidth,
          scrollWidth: container.scrollWidth,
        }),
      );
    };

    update();

    if (typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver(update);
    observer.observe(container);

    return () => observer.disconnect();
  }, []);

  function handleScroll(event: UIEvent<HTMLDivElement>) {
    const container = event.currentTarget;

    setMonthIndex(
      Math.min(
        dates.length - 1,
        getQuickCalendarAnchorIndex(container.scrollLeft),
      ),
    );
    setRightFade(
      shouldShowQuickCalendarRightFade({
        scrollLeft: container.scrollLeft,
        clientWidth: container.clientWidth,
        scrollWidth: container.scrollWidth,
      }),
    );
  }

  return (
    <section
      aria-label="Быстрый календарь"
      className="relative overflow-hidden rounded-[28px] bg-app-card px-[15px] pt-[15px] pb-[15px] shadow-[var(--app-calendar-shadow)]"
    >
      <div
        className="-mx-[15px] flex touch-pan-x gap-[10px] overflow-x-auto px-[15px] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
        onScroll={handleScroll}
        ref={scrollRef}
      >
        {dates.map((date) => {
          const active = date === selectedDate;
          const isToday = date === today;
          const numberTone = active
            ? "text-app-calendar-active-text"
            : "text-app-text";
          const weekdayTone = active
            ? "text-app-calendar-active-text"
            : "text-app-calendar-weekday";
          const todayDotTone = active
            ? "bg-app-calendar-active-text"
            : "bg-app-accent";

          return (
            <button
              aria-label={formatScheduleDate(date)}
              aria-pressed={active}
              className={cn(
                "flex h-[62px] w-[56px] shrink-0 flex-col items-center justify-center gap-[2px] rounded-[18px] border transition-[background-color,border-color,color,transform] duration-200 ease-out active:scale-[0.96] focus-visible:outline-2 focus-visible:-outline-offset-2 motion-reduce:transition-none motion-reduce:active:scale-100",
                active
                  ? "border-transparent bg-app-calendar-active-bg focus-visible:outline-app-calendar-active-text"
                  : "border-app-calendar-cell-border bg-app-calendar-cell-bg focus-visible:outline-app-accent",
              )}
              data-date={date}
              key={date}
              onClick={() => onSelectDate(date)}
              type="button"
            >
              <span
                className={cn(
                  "text-[17px] font-semibold leading-none",
                  numberTone,
                )}
              >
                {Number(date.slice(8, 10))}
              </span>
              <span
                className={cn(
                  "text-[12px] font-medium leading-[1.3]",
                  weekdayTone,
                )}
              >
                {formatQuickCalendarWeekday(date)}
              </span>
              <span
                aria-hidden="true"
                className={cn(
                  "mt-[2px] size-1 rounded-full",
                  isToday ? todayDotTone : "opacity-0",
                )}
                data-today={isToday ? "true" : undefined}
              />
            </button>
          );
        })}
      </div>
      <div
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute right-0 top-[15px] h-[62px] w-10 bg-gradient-to-l from-app-card via-app-card/80 to-transparent transition-opacity duration-200 motion-reduce:transition-none",
          rightFade ? "opacity-100" : "opacity-0",
        )}
      />
      <div className="mt-[15px] flex h-[21px] items-center justify-between gap-[10px]">
        <div className="flex items-center gap-[5px]">
          <AssetIcon
            className="size-[21px] text-app-text-secondary"
            src={calendarTaskIcon}
          />
          <span className="text-[16px] leading-[1.3] text-app-text-secondary">
            {formatQuickCalendarMonthTitle(
              dates[Math.min(monthIndex, dates.length - 1)],
            )}
          </span>
        </div>
        <button
          aria-haspopup="dialog"
          className="relative inline-flex h-[21px] items-center gap-[5px] text-[16px] leading-[1.3] text-app-accent before:absolute before:-inset-x-[5px] before:-inset-y-[12px] before:content-[''] active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          onClick={onOpenCalendar}
          type="button"
        >
          <AssetIcon className="size-5" src={calendarIcon} />
          Календарь
        </button>
      </div>
    </section>
  );
}
