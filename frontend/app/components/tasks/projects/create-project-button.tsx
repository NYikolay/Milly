import type { ReactElement } from "react";

export interface CreateProjectButtonProps {}

export function CreateProjectButton(): ReactElement {
  return (
    <button
      aria-disabled="true"
      className="h-[50px] w-full rounded-[25px] bg-app-card text-[15px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
      type="button"
    >
      Создать проект
    </button>
  );
}
