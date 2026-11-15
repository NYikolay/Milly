import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { LABELS_QUERY_KEY } from "~/lib/labels/labels-query";
import {
  applyTaskDetailLabels,
  taskDetailQueryKey,
} from "~/lib/tasks/task-detail-cache";
import { normalizeTaskTarget, type TaskTarget } from "~/lib/tasks/task-target";
import { showTaskLabelsUpdateErrorToast } from "~/lib/tasks/task-toasts";
import { updateTask, updateTaskOccurrence } from "~/lib/tasks/tasks-api";
import type { LabelRef, TaskEditScope, TaskResponse } from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface TaskLabelsUpdateInput {
  labelIds: number[];
  labels: LabelRef[];
}

export interface UpdateTaskLabelsMutationContext {
  previous: TaskResponse | undefined;
}

export interface UpdateTaskLabelsMutationOptions {
  scope: { id: string };
  mutationFn: (input: TaskLabelsUpdateInput) => Promise<TaskResponse>;
  onMutate: (
    input: TaskLabelsUpdateInput,
  ) => Promise<UpdateTaskLabelsMutationContext>;
  onError: (
    error: Error,
    input: TaskLabelsUpdateInput,
    context: UpdateTaskLabelsMutationContext | undefined,
  ) => void;
  onSuccess: (updated: TaskResponse) => void;
  onSettled: () => void;
}

export function createUpdateTaskLabelsMutationOptions({
  queryClient,
  haptics,
  taskId,
  scope: editScope,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: TaskTarget | number;
  scope?: TaskEditScope;
}): UpdateTaskLabelsMutationOptions {
  const target = normalizeTaskTarget(taskId);
  const queryKey = taskDetailQueryKey(target);

  return {
    scope: { id: "task-labels" },
    mutationFn: ({ labelIds }) =>
      target.kind === "occurrence"
        ? updateTaskOccurrence(
            target.seriesId,
            target.occurrenceOn,
            { label_ids: labelIds },
            editScope ?? "this",
          )
        : editScope === undefined
          ? updateTask(target.taskId, { label_ids: labelIds })
          : updateTask(target.taskId, { label_ids: labelIds }, editScope),
    onMutate: async ({ labels }) => {
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<TaskResponse>(queryKey);

      queryClient.setQueryData<TaskResponse>(queryKey, (data) =>
        applyTaskDetailLabels(data, labels),
      );

      return { previous };
    },
    onError: (error, _input, context) => {
      if (context?.previous !== undefined) {
        queryClient.setQueryData(queryKey, context.previous);
      }
      haptics.notification("error");
      showTaskLabelsUpdateErrorToast();

      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey });
        void queryClient.invalidateQueries({ queryKey: LABELS_QUERY_KEY });
      }
    },
    onSuccess: (updated) => {
      if (target.kind !== "occurrence" && updated.id !== target.taskId) {
        return;
      }

      queryClient.setQueryData(queryKey, updated);
      haptics.notification("success");
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
  };
}

export function useUpdateTaskLabels(
  taskId: TaskTarget | number,
  scope?: TaskEditScope,
): UseMutationResult<TaskResponse, Error, TaskLabelsUpdateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateTaskLabelsMutationOptions({
      queryClient,
      haptics,
      taskId,
      scope,
    }),
  );
}
