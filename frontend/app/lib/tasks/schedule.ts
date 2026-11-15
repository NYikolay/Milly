import {
  formatZonedDate,
  formatZonedTime,
  getDefaultDue,
  isValidTime,
  zonedDateTimeToIso,
} from "./date-time";
import { clampRepeatUntil, isRepeatEqual } from "./repeat";
import type { TaskCreateInput, TaskRepeat } from "./types";

const TIME_ERROR = "Укажите время";
const DEADLINE_ERROR = "Дедлайн не может быть раньше срока задачи.";
const INTERVAL_ERROR = "Укажите интервал от 1 до 99";
const COUNT_ERROR = "Укажите количество от 1 до 99";
const UNTIL_ERROR = "Дата окончания не может быть раньше даты задачи";

export interface ScheduleSource {
  due_date: string;
  due_time: string | null;
  all_day: boolean;
  deadline_at: string | null;
  repeat: TaskRepeat | null;
}

export interface ScheduleDraft {
  dueDate: string;
  dueTime: string;
  allDay: boolean;
  repeat: TaskRepeat | null;
  deadlineEnabled: boolean;
  deadlineDate: string;
  deadlineTime: string;
}

export interface TaskScheduleUpdate {
  due_date?: string;
  due_time?: string | null;
  all_day?: boolean;
  deadline_at?: string | null;
  repeat?: TaskRepeat | null;
}

type ScheduleCreateFields = Pick<
  TaskCreateInput,
  | "due_date"
  | "due_time"
  | "all_day"
  | "timezone"
  | "deadline_at"
  | "repeat"
>;

function normalizeTime(time: string | null): string | null {
  return time === null ? null : time.slice(0, 5);
}

function toApiTime(time: string): string {
  return `${time}:00`;
}

function isValidRepeatValue(value: number): boolean {
  return Number.isInteger(value) && value >= 1 && value <= 99;
}

export function getScheduleDraft(
  task: ScheduleSource,
  timeZone: string,
  now: Date,
): ScheduleDraft {
  const defaultTime = getDefaultDue(now, timeZone).time;
  const dueTime = normalizeTime(task.due_time) ?? defaultTime;
  const deadlineTime = task.deadline_at
    ? formatZonedTime(task.deadline_at, timeZone)
    : task.all_day
      ? defaultTime
      : dueTime;

  return {
    dueDate: task.due_date,
    dueTime,
    allDay: task.all_day,
    repeat: task.repeat,
    deadlineEnabled: task.deadline_at !== null,
    deadlineDate: task.deadline_at
      ? formatZonedDate(task.deadline_at, timeZone)
      : task.due_date,
    deadlineTime,
  };
}

export function validateScheduleDraft(
  draft: ScheduleDraft,
  now: Date,
  timeZone: string,
): string | null {
  if (!draft.allDay && !isValidTime(draft.dueTime)) {
    return TIME_ERROR;
  }

  if (draft.repeat !== null) {
    if (!isValidRepeatValue(draft.repeat.interval)) {
      return INTERVAL_ERROR;
    }

    if (
      draft.repeat.end.type === "after_count" &&
      !isValidRepeatValue(draft.repeat.end.count)
    ) {
      return COUNT_ERROR;
    }

    if (
      draft.repeat.end.type === "until" &&
      draft.repeat.end.date < draft.dueDate
    ) {
      return UNTIL_ERROR;
    }
  }

  if (draft.deadlineEnabled && draft.repeat === null) {
    if (!isValidTime(draft.deadlineTime)) {
      return TIME_ERROR;
    }

    if (draft.allDay) {
      if (draft.deadlineDate < draft.dueDate) {
        return DEADLINE_ERROR;
      }
    } else {
      const dueAt = zonedDateTimeToIso(draft.dueDate, draft.dueTime, timeZone);
      const deadlineAt = zonedDateTimeToIso(
        draft.deadlineDate,
        draft.deadlineTime,
        timeZone,
      );

      if (new Date(deadlineAt).getTime() < new Date(dueAt).getTime()) {
        return DEADLINE_ERROR;
      }
    }
  }

  return null;
}

export function buildScheduleCreateFields(
  draft: ScheduleDraft,
  timeZone: string,
): ScheduleCreateFields {
  const fields: ScheduleCreateFields = {
    due_date: draft.dueDate,
    due_time: draft.allDay ? null : toApiTime(draft.dueTime),
    all_day: draft.allDay,
    timezone: timeZone,
    repeat: draft.repeat,
  };

  if (
    draft.deadlineEnabled &&
    draft.repeat === null &&
    isValidTime(draft.deadlineTime)
  ) {
    fields.deadline_at = zonedDateTimeToIso(
      draft.deadlineDate,
      draft.deadlineTime,
      timeZone,
    );
  }

  return fields;
}

export function buildScheduleUpdate(
  task: ScheduleSource,
  draft: ScheduleDraft,
  timeZone: string,
): TaskScheduleUpdate | null {
  const update: TaskScheduleUpdate = {};
  const repeat =
    draft.repeat === null
      ? null
      : clampRepeatUntil(draft.repeat, draft.dueDate);
  const sourceTime = task.all_day ? null : normalizeTime(task.due_time);
  const draftTime = draft.allDay ? null : draft.dueTime;

  if (
    draft.dueDate !== task.due_date ||
    draft.allDay !== task.all_day ||
    sourceTime !== draftTime
  ) {
    update.due_date = draft.dueDate;
    update.due_time = draftTime === null ? null : toApiTime(draftTime);
    update.all_day = draft.allDay;
  }

  if (repeat === null) {
    if (draft.deadlineEnabled && isValidTime(draft.deadlineTime)) {
      const deadlineAt = zonedDateTimeToIso(
        draft.deadlineDate,
        draft.deadlineTime,
        timeZone,
      );
      const currentDeadline = task.deadline_at
        ? new Date(task.deadline_at).getTime()
        : null;
      const nextDeadline = new Date(deadlineAt).getTime();

      if (currentDeadline !== nextDeadline) {
        update.deadline_at = deadlineAt;
      }
    } else if (!draft.deadlineEnabled && task.deadline_at !== null) {
      update.deadline_at = null;
    }
  } else if (task.deadline_at !== null) {
    update.deadline_at = null;
  }

  if (!isRepeatEqual(task.repeat, repeat)) {
    update.repeat = repeat;
  }

  return Object.keys(update).length === 0 ? null : update;
}

export function scheduleUpdateRequiresAllScope(
  task: Pick<ScheduleSource, "repeat">,
  update: TaskScheduleUpdate,
): boolean {
  return "repeat" in update;
}
