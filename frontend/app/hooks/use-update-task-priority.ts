import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import {
  applyTaskDetailPriority,
  taskDetailQueryKey,
} from "~/lib/tasks/task-detail-cache";
import { normalizeTaskTarget, type TaskTarget } from "~/lib/tasks/task-target";
import { showTaskPriorityUpdateErrorToast } from "~/lib/tasks/task-toasts";
import { updateTask, updateTaskOccurrence } from "~/lib/tasks/tasks-api";
import type {
  Priority,
  TaskEditScope,
  TaskResponse,
} from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface UpdateTaskPriorityMutationContext {
  previous: TaskResponse | undefined;
}

export interface UpdateTaskPriorityMutationOptions {
  mutationFn: (priority: Priority) => Promise<TaskResponse>;
  onMutate: (priority: Priority) => Promise<UpdateTaskPriorityMutationContext>;
  onError: (
    error: Error,
    priority: Priority,
    context: UpdateTaskPriorityMutationContext | undefined,
  ) => void;
  onSuccess: (updated: TaskResponse) => void;
  onSettled: () => void;
}

export function createUpdateTaskPriorityMutationOptions({
  queryClient,
  haptics,
  taskId,
  scope,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: TaskTarget | number;
  scope?: TaskEditScope;
}): UpdateTaskPriorityMutationOptions {
  const target = normalizeTaskTarget(taskId);
  const queryKey = taskDetailQueryKey(target);

  return {
    mutationFn: (priority) =>
      target.kind === "occurrence"
        ? updateTaskOccurrence(
            target.seriesId,
            target.occurrenceOn,
            { priority },
            scope ?? "this",
          )
        : scope === undefined
          ? updateTask(target.taskId, { priority })
          : updateTask(target.taskId, { priority }, scope),
    onMutate: async (priority) => {
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<TaskResponse>(queryKey);

      queryClient.setQueryData<TaskResponse>(queryKey, (data) =>
        applyTaskDetailPriority(data, priority),
      );

      return { previous };
    },
    onError: (error, _priority, context) => {
      if (context?.previous !== undefined) {
        queryClient.setQueryData(queryKey, context.previous);
      }
      haptics.notification("error");

      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey });
      } else {
        showTaskPriorityUpdateErrorToast();
      }
    },
    onSuccess: (updated) => {
      if (target.kind === "occurrence" || updated.id === target.taskId) {
        queryClient.setQueryData(queryKey, updated);
      }
      haptics.notification("success");
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
  };
}

export function useUpdateTaskPriority(
  taskId: TaskTarget | number,
  scope?: TaskEditScope,
): UseMutationResult<TaskResponse, Error, Priority> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateTaskPriorityMutationOptions({
      queryClient,
      haptics,
      taskId,
      scope,
    }),
  );
}
