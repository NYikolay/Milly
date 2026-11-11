import type { ReactElement } from "react";

import editIcon from "~/assets/icons/edit.svg?no-inline";

import { FloatingActionButton } from "~/components/ui/floating-action-button";

export interface AddTaskButtonProps {
  onClick: () => void;
  hidden?: boolean;
}

export function AddTaskButton({
  onClick,
  hidden = false,
}: AddTaskButtonProps): ReactElement {
  return (
    <FloatingActionButton
      ariaLabel="Добавить задачу"
      hidden={hidden}
      iconSrc={editIcon}
      onClick={onClick}
    />
  );
}
