import { useRef } from "react";
import type { ReactElement } from "react";

import { Modal } from "~/components/ui/modal";

export interface DeleteProjectModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectName: string;
  isPending: boolean;
  error: string | null;
  onConfirm: () => void;
}

export function DeleteProjectModal({
  open,
  onOpenChange,
  projectName,
  isPending,
  error,
  onConfirm,
}: DeleteProjectModalProps): ReactElement {
  const cancelRef = useRef<HTMLButtonElement>(null);

  return (
    <Modal
      className="inset-x-0 bottom-0 z-50 mx-auto w-full max-w-md pb-[max(15px,var(--app-inset-bottom))] pl-[max(16px,var(--app-inset-left))] pr-[max(16px,var(--app-inset-right))]"
      closeOnEscape={!isPending}
      closeOnOverlayClick={!isPending}
      describedBy="delete-project-description"
      initialFocusRef={cancelRef}
      labelledBy="delete-project-title"
      onOpenChange={onOpenChange}
      open={open}
      variant="sheet"
    >
      <div className="flex flex-col gap-[10px]">
        <div className="overflow-hidden rounded-[25px] bg-app-card">
          <div className="border-b border-app-stroke px-[15px] pb-[16px] pt-[22px] text-center">
            <h2
              className="break-words text-[16px] leading-[1.3] text-app-text"
              id="delete-project-title"
            >
              Вы точно хотите удалить проект{" "}
              <span className="font-semibold">{projectName}</span>?
            </h2>
            <p
              className="mt-[3px] text-[13px] leading-[1.4] text-app-text-secondary"
              id="delete-project-description"
            >
              Все задачи проекта также будут удалены
            </p>
            {error ? (
              <p
                className="mt-[10px] text-[13px] leading-[1.4] text-app-destructive"
                role="alert"
              >
                {error}
              </p>
            ) : null}
          </div>
          <button
            aria-busy={isPending || undefined}
            className="flex h-[56px] w-full items-center justify-center pb-[7px] text-[16px] font-semibold leading-[19px] text-app-destructive focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70 disabled:opacity-50"
            disabled={isPending}
            onClick={onConfirm}
            type="button"
          >
            Удалить проект
          </button>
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
