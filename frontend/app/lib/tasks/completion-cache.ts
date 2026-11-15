import type { TaskTarget } from "./task-target";
import { taskKey } from "./task-target";
import type { TaskResponse } from "./types";

export function hasCompletionChanged(
  task: Pick<TaskResponse, "completed_at">,
  completedAt: string | null,
): boolean {
  return (task.completed_at !== null) !== (completedAt !== null);
}

export function applyCompletionFields(
  task: TaskResponse,
  completedAt: string | null,
): TaskResponse {
  return {
    ...task,
    completed_at: completedAt,
    updated_at: completedAt ?? task.updated_at,
  };
}

export function taskKeyForTarget(target: TaskTarget): string {
  return target.kind === "task"
    ? `task:${target.taskId}`
    : `occurrence:${target.seriesId}:${target.occurrenceOn}`;
}

export function sameTaskTarget(
  task: TaskResponse,
  target: TaskTarget,
): boolean {
  if (taskKey(task) === taskKeyForTarget(target)) return true;

  return (
    target.kind === "occurrence" &&
    task.series_id === target.seriesId &&
    task.occurrence_on === target.occurrenceOn
  );
}

export function findTaskByTarget(
  tasks: readonly TaskResponse[],
  target: TaskTarget,
): TaskResponse | undefined {
  return tasks.find((task) => sameTaskTarget(task, target));
}

function sameOccurrence(a: TaskResponse, b: TaskResponse): boolean {
  return (
    a.series_id !== null &&
    b.series_id !== null &&
    a.series_id === b.series_id &&
    a.occurrence_on !== undefined &&
    a.occurrence_on === b.occurrence_on
  );
}

export function sameTask(a: TaskResponse, b: TaskResponse): boolean {
  const keyA = taskKey(a);
  const keyB = taskKey(b);

  if (keyA !== "invalid" && keyB !== "invalid" && keyA === keyB) return true;
  if (a.id !== null && b.id !== null) return a.id === b.id;

  return sameOccurrence(a, b);
}

export function replaceTaskInList(
  tasks: TaskResponse[],
  updatedTask: TaskResponse,
): TaskResponse[] {
  return tasks.map((task) =>
    sameTask(task, updatedTask) ? updatedTask : task,
  );
}
