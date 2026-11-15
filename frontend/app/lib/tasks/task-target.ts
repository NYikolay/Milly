import { isDateInRange } from "./date-time";
import type { TaskResponse } from "./types";

export type TaskTarget =
  | { kind: "task"; taskId: number }
  | { kind: "occurrence"; seriesId: number; occurrenceOn: string };

type TaskTargetSource = Pick<
  TaskResponse,
  "id" | "series_id" | "occurrence_on"
>;

function isValidSeriesId(seriesId: number): boolean {
  return Number.isSafeInteger(seriesId) && seriesId > 0;
}

function isValidOccurrenceDate(date: string): boolean {
  if (!isDateInRange(date)) return false;

  const [year, month, day] = date.split("-").map(Number);
  const parsed = new Date(Date.UTC(year, month - 1, day));

  return (
    parsed.getUTCFullYear() === year &&
    parsed.getUTCMonth() === month - 1 &&
    parsed.getUTCDate() === day
  );
}

export function normalizeTaskTarget(target: TaskTarget | number): TaskTarget {
  return typeof target === "number"
    ? { kind: "task", taskId: target }
    : target;
}

export function isDetachedTask(
  task: Pick<TaskResponse, "id" | "series_id">,
): boolean {
  return task.id !== null && task.series_id === null;
}

export function getTaskTarget(task: TaskTargetSource): TaskTarget | null {
  if (task.id !== null) {
    return isValidSeriesId(task.id)
      ? { kind: "task", taskId: task.id }
      : null;
  }

  const occurrenceOn = task.occurrence_on;

  if (
    task.series_id !== null &&
    isValidSeriesId(task.series_id) &&
    occurrenceOn !== null &&
    isValidOccurrenceDate(occurrenceOn)
  ) {
    return {
      kind: "occurrence",
      seriesId: task.series_id,
      occurrenceOn,
    };
  }

  return null;
}

export function taskKey(task: TaskTargetSource): string {
  const target = getTaskTarget(task);

  if (target === null) return "invalid";

  return target.kind === "task"
    ? `task:${target.taskId}`
    : `occurrence:${target.seriesId}:${target.occurrenceOn}`;
}

export function taskTargetPath(target: TaskTarget): string {
  return target.kind === "task"
    ? `/tasks/${target.taskId}`
    : `/tasks/series/${target.seriesId}/occurrences/${target.occurrenceOn}`;
}

export function taskPath(task: TaskTargetSource): string {
  const target = getTaskTarget(task);

  return target === null ? "/tasks" : taskTargetPath(target);
}

export function taskDetailQueryKey(
  target: TaskTarget | number,
): readonly unknown[] {
  const resolved = normalizeTaskTarget(target);

  if (resolved.kind === "task") {
    return ["tasks", "detail", resolved.taskId];
  }

  return [
    "tasks",
    "detail",
    "occurrence",
    resolved.seriesId,
    resolved.occurrenceOn,
  ];
}

export function parseOccurrenceTarget(
  seriesId: string | undefined,
  occurrenceOn: string | undefined,
): TaskTarget | null {
  if (seriesId === undefined || !/^\d+$/.test(seriesId)) return null;

  const parsedSeriesId = Number(seriesId);

  if (!isValidSeriesId(parsedSeriesId)) return null;
  if (occurrenceOn === undefined || !isValidOccurrenceDate(occurrenceOn)) {
    return null;
  }

  return {
    kind: "occurrence",
    seriesId: parsedSeriesId,
    occurrenceOn,
  };
}

export function parseTaskIdTarget(
  taskId: string | undefined,
): TaskTarget | null {
  if (taskId === undefined || !/^\d+$/.test(taskId)) return null;

  const parsedTaskId = Number(taskId);

  return isValidSeriesId(parsedTaskId)
    ? { kind: "task", taskId: parsedTaskId }
    : null;
}
