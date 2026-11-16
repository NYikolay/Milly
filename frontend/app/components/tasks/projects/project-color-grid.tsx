import type { ReactElement } from "react";

import { cn } from "~/lib/cn";
import type { ColorPickerState } from "~/lib/colors/color-picker";
import type { ColorResponse } from "~/lib/colors/types";

const STATUS_TEXT_CLASSES =
  "px-[5px] py-[5px] text-[15px] leading-[1.3] text-app-text-secondary";
const RETRY_BUTTON_CLASSES =
  "text-[13px] font-semibold text-app-accent transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export interface ProjectColorGridProps {
  colorState: ColorPickerState;
  colors: readonly ColorResponse[];
  selectedId: number | null;
  isPending?: boolean;
  onRetry: () => void;
  onSelect: (colorId: number) => void;
}

export function ProjectColorGrid({
  colorState,
  colors,
  selectedId,
  isPending = false,
  onRetry,
  onSelect,
}: ProjectColorGridProps): ReactElement {
  return (
    <div className="rounded-[20px] bg-app-card p-[10px]">
      {colorState === "loading" ? (
        <p aria-live="polite" className={STATUS_TEXT_CLASSES} role="status">
          Загружаем цвета…
        </p>
      ) : null}

      {colorState === "error" ? (
        <div className="flex flex-col items-start gap-[10px] px-[5px] py-[5px]">
          <p className={STATUS_TEXT_CLASSES} role="alert">
            Не удалось загрузить цвета
          </p>
          <button
            className={RETRY_BUTTON_CLASSES}
            onClick={onRetry}
            type="button"
          >
            Повторить
          </button>
        </div>
      ) : null}

      {colorState === "empty" ? (
        <p className={STATUS_TEXT_CLASSES}>Нет доступных цветов</p>
      ) : null}

      {colorState === "ready" ? (
        <ul
          aria-label="Цвет проекта"
          className="grid grid-cols-[repeat(auto-fit,minmax(40px,1fr))] gap-[5px]"
          role="radiogroup"
        >
          {colors.map((color) => {
            const isSelected = color.id === selectedId;

            return (
              <li className="flex justify-center" key={color.id} role="presentation">
                <button
                  aria-checked={isSelected}
                  aria-label={color.name}
                  className={cn(
                    "flex size-10 items-center justify-center rounded-full border transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50",
                    isSelected ? "border-app-stroke" : "border-transparent",
                  )}
                  disabled={isPending}
                  onClick={() => onSelect(color.id)}
                  role="radio"
                  type="button"
                >
                  <span
                    aria-hidden="true"
                    className="size-[35px] rounded-full"
                    style={{ backgroundColor: color.hex }}
                  />
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
