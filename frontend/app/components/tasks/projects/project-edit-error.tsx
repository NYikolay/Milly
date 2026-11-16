import type { ReactElement } from "react";

export type ProjectEditErrorProps =
  | { kind: "not-found"; onBack: () => void }
  | { kind: "load-error"; onBack: () => void; onRetry: () => void };

export function ProjectEditError(props: ProjectEditErrorProps): ReactElement {
  const isNotFound = props.kind === "not-found";

  return (
    <div className="pt-4">
      <div
        className="flex flex-col gap-[10px] rounded-[20px] bg-app-card p-[15px]"
        role="alert"
      >
        <p className="text-[17px] font-semibold leading-[1.4] text-app-text">
          {isNotFound ? "Проект не найден" : "Не удалось загрузить проект"}
        </p>
        <button
          className="self-start text-[15px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          onClick={props.kind === "not-found" ? props.onBack : props.onRetry}
          type="button"
        >
          {isNotFound ? "Назад" : "Повторить"}
        </button>
      </div>
    </div>
  );
}
