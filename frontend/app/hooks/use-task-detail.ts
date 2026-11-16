import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { PROJECTS_QUERY_KEY } from "~/lib/projects/projects-query";
import {
  applyTaskDetailCompletion,
  taskDetailQueryKey,
} from "~/lib/tasks/task-detail-cache";
import { isPastDueUncompleteError } from "~/lib/tasks/task-reactivation";
import {
  normalizeTaskTarget,
  type TaskTarget,
} from "~/lib/tasks/task-target";
import {
  completeTask,
  completeTaskOccurrence,
  deleteTask,
  deleteTaskOccurrence,
  fetchTask,
  fetchTaskOccurrence,
  uncompleteTask,
} from "~/lib/tasks/tasks-api";
import {
  showTaskDeletedToast,
  showTasksDeletedToast,
} from "~/lib/tasks/task-toasts";
import type { TaskDeleteScope, TaskResponse } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export function createTaskDetailQueryOptions(target: TaskTarget | number) {
  const resolvedTarget = normalizeTaskTarget(target);

  return {
    queryKey: taskDetailQueryKey(resolvedTarget),
    queryFn: ({ signal }: { signal?: AbortSignal }) =>
      resolvedTarget.kind === "task"
        ? fetchTask(resolvedTarget.taskId, signal)
        : fetchTaskOccurrence(
            resolvedTarget.seriesId,
            resolvedTarget.occurrenceOn,
            signal,
          ),
  };
}

export function useTaskDetail(target: TaskTarget | number, enabled: boolean) {
  return useQuery({
    ...createTaskDetailQueryOptions(target),
    enabled,
  });
}

export interface ToggleTaskDetailVariables {
  target: TaskTarget;
  nextCompleted: boolean;
}

export interface ToggleTaskDetailContext {
  previous: TaskResponse | undefined;
}

export const UNCOMPLETE_VIRTUAL_TASK_ERROR =
  "Cannot uncomplete a virtual task";

export interface ToggleTaskDetailMutationOptions {
  mutationFn: (variables: ToggleTaskDetailVariables) => Promise<TaskResponse>;
  onMutate: (
    variables: ToggleTaskDetailVariables,
  ) => Promise<ToggleTaskDetailContext>;
  onError: (
    error: Error,
    variables: ToggleTaskDetailVariables,
    context: ToggleTaskDetailContext | undefined,
  ) => void;
  onSuccess: (updatedTask: TaskResponse) => void;
  onSettled: () => void;
}

export function createToggleTaskDetailMutationOptions({
  queryClient,
  haptics,
  target,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  target: TaskTarget | number;
}): ToggleTaskDetailMutationOptions {
  const resolvedTarget = normalizeTaskTarget(target);
  const queryKey = taskDetailQueryKey(resolvedTarget);

  function complete() {
    return resolvedTarget.kind === "task"
      ? completeTask(resolvedTarget.taskId)
      : completeTaskOccurrence(
          resolvedTarget.seriesId,
          resolvedTarget.occurrenceOn,
        );
  }

  function uncomplete() {
    if (resolvedTarget.kind === "task") {
      return uncompleteTask(resolvedTarget.taskId);
    }

    const task = queryClient.getQueryData<TaskResponse>(queryKey);

    if (!task || task.id === null) {
      return Promise.reject(new Error(UNCOMPLETE_VIRTUAL_TASK_ERROR));
    }

    return uncompleteTask(task.id);
  }

  return {
    mutationFn: ({ nextCompleted }) =>
      nextCompleted ? complete() : uncomplete(),
    onMutate: async ({ nextCompleted }) => {
      haptics.selection();
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<TaskResponse>(queryKey);

      queryClient.setQueryData<TaskResponse>(queryKey, (data) =>
        applyTaskDetailCompletion(
          data,
          nextCompleted ? new Date().toISOString() : null,
        ),
      );

      return { previous };
    },
    onError: (error, _variables, context) => {
      if (context?.previous !== undefined) {
        queryClient.setQueryData(queryKey, context.previous);
      }
      haptics.notification("error");

      if (isPastDueUncompleteError(error)) {
        return;
      }

      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
    onSuccess: (updatedTask) => {
      haptics.notification("success");
      queryClient.setQueryData<TaskResponse>(queryKey, updatedTask);
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    },
  };
}

export function useToggleTaskDetailCompletion(target: TaskTarget | number) {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createToggleTaskDetailMutationOptions({ queryClient, haptics, target }),
  );
}

export interface DeleteTaskMutationOptions {
  mutationFn: (scope?: TaskDeleteScope) => Promise<void>;
  onSuccess: (data: void, scope?: TaskDeleteScope) => void;
  onError: (error: Error, scope?: TaskDeleteScope) => void;
}

export const DELETE_TASK_SCOPE_REQUIRED_ERROR =
  "Deletion scope is required for a series task";

export function createDeleteTaskMutationOptions({
  queryClient,
  haptics,
  target,
  isSeries = false,
  onDeleted,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  target: TaskTarget | number;
  isSeries?: boolean;
  onDeleted: () => void;
}): DeleteTaskMutationOptions {
  const resolvedTarget = normalizeTaskTarget(target);
  const queryKey = taskDetailQueryKey(resolvedTarget);

  function finishDeletion(scope?: TaskDeleteScope) {
    queryClient.removeQueries({ queryKey });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    haptics.notification("success");

    if (scope === "this_and_following" || scope === "all") {
      showTasksDeletedToast();
    } else {
      showTaskDeletedToast();
    }

    onDeleted();
  }

  return {
    mutationFn: (scope) => {
      if (resolvedTarget.kind === "occurrence") {
        if (scope === undefined) {
          return Promise.reject(new Error(DELETE_TASK_SCOPE_REQUIRED_ERROR));
        }

        return deleteTaskOccurrence(
          resolvedTarget.seriesId,
          resolvedTarget.occurrenceOn,
          scope,
        );
      }

      if (!isSeries) {
        return deleteTask(resolvedTarget.taskId);
      }

      if (scope === undefined) {
        return Promise.reject(new Error(DELETE_TASK_SCOPE_REQUIRED_ERROR));
      }

      return deleteTask(resolvedTarget.taskId, scope);
    },
    onSuccess: (_data, scope) => finishDeletion(scope),
    onError: (error, scope) => {
      if (error instanceof ApiError && error.status === 404) {
        finishDeletion(scope);
        return;
      }
      haptics.notification("error");
    },
  };
}

export function useDeleteTask(
  target: TaskTarget | number,
  onDeleted: () => void,
  options: { isSeries: boolean } = { isSeries: false },
) {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      target,
      isSeries: options.isSeries,
      onDeleted,
    }),
  );
}
