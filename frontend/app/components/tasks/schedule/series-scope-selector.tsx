import type { ReactElement } from "react";

import { cn } from "~/lib/cn";
import type { TaskEditScope } from "~/lib/tasks/types";

export const SERIES_SCOPE_THIS_LABEL = "Эта задача";
export const SERIES_SCOPE_ALL_LABEL = "Все задачи";
export const SERIES_SCOPE_THIS_HINT = "Изменится только эта задача";
export const SERIES_SCOPE_ALL_HINT =
  "Изменения применяются ко всем повторяющимся задачам серии.";
export const SERIES_SCOPE_ALL_WARNING =
  "Даты уже созданных задач не изменятся.";

const SCOPE_OPTIONS: ReadonlyArray<{
  value: TaskEditScope;
  label: string;
}> = [
  { value: "this", label: SERIES_SCOPE_THIS_LABEL },
  { value: "all", label: SERIES_SCOPE_ALL_LABEL },
];

export function selectSeriesScope(
  value: TaskEditScope,
  onChange: (value: TaskEditScope) => void,
): void {
  onChange(value);
}

export interface SeriesScopeSelectorProps {
  value: TaskEditScope;
  onChange: (value: TaskEditScope) => void;
  className?: string;
  hintClassName?: string;
}

export function SeriesScopeSelector({
  value,
  onChange,
  className,
  hintClassName = "px-[15px]",
}: SeriesScopeSelectorProps): ReactElement {
  return (
    <div className={cn("flex flex-col gap-[10px]", className)}>
      <div
        aria-label="Область изменения"
        className="flex h-[50px] items-stretch gap-0 rounded-[28px] bg-app-card p-[5px]"
        role="radiogroup"
      >
        {SCOPE_OPTIONS.map((option) => {
          const active = option.value === value;

          return (
            <button
              aria-checked={active}
              className={cn(
                "flex min-w-0 flex-1 items-center justify-center rounded-[25px] px-[10px] text-[13px] leading-[1.4] transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
                active ? "bg-app-track text-app-accent" : "text-app-text",
              )}
              key={option.value}
              onClick={() => selectSeriesScope(option.value, onChange)}
              role="radio"
              type="button"
            >
              <span className="min-w-0 whitespace-nowrap">{option.label}</span>
            </button>
          );
        })}
      </div>
      <div className={cn("flex flex-col gap-0", hintClassName)}>
        <p className="whitespace-pre-line text-[13px] leading-[1.4] text-app-text-secondary">
          {value === "all"
            ? `${SERIES_SCOPE_ALL_HINT}\n${SERIES_SCOPE_ALL_WARNING}`
            : SERIES_SCOPE_THIS_HINT}
        </p>
      </div>
    </div>
  );
}
