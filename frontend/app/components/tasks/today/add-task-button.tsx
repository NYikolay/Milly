import type { ReactElement } from "react";

import plusIcon from "~/assets/icons/plus.svg?no-inline";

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
      iconSrc={plusIcon}
      onClick={onClick}
    />
  );
}
