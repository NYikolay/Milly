import {
  applyCompletionFields,
  hasCompletionChanged,
  sameTaskTarget,
} from "./completion-cache";
import type { TaskTarget } from "./task-target";
import { normalizeCompleted } from "./today-tasks";
import type { TaskResponse, TodayProgressResponse } from "./types";

export interface TodayTasksData {
  tasks: TaskResponse[];
  progress: TodayProgressResponse;
}

export function todayTasksQueryKey(timeZone: string, date: string) {
  return ["tasks", "today", timeZone, date] as const;
}

export function todayProgressQueryKey(timeZone: string, date: string) {
  return ["tasks", "today", "progress", timeZone, date] as const;
}

export function applyTaskCompletion(
  data: TodayTasksData | undefined,
  target: TaskTarget,
  completedAt: string | null,
): TodayTasksData | undefined {
  if (!data) return data;

  const current = data.tasks.find((task) => sameTaskTarget(task, target));

  if (!current) return data;

  if (!hasCompletionChanged(current, completedAt)) return data;

  const tasks = data.tasks.map((task) =>
    sameTaskTarget(task, target) ? applyCompletionFields(task, completedAt) : task,
  );
  const completed = normalizeCompleted(
    data.progress.total,
    data.progress.completed + (completedAt !== null ? 1 : -1),
  );

  return {
    tasks,
    progress: {
      ...data.progress,
      completed,
      remaining: data.progress.total - completed,
    },
  };
}
