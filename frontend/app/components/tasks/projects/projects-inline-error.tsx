import type { ReactElement } from "react";

export interface ProjectsInlineErrorProps {
  onRetry: () => void;
}

export function ProjectsInlineError({
  onRetry,
}: ProjectsInlineErrorProps): ReactElement {
  return (
    <div
      className="flex flex-col gap-[10px] rounded-[20px] bg-app-card p-[15px]"
      role="alert"
    >
      <p className="text-[13px] leading-[1.4] text-app-text">
        Не удалось обновить проекты
      </p>
      <button
        className="self-start text-[13px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
        onClick={onRetry}
        type="button"
      >
        Повторить
      </button>
    </div>
  );
}
