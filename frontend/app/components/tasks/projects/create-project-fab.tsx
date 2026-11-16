import type { ReactElement } from "react";

import plusIcon from "~/assets/icons/plus.svg?no-inline";
import { FloatingActionButton } from "~/components/ui/floating-action-button";

export interface CreateProjectFabProps {
  onClick: () => void;
}

export function CreateProjectFab({
  onClick,
}: CreateProjectFabProps): ReactElement {
  return (
    <FloatingActionButton
      ariaLabel="Создать проект"
      iconSrc={plusIcon}
      onClick={onClick}
    />
  );
}
