import { useState } from "react";

import type { DeleteProjectModalProps } from "~/components/tasks/projects/delete-project-modal";
import { useDeleteProject } from "~/hooks/use-delete-project";
import { ApiError } from "~/lib/api/errors";
import { PROJECT_DELETE_ERROR } from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import { useTelegram } from "~/providers/telegram-provider";

export interface ProjectDeleteFlow {
  deleteTarget: ProjectResponse | null;
  isPending: boolean;
  deleteError: string | null;
  openDelete: (project: ProjectResponse) => void;
  closeDelete: () => void;
  confirmDelete: () => void;
  modalProps: DeleteProjectModalProps;
}

export function useProjectDeleteFlow(): ProjectDeleteFlow {
  const { haptics } = useTelegram();
  const [deleteTarget, setDeleteTarget] = useState<ProjectResponse | null>(
    null,
  );
  const deleteMutation = useDeleteProject(closeDelete);

  const isPending = deleteMutation.isPending;
  const deleteError =
    deleteMutation.isError &&
    !(
      deleteMutation.error instanceof ApiError &&
      deleteMutation.error.status === 404
    )
      ? PROJECT_DELETE_ERROR
      : null;

  function openDelete(project: ProjectResponse) {
    deleteMutation.reset();
    setDeleteTarget(project);
    haptics.selection();
  }

  function closeDelete() {
    deleteMutation.reset();
    setDeleteTarget(null);
  }

  function confirmDelete() {
    if (deleteTarget) {
      deleteMutation.mutate(deleteTarget.id);
    }
  }

  return {
    deleteTarget,
    isPending,
    deleteError,
    openDelete,
    closeDelete,
    confirmDelete,
    modalProps: {
      open: deleteTarget !== null,
      onOpenChange: (open) => {
        if (!open && !isPending) {
          closeDelete();
        }
      },
      projectName: deleteTarget?.name ?? "",
      isPending,
      error: deleteError,
      onConfirm: confirmDelete,
    },
  };
}
