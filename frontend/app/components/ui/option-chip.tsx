import type { ReactElement, ReactNode, Ref } from "react";

import { cn } from "~/lib/cn";

export interface OptionChipProps {
  icon?: ReactNode;
  iconGap?: "tight" | "default";
  label?: string;
  endIcon?: ReactNode;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  ariaLabel: string;
  className?: string;
  buttonRef?: Ref<HTMLButtonElement>;
}

export function OptionChip({
  icon,
  iconGap = "default",
  label,
  endIcon,
  active = false,
  disabled = false,
  onClick,
  ariaLabel,
  className,
  buttonRef,
}: OptionChipProps): ReactElement {
  return (
    <button
      ref={buttonRef}
      aria-disabled={disabled ? true : undefined}
      aria-haspopup={disabled ? undefined : "dialog"}
      aria-label={ariaLabel}
      className={cn(
        "inline-flex h-[45px] max-w-[200px] shrink-0 items-center whitespace-nowrap border bg-app-card transition-colors active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
        label
          ? "rounded-[28px] px-[10px] text-[12px]"
          : "w-[45px] justify-center rounded-[50px] px-0",
        iconGap === "tight" ? "gap-[2px]" : "gap-[5px]",
        active
          ? "border-app-accent text-app-accent"
          : "border-app-stroke text-app-text",
        className,
      )}
      onClick={disabled ? undefined : onClick}
      tabIndex={disabled ? -1 : undefined}
      type="button"
    >
      {icon}
      {label ? <span className="min-w-0 truncate">{label}</span> : null}
      {endIcon}
    </button>
  );
}
