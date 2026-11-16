import {
  applyCompletionFields,
  hasCompletionChanged,
  sameTaskTarget,
} from "./completion-cache";
import {
  canonicalizeSearchFilters,
  searchFiltersFingerprint,
  type SearchTaskFilters,
} from "./search-filters";
import type { TaskTarget } from "./task-target";
import type { TaskListResponse } from "./types";

export function searchTasksQueryKey(
  timeZone: string,
  date: string,
  query: string,
  filters: SearchTaskFilters,
) {
  return [
    "tasks",
    "search",
    timeZone,
    date,
    query,
    searchFiltersFingerprint(canonicalizeSearchFilters(filters)),
  ] as const;
}

export function applySearchTaskCompletion(
  data: TaskListResponse | undefined,
  target: TaskTarget,
  completedAt: string | null,
): TaskListResponse | undefined {
  if (!data) return data;

  const current = data.items.find((task) => sameTaskTarget(task, target));

  if (!current) return data;

  if (!hasCompletionChanged(current, completedAt)) return data;

  return {
    ...data,
    items: data.items.map((task) =>
      sameTaskTarget(task, target)
        ? applyCompletionFields(task, completedAt)
        : task,
    ),
  };
}
