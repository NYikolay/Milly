import { formatNumericDate } from "./date-time";
import { pluralizeRu } from "./pluralize";
import type { RepeatEnd, RepeatPeriod, TaskRepeat } from "./types";

const PERIOD_UNITS: Record<
  RepeatPeriod,
  { one: string; few: string; many: string }
> = {
  day: { one: "день", few: "дня", many: "дней" },
  week: { one: "неделя", few: "недели", many: "недель" },
  month: { one: "месяц", few: "месяца", many: "месяцев" },
  year: { one: "год", few: "года", many: "лет" },
};

const PRESET_SUMMARIES: Record<RepeatPeriod, string> = {
  day: "Каждый день",
  week: "Каждую неделю",
  month: "Каждый месяц",
  year: "Каждый год",
};

const SINGLE_FREQUENCIES: Record<RepeatPeriod, string> = {
  day: "каждый день",
  week: "каждую неделю",
  month: "каждый месяц",
  year: "каждый год",
};

function formatPeriodUnit(interval: number, period: RepeatPeriod): string {
  const unit = PERIOD_UNITS[period];

  return `${interval} ${pluralizeRu(interval, unit.one, unit.few, unit.many)}`;
}

function formatFrequency(interval: number, period: RepeatPeriod): string {
  if (interval === 1) {
    return SINGLE_FREQUENCIES[period];
  }

  return `каждые ${formatPeriodUnit(interval, period)}`;
}

function isRepeatEndEqual(a: RepeatEnd, b: RepeatEnd): boolean {
  if (a.type !== b.type) {
    return false;
  }

  switch (a.type) {
    case "never":
      return true;
    case "after_count":
      return b.type === "after_count" && a.count === b.count;
    case "until":
      return b.type === "until" && a.date === b.date;
  }
}

export function createPresetRepeat(period: RepeatPeriod): TaskRepeat {
  return { period, interval: 1, end: { type: "never" } };
}

export function getRepeatPreset(
  repeat: TaskRepeat | null,
): "none" | RepeatPeriod | "custom" {
  if (repeat === null) {
    return "none";
  }

  if (repeat.interval !== 1 || repeat.end.type !== "never") {
    return "custom";
  }

  return repeat.period;
}

export function formatRepeatSummary(repeat: TaskRepeat | null): string {
  if (repeat === null) {
    return "Не повторяется";
  }

  if (repeat.interval === 1) {
    return PRESET_SUMMARIES[repeat.period];
  }

  return `Каждые ${formatPeriodUnit(repeat.interval, repeat.period)}`;
}

export function formatRepeatHint(repeat: TaskRepeat, dueDate: string): string {
  const clamped = clampRepeatUntil(repeat, dueDate);
  const frequency = formatFrequency(clamped.interval, clamped.period);

  switch (clamped.end.type) {
    case "never":
      return `Задачи будут создаваться ${frequency} от выбранной даты бесконечно. Вы сможете изменить это свойство в дальнейшем.`;
    case "after_count":
      return `Будет создано ровно ${clamped.end.count} ${pluralizeRu(
        clamped.end.count,
        "задача",
        "задачи",
        "задач",
      )} с шагом в ${formatPeriodUnit(
        clamped.interval,
        clamped.period,
      )}, после чего повторение остановится`;
    case "until":
      return `Задачи будут создаваться ${frequency} до ${formatNumericDate(
        clamped.end.date,
      )} включительно`;
  }
}

export function clampRepeatUntil(
  repeat: TaskRepeat,
  dueDate: string,
): TaskRepeat {
  if (repeat.end.type !== "until" || repeat.end.date >= dueDate) {
    return repeat;
  }

  return {
    ...repeat,
    end: { type: "until", date: dueDate },
  };
}

export function isRepeatEqual(
  a: TaskRepeat | null,
  b: TaskRepeat | null,
): boolean {
  if (a === b) {
    return true;
  }

  if (a === null || b === null) {
    return false;
  }

  return (
    a.period === b.period &&
    a.interval === b.interval &&
    isRepeatEndEqual(a.end, b.end)
  );
}
