import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import { updateTask } from "~/lib/tasks/tasks-api";
import type { TaskResponse, TaskUpdateInput } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface UpdateTaskContentMutationOptions {
  mutationFn: (input: TaskUpdateInput) => Promise<TaskResponse>;
  onSuccess: (updated: TaskResponse) => void;
  onError: (error: Error) => void;
}

export function createUpdateTaskContentMutationOptions({
  queryClient,
  haptics,
  taskId,
  onUpdated,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: number;
  onUpdated: (task: TaskResponse) => void;
}): UpdateTaskContentMutationOptions {
  const queryKey = taskDetailQueryKey(taskId);

  return {
    mutationFn: (input) => updateTask(taskId, input),
    onSuccess: (updated) => {
      if (updated.id === taskId) {
        queryClient.setQueryData(queryKey, updated);
      }
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task-series"] });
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
  taskId: number,
  onUpdated: (task: TaskResponse) => void,
): UseMutationResult<TaskResponse, Error, TaskUpdateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateTaskContentMutationOptions({
      queryClient,
      haptics,
      taskId,
      onUpdated,
    }),
  );
}
