import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import { normalizeTaskTarget, type TaskTarget } from "~/lib/tasks/task-target";
import { updateTask, updateTaskOccurrence } from "~/lib/tasks/tasks-api";
import type {
  TaskEditScope,
  TaskResponse,
  TaskUpdateInput,
} from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface UpdateTaskContentMutationOptions {
  mutationFn: (input: TaskUpdateInput) => Promise<TaskResponse>;
  onSuccess: (updated: TaskResponse) => void;
  onError: (error: Error) => void;
}

const ALL_SCOPE_ONLY_FIELDS = [
  "project_id",
  "timezone",
  "repeat",
  "deadline_at",
] as const;

function prepareScopedInput(
  input: TaskUpdateInput,
  scope: TaskEditScope | undefined,
): TaskUpdateInput {
  if (scope !== "this") {
    return input;
  }

  const next = { ...input };

  for (const field of ALL_SCOPE_ONLY_FIELDS) {
    delete next[field];
  }

  return next;
}

export function createUpdateTaskContentMutationOptions({
  queryClient,
  haptics,
  taskId,
  scope,
  onUpdated,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: TaskTarget | number;
  scope?: TaskEditScope;
  onUpdated: (task: TaskResponse) => void;
}): UpdateTaskContentMutationOptions {
  const target = normalizeTaskTarget(taskId);
  const queryKey = taskDetailQueryKey(target);

  return {
    mutationFn: (input) => {
      const prepared = prepareScopedInput(input, scope);

      if (target.kind === "occurrence") {
        return updateTaskOccurrence(
          target.seriesId,
          target.occurrenceOn,
          prepared,
          scope ?? "this",
        );
      }

      return scope === undefined
        ? updateTask(target.taskId, prepared)
        : updateTask(target.taskId, prepared, scope);
    },
    onSuccess: (updated) => {
      if (target.kind === "occurrence" || updated.id === target.taskId) {
        queryClient.setQueryData(queryKey, updated);
      }
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      haptics.notification("success");
      onUpdated(updated);
    },
    onError: (error) => {
      haptics.notification("error");

      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  };
}

export function useUpdateTaskContent(
  taskId: TaskTarget | number,
  onUpdated: (task: TaskResponse) => void,
  scope?: TaskEditScope,
): UseMutationResult<TaskResponse, Error, TaskUpdateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId,
      scope,
      onUpdated,
    }),
  );
}
