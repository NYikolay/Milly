import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import { updateTask } from "~/lib/tasks/tasks-api";
import type {
  TaskEditScope,
  TaskResponse,
  TaskUpdateInput,
} from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface UpdateTaskRemindersMutationOptions {
  scope: { id: string };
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

export function createUpdateTaskRemindersMutationOptions({
  queryClient,
  haptics,
  taskId,
  scope,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: number;
  scope?: TaskEditScope;
}): UpdateTaskRemindersMutationOptions {
  const queryKey = taskDetailQueryKey(taskId);

  return {
    scope: { id: "task-reminders" },
    mutationFn: (input) => {
      const prepared = prepareScopedInput(input, scope);

      return scope === undefined
        ? updateTask(taskId, prepared)
        : updateTask(taskId, prepared, scope);
    },
    onSuccess: (updated) => {
      if (updated.id === taskId) {
        queryClient.setQueryData(queryKey, updated);
      }
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (error) => {
      haptics.notification("error");
      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  };
}

export function useUpdateTaskReminders(
  taskId: number,
  scope?: TaskEditScope,
): UseMutationResult<TaskResponse, Error, TaskUpdateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateTaskRemindersMutationOptions({
      queryClient,
      haptics,
      taskId,
      scope,
    }),
  );
}
