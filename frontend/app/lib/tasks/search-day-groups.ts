import type { TaskResponse } from "./types";

export const SEARCH_DAY_PREVIEW_LIMIT = 4;

export interface SearchTaskDayGroup {
  date: string;
  tasks: TaskResponse[];
}

export function groupSearchTasksByDate(
  tasks: readonly TaskResponse[],
): SearchTaskDayGroup[] {
  const groups = new Map<string, TaskResponse[]>();

  for (const task of tasks) {
    const existing = groups.get(task.due_date);

    if (existing) {
      existing.push(task);
    } else {
      groups.set(task.due_date, [task]);
    }
  }

  return Array.from(groups, ([date, groupTasks]) => ({
    date,
    tasks: groupTasks,
  }));
}
