import type { QueryClient, QueryKey } from "@tanstack/react-query";

import { PROJECTS_QUERY_KEY } from "~/lib/projects/projects-query";

import type { TaskTarget } from "./task-target";
import { isPastDueUncompleteError } from "./task-reactivation";
import {
  completeTask,
  completeTaskOccurrence,
  uncompleteTask,
} from "./tasks-api";
import type { TaskResponse } from "./types";

export interface TaskCompletionVariables {
  target: TaskTarget;
  nextCompleted: boolean;
}

export interface TaskCompletionHaptics {
  selection: () => void;
  notification: (type: "success" | "error") => void;
}

export interface TaskCompletionMutationContext<TData> {
  previous: TData | undefined;
}

export interface TaskCompletionMutationOptions<TData> {
  mutationFn: (variables: TaskCompletionVariables) => Promise<TaskResponse>;
  onMutate: (
    variables: TaskCompletionVariables,
  ) => Promise<TaskCompletionMutationContext<TData>>;
  onError: (
    error: Error,
    variables: TaskCompletionVariables,
    context: TaskCompletionMutationContext<TData> | undefined,
  ) => void;
  onSuccess: (updatedTask: TaskResponse) => void;
  onSettled: () => void;
}

export interface CreateTaskCompletionMutationOptionsParams<TData> {
  queryClient: QueryClient;
  haptics: TaskCompletionHaptics;
  queryKey: QueryKey;
  findTask: (
    data: TData | undefined,
    target: TaskTarget,
  ) => TaskResponse | undefined;
  applyOptimistic: (
    data: TData | undefined,
    target: TaskTarget,
    completedAt: string | null,
  ) => TData | undefined;
  applySuccess: (
    data: TData | undefined,
    updatedTask: TaskResponse,
  ) => TData | undefined;
  onPastDueError?: () => void;
}

export const UNCOMPLETE_VIRTUAL_TASK_ERROR =
  "Cannot uncomplete a virtual task";

export function completeTaskTarget(
  target: TaskTarget,
): Promise<TaskResponse> {
  return target.kind === "task"
    ? completeTask(target.taskId)
    : completeTaskOccurrence(target.seriesId, target.occurrenceOn);
}

export function uncompleteTaskTarget(
  target: TaskTarget,
  task: Pick<TaskResponse, "id"> | undefined,
): Promise<TaskResponse> {
  if (task !== undefined && task.id !== null) {
    return uncompleteTask(task.id);
  }

  if (target.kind === "task") {
    return uncompleteTask(target.taskId);
  }

  return Promise.reject(new Error(UNCOMPLETE_VIRTUAL_TASK_ERROR));
}

export function createTaskCompletionMutationOptions<TData>({
  queryClient,
  haptics,
  queryKey,
  findTask,
  applyOptimistic,
  applySuccess,
  onPastDueError,
}: CreateTaskCompletionMutationOptionsParams<TData>): TaskCompletionMutationOptions<TData> {
  return {
    mutationFn: ({ target, nextCompleted }) =>
      nextCompleted
        ? completeTaskTarget(target)
        : uncompleteTaskTarget(
            target,
            findTask(queryClient.getQueryData<TData>(queryKey), target),
          ),
    onMutate: async ({ target, nextCompleted }) => {
      haptics.selection();
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<TData>(queryKey);

      queryClient.setQueryData<TData>(queryKey, (data) =>
        applyOptimistic(
          data,
          target,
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
        onPastDueError?.();
      }
    },
    onSuccess: (updatedTask) => {
      haptics.notification("success");
      queryClient.setQueryData<TData>(queryKey, (data) =>
        applySuccess(data, updatedTask),
      );
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    },
  };
}
