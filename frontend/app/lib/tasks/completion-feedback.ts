import { taskKeyForTarget } from "./completion-cache";
import { isPastDueUncompleteError } from "./task-reactivation";
import type { TaskTarget } from "./task-target";

export const TASK_COMPLETION_ERROR =
  "Не удалось обновить задачу. Попробуйте ещё раз.";

export interface CompletionMutationView {
  isPending: boolean;
  isError: boolean;
  variables?: { target: TaskTarget };
  error?: unknown;
}

export function getPendingTaskKey(
  mutation: CompletionMutationView,
): string | null {
  return mutation.isPending && mutation.variables !== undefined
    ? taskKeyForTarget(mutation.variables.target)
    : null;
}

export function getCompletionError(
  mutation: Pick<CompletionMutationView, "isError" | "error">,
): string | null {
  if (!mutation.isError || isPastDueUncompleteError(mutation.error)) {
    return null;
  }

  return TASK_COMPLETION_ERROR;
}
