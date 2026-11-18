import type { CSSProperties, ReactElement, ReactNode } from "react";

import { cn } from "~/lib/cn";

export interface FilterOptionRowProps {
  selected: boolean;
  role: "checkbox" | "radio";
  label: string;
  onClick: () => void;
  leading?: ReactNode;
  heightClassName?: string;
  showSeparator?: boolean;
  separatorPosition?: "bottom" | "top";
  contentGapClassName?: string;
  labelStyle?: CSSProperties;
}

export function FilterOptionRow({
  selected,
  role,
  label,
  onClick,
  leading,
  heightClassName,
  showSeparator,
  separatorPosition = "bottom",
  contentGapClassName = "gap-[5px]",
  labelStyle,
}: FilterOptionRowProps): ReactElement {
  return (
    <button
      aria-checked={selected}
      className={cn(
        "flex w-full items-center gap-[15px] text-left transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
        showSeparator &&
          separatorPosition === "top" &&
          "border-t border-app-stroke",
        heightClassName ?? "h-[52px]",
      )}
      onClick={onClick}
      role={role}
      type="button"
    >
      <span
        aria-hidden="true"
        className={cn(
          "flex size-5 shrink-0 items-center justify-center rounded-full",
          selected
            ? "border-2 border-app-accent"
            : "border-[1.5px] border-app-text-secondary/55",
        )}
      >
        {selected ? (
          <span className="size-[10px] rounded-full bg-app-accent" />
        ) : null}
      </span>
      <span
        className={cn(
          "flex h-full min-w-0 flex-1 items-center",
          contentGapClassName,
          showSeparator &&
            separatorPosition === "bottom" &&
            "border-b border-app-stroke",
        )}
      >
        {leading}
        <span
          className="min-w-0 flex-1 truncate text-[16px] leading-[1.3]"
          style={labelStyle}
        >
          {label}
        </span>
      </span>
    </button>
  );
}
