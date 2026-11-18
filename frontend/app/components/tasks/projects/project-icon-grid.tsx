import type { ReactElement } from "react";

import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import { PROJECT_ICON_OPTIONS } from "~/lib/projects/project-icons";

export interface ProjectIconGridProps {
  selectedKey: string;
  isPending?: boolean;
  onSelect: (key: string) => void;
}

export function ProjectIconGrid({
  selectedKey,
  isPending = false,
  onSelect,
}: ProjectIconGridProps): ReactElement {
  return (
    <div className="rounded-[28px] bg-app-card p-[15px]">
      <ul
        aria-label="Иконка проекта"
        className="grid grid-cols-[repeat(auto-fit,minmax(35px,1fr))] gap-[10px]"
        role="radiogroup"
      >
        {PROJECT_ICON_OPTIONS.map((option) => {
          const isSelected = option.key === selectedKey;

          return (
            <li
              className="flex justify-center"
              key={option.key}
              role="presentation"
            >
              <button
                aria-checked={isSelected}
                aria-label={option.label}
                className={cn(
                  "flex size-[35px] items-center justify-center rounded-full border bg-app-track text-app-text transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50",
                  isSelected ? "border-app-accent" : "border-transparent",
                )}
                disabled={isPending}
                onClick={() => onSelect(option.key)}
                role="radio"
                type="button"
              >
                <AssetIcon className="size-6" src={option.src} />
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
