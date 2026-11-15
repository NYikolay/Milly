import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { PROJECTS_QUERY_KEY } from "~/lib/projects/projects-query";
import { taskDetailQueryKey } from "~/lib/tasks/task-detail-cache";
import { showRepeatStoppedToast } from "~/lib/tasks/task-toasts";
import { updateTask } from "~/lib/tasks/tasks-api";
import type {
  TaskEditScope,
  TaskResponse,
  TaskUpdateInput,
} from "~/lib/tasks/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface UpdateTaskDueMutationOptions {
  mutationFn: (input: TaskUpdateInput) => Promise<TaskResponse>;
  onSuccess: (updated: TaskResponse, input?: TaskUpdateInput) => void;
  onError: (error: Error) => void;
}

export type TaskEditScopeSource =
  | TaskEditScope
  | (() => TaskEditScope | undefined);

function resolveScope(source: TaskEditScopeSource | undefined) {
  return typeof source === "function" ? source() : source;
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

export function createUpdateTaskDueMutationOptions({
  queryClient,
  haptics,
  taskId,
  scope: scopeSource,
  onUpdated,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  taskId: number;
  scope?: TaskEditScopeSource;
  onUpdated: (task: TaskResponse) => void;
}): UpdateTaskDueMutationOptions {
  const queryKey = taskDetailQueryKey(taskId);

  return {
    mutationFn: (input) => {
      const scope = resolveScope(scopeSource);
      const prepared = prepareScopedInput(input, scope);

      return scope === undefined
        ? updateTask(taskId, prepared)
        : updateTask(taskId, prepared, scope);
    },
    onSuccess: (updated, input) => {
      const scope = resolveScope(scopeSource);
      if (updated.id === taskId) {
        queryClient.setQueryData(taskDetailQueryKey(updated.id), updated);
      }
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
      haptics.notification("success");

      if (scope === "all" && input?.repeat === null) {
        showRepeatStoppedToast();
      }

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

export function useUpdateTaskDue(
  taskId: number,
  onUpdated: (task: TaskResponse) => void,
  scope?: TaskEditScopeSource,
): UseMutationResult<TaskResponse, Error, TaskUpdateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateTaskDueMutationOptions({
      queryClient,
      haptics,
      taskId,
      scope,
      onUpdated,
    }),
  );
}
