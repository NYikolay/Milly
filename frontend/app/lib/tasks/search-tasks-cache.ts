import type { InfiniteData } from "@tanstack/react-query";

import {
  applyCompletionFields,
  findTaskByTarget,
  hasCompletionChanged,
  replaceTaskInList,
  sameTask,
  sameTaskTarget,
} from "./completion-cache";
import {
  canonicalizeSearchFilters,
  searchFiltersFingerprint,
  type SearchTaskFilters,
} from "./search-filters";
import type { TaskTarget } from "./task-target";
import type { TaskListResponse, TaskResponse } from "./types";

export type SearchTasksData = InfiniteData<TaskListResponse, string | null>;

export function searchTasksQueryKey(
  timeZone: string,
  dateKey: string,
  query: string,
  filters: SearchTaskFilters,
) {
  return [
    "tasks",
    "search",
    timeZone,
    dateKey,
    query,
    searchFiltersFingerprint(canonicalizeSearchFilters(filters)),
  ] as const;
}

export function flattenSearchTasks(
  data: SearchTasksData | undefined,
): TaskResponse[] {
  return data?.pages.flatMap((page) => page.items) ?? [];
}

export function findSearchTask(
  data: SearchTasksData | undefined,
  target: TaskTarget,
): TaskResponse | undefined {
  return findTaskByTarget(flattenSearchTasks(data), target);
}

export function applySearchTaskCompletionToPages(
  data: SearchTasksData | undefined,
  target: TaskTarget,
  completedAt: string | null,
): SearchTasksData | undefined {
  if (!data) return data;

  let changed = false;

  const pages = data.pages.map((page) => {
    const current = findTaskByTarget(page.items, target);

    if (!current || !hasCompletionChanged(current, completedAt)) return page;

    changed = true;

    return {
      ...page,
      items: page.items.map((task) =>
        sameTaskTarget(task, target)
          ? applyCompletionFields(task, completedAt)
          : task,
      ),
    };
  });

  return changed ? { ...data, pages } : data;
}

export function replaceSearchTaskInPages(
  data: SearchTasksData | undefined,
  updatedTask: TaskResponse,
): SearchTasksData | undefined {
  if (!data) return data;

  let changed = false;

  const pages = data.pages.map((page) => {
    if (!page.items.some((task) => sameTask(task, updatedTask))) return page;

    const items = replaceTaskInList(page.items, updatedTask);

    if (items.every((item, index) => item === page.items[index])) return page;

    changed = true;

    return { ...page, items };
  });

  return changed ? { ...data, pages } : data;
}
