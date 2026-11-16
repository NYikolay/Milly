import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import {
  buildSearchTaskListQuery,
  type SearchTaskFilters,
} from "~/lib/tasks/search-filters";
import {
  applySearchTaskCompletionToPages,
  findSearchTask,
  replaceSearchTaskInPages,
  searchTasksQueryKey,
  type SearchTasksData,
} from "~/lib/tasks/search-tasks-cache";
import {
  createTaskCompletionMutationOptions,
  type CreateTaskCompletionMutationOptionsParams,
  type TaskCompletionMutationContext,
  type TaskCompletionMutationOptions,
  type TaskCompletionVariables,
} from "~/lib/tasks/task-completion";
import { showTaskPastDueToast } from "~/lib/tasks/task-toasts";
import { fetchTasks } from "~/lib/tasks/tasks-api";
import type { TaskListResponse } from "~/lib/tasks/types";
import { useTelegram } from "~/providers/telegram-provider";

export function useSearchTasksData(
  timeZone: string,
  query: string,
  filters: SearchTaskFilters,
) {
  return useInfiniteQuery<
    TaskListResponse,
    Error,
    SearchTasksData,
    readonly unknown[],
    string | null
  >({
    queryKey: searchTasksQueryKey(
      timeZone,
      filters.date ?? "all",
      query,
      filters,
    ),
    queryFn: ({ pageParam, signal }) =>
      fetchTasks(
        {
          ...buildSearchTaskListQuery(filters, query),
          cursor: pageParam ?? undefined,
        },
        signal,
      ),
    initialPageParam: null,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  });
}

export type ToggleSearchTaskCompletionVariables = TaskCompletionVariables;
export type ToggleSearchTaskMutationContext =
  TaskCompletionMutationContext<SearchTasksData>;
export type ToggleSearchTaskMutationOptions =
  TaskCompletionMutationOptions<SearchTasksData>;
export type CreateToggleSearchTaskMutationOptionsParams = Pick<
  CreateTaskCompletionMutationOptionsParams<SearchTasksData>,
  "queryClient" | "haptics" | "queryKey"
>;

export function createToggleSearchTaskMutationOptions({
  queryClient,
  haptics,
  queryKey,
}: CreateToggleSearchTaskMutationOptionsParams): ToggleSearchTaskMutationOptions {
  return createTaskCompletionMutationOptions<SearchTasksData>({
    queryClient,
    haptics,
    queryKey,
    onPastDueError: showTaskPastDueToast,
    findTask: findSearchTask,
    applyOptimistic: applySearchTaskCompletionToPages,
    applySuccess: replaceSearchTaskInPages,
  });
}

export function useToggleSearchTaskCompletion(
  timeZone: string,
  query: string,
  filters: SearchTaskFilters,
) {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();
  const queryKey = searchTasksQueryKey(
    timeZone,
    filters.date ?? "all",
    query,
    filters,
  );

  return useMutation(
    createToggleSearchTaskMutationOptions({ queryClient, haptics, queryKey }),
  );
}
