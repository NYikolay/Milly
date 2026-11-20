import type { ReactElement } from "react";

import checkIcon from "~/assets/icons/check.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import {
  BottomSheetFooter,
  BottomSheetPrimaryAction,
} from "~/components/ui/bottom-sheet";
import { cn } from "~/lib/cn";
import type { ColorResponse } from "~/lib/colors/types";
import type { LabelCreateColorState } from "~/lib/labels/label-create";

const STATUS_TEXT_CLASSES =
  "text-[15px] leading-[1.3] text-app-text-secondary";
const RETRY_BUTTON_CLASSES =
  "text-[13px] font-semibold text-app-accent transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";
const ROW_BUTTON_CLASSES =
  "flex h-[52px] w-full items-center gap-[15px] text-left transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export interface LabelColorStepProps {
  colorState: LabelCreateColorState;
  colors: readonly ColorResponse[];
  selectedId: number | null;
  onRetry: () => void;
  onSelect: (colorId: number) => void;
  onApply: () => void;
}

export function LabelColorStep({
  colorState,
  colors,
  selectedId,
  onRetry,
  onSelect,
  onApply,
}: LabelColorStepProps): ReactElement {
  return (
    <div className="flex flex-1 flex-col">
      {colorState === "loading" ? (
        <p
          aria-live="polite"
          className={STATUS_TEXT_CLASSES}
          role="status"
        >
          Загружаем цвета…
        </p>
      ) : null}

      {colorState === "error" ? (
        <div className="flex flex-col items-start gap-[10px]">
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
          aria-label="Цвета метки"
          className="flex flex-col gap-[5px]"
          role="radiogroup"
        >
          {colors.map((color, index) => {
            const isSelected = color.id === selectedId;

            return (
              <li key={color.id} role="presentation">
                <button
                  aria-checked={isSelected}
                  className={ROW_BUTTON_CLASSES}
                  onClick={() => onSelect(color.id)}
                  role="radio"
                  type="button"
                >
                  {isSelected ? (
                    <AssetIcon
                      className="size-6 shrink-0 text-app-accent"
                      src={checkIcon}
                    />
                  ) : (
                    <span aria-hidden="true" className="size-6 shrink-0" />
                  )}
                  <span
                    className={cn(
                      "flex h-full min-w-0 flex-1 items-center gap-[10px]",
                      index < colors.length - 1 &&
                        "border-b border-app-stroke",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className="size-[18px] shrink-0 rounded-full"
                      style={{ backgroundColor: color.hex }}
                    />
                    <span className="min-w-0 flex-1 truncate text-[16px] leading-[1.3] text-app-text">
                      {color.name}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}

      <BottomSheetFooter>
        <BottomSheetPrimaryAction
          disabled={colorState !== "ready" || selectedId === null}
          onClick={onApply}
        >
          Выбрать
        </BottomSheetPrimaryAction>
      </BottomSheetFooter>
    </div>
  );
}
