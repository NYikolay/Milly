import { toast } from "sonner";

export const PROJECT_CREATED_TOAST_MESSAGE = "Проект создан";
export const PROJECT_UPDATED_TOAST_MESSAGE = "Проект изменён";
export const PROJECT_ARCHIVED_TOAST_MESSAGE = "Проект перенесён в архив";
export const PROJECT_UNARCHIVED_TOAST_MESSAGE = "Проект восстановлен";
export const PROJECT_DELETED_TOAST_MESSAGE = "Проект удалён";
export const PROJECT_ARCHIVE_ERROR =
  "Не удалось перенести проект в архив. Попробуйте ещё раз.";
export const PROJECT_UNARCHIVE_ERROR =
  "Не удалось восстановить проект. Попробуйте ещё раз.";
export const PROJECT_DELETE_ERROR =
  "Не удалось удалить проект. Попробуйте ещё раз.";

export function showProjectCreatedToast(): void {
  toast.success(PROJECT_CREATED_TOAST_MESSAGE);
}

export function showProjectUpdatedToast(): void {
  toast.success(PROJECT_UPDATED_TOAST_MESSAGE);
}

export function showProjectArchivedToast(): void {
  toast.success(PROJECT_ARCHIVED_TOAST_MESSAGE);
}

export function showProjectUnarchivedToast(): void {
  toast.success(PROJECT_UNARCHIVED_TOAST_MESSAGE);
}

export function showProjectDeletedToast(): void {
  toast.success(PROJECT_DELETED_TOAST_MESSAGE);
}

export function showProjectArchiveErrorToast(): void {
  toast.error(PROJECT_ARCHIVE_ERROR, { icon: null });
}

export function showProjectUnarchiveErrorToast(): void {
  toast.error(PROJECT_UNARCHIVE_ERROR, { icon: null });
}
