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
import {
  createTaskCompletionMutationOptions,
  type TaskCompletionMutationContext,
  type TaskCompletionMutationOptions,
  type TaskCompletionVariables,
} from "~/lib/tasks/task-completion";
import { deleteTask, fetchTask } from "~/lib/tasks/tasks-api";
import {
  showTaskDeletedToast,
  showTasksDeletedToast,
} from "~/lib/tasks/task-toasts";
import type { TaskDeleteScope, TaskResponse } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export function useTaskDetail(taskId: number, enabled: boolean) {
  return useQuery({
    queryKey: taskDetailQueryKey(taskId),
    queryFn: ({ signal }) => fetchTask(taskId, signal),
    enabled,
  });
}

export type ToggleTaskDetailVariables = TaskCompletionVariables;
export type ToggleTaskDetailContext =
  TaskCompletionMutationContext<TaskResponse>;
export type ToggleTaskDetailMutationOptions =
  TaskCompletionMutationOptions<TaskResponse>;

export function createToggleTaskDetailMutationOptions({
  queryClient,
  haptics,
  taskId,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: number;
}): ToggleTaskDetailMutationOptions {
  const queryKey = taskDetailQueryKey(taskId);

  return createTaskCompletionMutationOptions<TaskResponse>({
    queryClient,
    haptics,
    queryKey,
    applyOptimistic: (data, _taskId, completedAt) =>
      applyTaskDetailCompletion(data, completedAt),
    applySuccess: (_data, updatedTask) => updatedTask,
  });
}

export function useToggleTaskDetailCompletion(taskId: number) {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createToggleTaskDetailMutationOptions({ queryClient, haptics, taskId }),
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
  taskId,
  isSeries = false,
  onDeleted,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: number;
  isSeries?: boolean;
  onDeleted: () => void;
}): DeleteTaskMutationOptions {
  const queryKey = taskDetailQueryKey(taskId);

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
      if (!isSeries) {
        return deleteTask(taskId);
      }

      if (scope === undefined) {
        return Promise.reject(new Error(DELETE_TASK_SCOPE_REQUIRED_ERROR));
      }

      return deleteTask(taskId, scope);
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
  taskId: number,
  onDeleted: () => void,
  options: { isSeries: boolean } = { isSeries: false },
) {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createDeleteTaskMutationOptions({
      queryClient,
      haptics,
      taskId,
      isSeries: options.isSeries,
      onDeleted,
    }),
  );
}
