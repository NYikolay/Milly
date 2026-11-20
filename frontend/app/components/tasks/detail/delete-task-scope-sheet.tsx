import { useRef } from "react";
import type { ReactElement } from "react";

import { Modal } from "~/components/ui/modal";
import type { TaskDeleteScope } from "~/lib/tasks/types";

export const DELETE_TASK_SCOPE_TITLE = "Удалить повторяющуюся задачу?";

export const DELETE_TASK_SCOPE_OPTIONS: ReadonlyArray<{
  value: TaskDeleteScope;
  label: string;
  description: string;
}> = [
  {
    value: "this",
    label: "Только эту задачу",
    description: "Будет удалён только выбранный экземпляр",
  },
  {
    value: "this_and_following",
    label: "Эту и следующие",
    description: "Будут удалены эта и все последующие записи серии",
  },
  {
    value: "all",
    label: "Все задачи",
    description: "Будут удалены все задачи серии, включая выполненные",
  },
];

export function selectDeleteTaskScope(
  scope: TaskDeleteScope,
  onConfirm: (scope: TaskDeleteScope) => void,
): void {
  onConfirm(scope);
}

export interface DeleteTaskScopeSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  isPending: boolean;
  error: string | null;
  onConfirm: (scope: TaskDeleteScope) => void;
}

export function DeleteTaskScopeSheet({
  open,
  onOpenChange,
  isPending,
  error,
  onConfirm,
}: DeleteTaskScopeSheetProps): ReactElement {
  const cancelRef = useRef<HTMLButtonElement>(null);

  return (
    <Modal
      className="inset-x-0 bottom-0 z-50 mx-auto w-full max-w-md pb-[max(15px,var(--app-inset-bottom))] pl-[max(16px,var(--app-inset-left))] pr-[max(16px,var(--app-inset-right))]"
      closeOnEscape={!isPending}
      closeOnOverlayClick={!isPending}
      initialFocusRef={cancelRef}
      labelledBy="delete-task-scope-title"
      onOpenChange={onOpenChange}
      open={open}
      variant="sheet"
    >
      <div className="flex flex-col gap-[10px]">
        <div className="flex flex-col gap-[15px] overflow-hidden rounded-[28px] bg-app-card p-[15px]">
          <div className="border-b border-app-stroke pb-[15px] text-center">
            <h2
              className="text-[16px] font-normal leading-[1.3] text-app-text"
              id="delete-task-scope-title"
            >
              {DELETE_TASK_SCOPE_TITLE}
            </h2>
            {error ? (
              <p
                className="mt-[10px] text-[13px] leading-[1.4] text-app-destructive"
                role="alert"
              >
                {error}
              </p>
            ) : null}
          </div>
          <div className="flex flex-col">
            {DELETE_TASK_SCOPE_OPTIONS.map((option) => (
              <button
                aria-busy={isPending || undefined}
                className="flex w-full flex-col gap-[5px] border-b border-app-stroke py-[15px] text-left first:pt-0 last:border-b-0 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70 disabled:opacity-50"
                disabled={isPending}
                key={option.value}
                onClick={() => selectDeleteTaskScope(option.value, onConfirm)}
                type="button"
              >
                <span className="text-[16px] font-semibold leading-[1.4] text-app-destructive">
                  {option.label}
                </span>
                <span className="text-[13px] leading-[1.4] text-app-text-secondary">
                  {option.description}
                </span>
              </button>
            ))}
          </div>
        </div>
        <button
          aria-busy={isPending || undefined}
          className="h-[50px] w-full rounded-[25px] bg-app-card text-[16px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70 disabled:opacity-50"
          disabled={isPending}
          onClick={() => onOpenChange(false)}
          ref={cancelRef}
          type="button"
        >
          Отмена
        </button>
      </div>
    </Modal>
  );
}
