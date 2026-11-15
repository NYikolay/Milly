import type { KeyboardEvent, ReactElement } from "react";

import checkIcon from "~/assets/icons/check.svg";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import { getRepeatPreset } from "~/lib/tasks/repeat";
import type { RepeatPeriod, TaskRepeat } from "~/lib/tasks/types";

interface RepeatMenuOption {
  key: string;
  label: string;
  period: RepeatPeriod | null;
}

const REPEAT_MENU_OPTIONS: RepeatMenuOption[] = [
  { key: "none", label: "Не повторяется", period: null },
  { key: "day", label: "Каждый день", period: "day" },
  { key: "week", label: "Каждую неделю", period: "week" },
  { key: "month", label: "Каждый месяц", period: "month" },
  { key: "year", label: "Каждый год", period: "year" },
];

const OPTION_CLASSES =
  "flex min-h-[53px] w-full items-center justify-between gap-[10px] text-left text-[15px] text-app-text transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export interface RepeatMenuProps {
  repeat: TaskRepeat | null;
  onSelectPreset: (period: RepeatPeriod | null) => void;
  onCustom: () => void;
  onClose: () => void;
}

function isOptionActive(
  optionPeriod: RepeatPeriod | null,
  preset: ReturnType<typeof getRepeatPreset>,
): boolean {
  return optionPeriod === null ? preset === "none" : preset === optionPeriod;
}

export function RepeatMenu({
  repeat,
  onSelectPreset,
  onCustom,
  onClose,
}: RepeatMenuProps): ReactElement {
  const preset = getRepeatPreset(repeat);

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      onClose();
    }
  }

  function handlePreset(period: RepeatPeriod | null) {
    onSelectPreset(period);
    onClose();
  }

  function handleCustom() {
    onCustom();
    onClose();
  }

  return (
    <div
      aria-label="Повтор задачи"
      className="mt-[10px] w-full rounded-[25px] border border-app-stroke bg-app-card p-[15px] shadow-lg"
      onKeyDown={handleKeyDown}
      role="listbox"
    >
      {REPEAT_MENU_OPTIONS.map((option, index) => {
        const isActive = isOptionActive(option.period, preset);

        return (
          <button
            aria-selected={isActive}
            className={cn(
              OPTION_CLASSES,
              index < REPEAT_MENU_OPTIONS.length - 1 && "border-b border-app-stroke",
            )}
            key={option.key}
            onClick={() => handlePreset(option.period)}
            role="option"
            type="button"
          >
            <span className="truncate">{option.label}</span>
            {isActive ? (
              <AssetIcon className="size-6 shrink-0 text-app-accent" src={checkIcon} />
            ) : (
              <span aria-hidden="true" className="size-6 shrink-0" />
            )}
          </button>
        );
      })}
      <button
        aria-selected={preset === "custom"}
        className={cn(OPTION_CLASSES, "text-app-accent")}
        onClick={handleCustom}
        role="option"
        type="button"
      >
        <span className="truncate">Настроить…</span>
        {preset === "custom" ? (
          <AssetIcon className="size-6 shrink-0 text-app-accent" src={checkIcon} />
        ) : (
          <span aria-hidden="true" className="size-6 shrink-0" />
        )}
      </button>
    </div>
  );
}
