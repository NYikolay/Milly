import { formatZonedDate, formatZonedTime } from "./date-time";
import { buildScheduleUpdate, getScheduleDraft } from "./schedule";
import type {
  ScheduleDraft,
  ScheduleSource,
  TaskScheduleUpdate,
} from "./schedule";
import type { TaskRepeat } from "./types";

export interface TaskDueSource {
  due_at: string;
  due_date?: string;
  due_time?: string | null;
  all_day?: boolean;
  deadline_at?: string | null;
  repeat?: TaskRepeat | null;
}

export type TaskDueDraft = ScheduleDraft;

export function toScheduleSource(
  task: TaskDueSource,
  timeZone: string,
): ScheduleSource {
  return {
    due_date: task.due_date ?? formatZonedDate(task.due_at, timeZone),
    due_time:
      task.due_time ??
      (task.all_day === true ? null : formatZonedTime(task.due_at, timeZone)),
    all_day: task.all_day ?? false,
    deadline_at: task.deadline_at ?? null,
    repeat: task.repeat ?? null,
  };
}

export function getTaskDueDraft(
  task: TaskDueSource,
  timeZone: string,
  now: Date,
): ScheduleDraft {
  return getScheduleDraft(toScheduleSource(task, timeZone), timeZone, now);
}

export function buildTaskDueUpdate(
  task: TaskDueSource,
  draft: ScheduleDraft,
  timeZone: string,
): TaskScheduleUpdate | null {
  return buildScheduleUpdate(toScheduleSource(task, timeZone), draft, timeZone);
}
