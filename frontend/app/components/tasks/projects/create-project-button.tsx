import type { ReactElement } from "react";

export interface CreateProjectButtonProps {
  onCreate: () => void;
}

export function CreateProjectButton({
  onCreate,
}: CreateProjectButtonProps): ReactElement {
  return (
    <button
      className="h-[50px] w-full rounded-[25px] bg-app-card text-[15px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70"
      onClick={onCreate}
      type="button"
    >
      Создать проект
    </button>
  );
}
