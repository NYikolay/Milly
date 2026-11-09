import { toast } from "sonner";

export const LABEL_CREATED_TOAST_MESSAGE = "Метка создана";

export function showLabelCreatedToast(): void {
  toast.success(LABEL_CREATED_TOAST_MESSAGE);
}
