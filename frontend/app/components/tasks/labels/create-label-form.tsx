import { useId } from "react";
import type { FormEventHandler, ReactElement } from "react";
import { Controller } from "react-hook-form";
import type { UseFormReturn } from "react-hook-form";

import chevronRightIcon from "~/assets/icons/chevron-right.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import {
  BottomSheetFooter,
  BottomSheetPrimaryAction,
} from "~/components/ui/bottom-sheet";
import type { ColorResponse } from "~/lib/colors/types";
import {
  isLabelCreateSubmittable,
  LABEL_NAME_MAX_LENGTH,
  type LabelCreateColorState,
  type LabelCreateFormValues,
} from "~/lib/labels/label-create";

const RETRY_BUTTON_CLASSES =
  "self-start text-[13px] font-semibold text-app-accent transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

function getColorText(
  colorState: LabelCreateColorState,
  selectedColor: ColorResponse | null,
): string {
  if (colorState === "ready" && selectedColor) {
    return selectedColor.name;
  }

  if (colorState === "loading") {
    return "Загружаем цвета…";
  }

  if (colorState === "error") {
    return "Не удалось загрузить цвета";
  }

  return "Нет доступных цветов";
}

export interface CreateLabelFormProps {
  form: UseFormReturn<LabelCreateFormValues>;
  colorState: LabelCreateColorState;
  selectedColor: ColorResponse | null;
  isPending: boolean;
  serverNameError: string | null;
  formError: string | null;
  onNameChange: () => void;
  onOpenColor: () => void;
  onRetryPalette: () => void;
  onSubmit: FormEventHandler<HTMLFormElement>;
}

export function CreateLabelForm({
  form,
  colorState,
  selectedColor,
  isPending,
  serverNameError,
  formError,
  onNameChange,
  onOpenColor,
  onRetryPalette,
  onSubmit,
}: CreateLabelFormProps): ReactElement {
  const nameId = useId();
  const nameErrorId = useId();
  const nameError =
    serverNameError ?? form.formState.errors.name?.message ?? null;
  const name = form.watch("name");
  const canSubmit = isLabelCreateSubmittable({
    name,
    hasColor: colorState === "ready" && selectedColor !== null,
    isPending,
  });

  return (
    <form
      className="flex flex-1 flex-col pt-[15px]"
      noValidate
      onSubmit={onSubmit}
    >
      <div className="flex flex-col gap-[5px]">
        <div className="flex items-center justify-between gap-[10px]">
          <label
            className="text-[16px] leading-[1.4] text-app-text"
            htmlFor={nameId}
          >
            Название *
          </label>
          <span className="text-[13px] leading-[1.4] text-app-input-hint">
            {name.length}/{LABEL_NAME_MAX_LENGTH}
          </span>
        </div>
        <Controller
          control={form.control}
          name="name"
          render={({ field }) => (
            <input
              {...field}
              aria-describedby={nameError ? nameErrorId : undefined}
              aria-invalid={nameError ? true : undefined}
              aria-required="true"
              autoComplete="off"
              className="h-[50px] w-full rounded-[28px] border border-app-stroke bg-app-stroke px-[15px] text-[16px] leading-[1.3] text-app-text outline-none placeholder:text-app-input-hint focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent/45"
              id={nameId}
              maxLength={LABEL_NAME_MAX_LENGTH}
              onChange={(event) => {
                field.onChange(event);
                onNameChange();
              }}
              placeholder="Название метки"
              type="text"
            />
          )}
        />
        {nameError ? (
          <p
            className="text-[13px] leading-[1.4] text-app-destructive"
            id={nameErrorId}
            role="alert"
          >
            {nameError}
          </p>
        ) : null}
      </div>

      <div className="mt-[15px] flex flex-col gap-[5px]">
        <span className="text-[16px] leading-[1.4] text-app-text">Цвет</span>
        <button
          aria-label="Выбрать цвет"
          className="flex h-[52px] w-full items-center gap-[10px] text-left transition-opacity active:opacity-70 disabled:opacity-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          disabled={colorState !== "ready" || isPending}
          onClick={onOpenColor}
          type="button"
        >
          <span
            aria-hidden="true"
            className="size-[18px] shrink-0 rounded-full bg-app-track"
            style={
              selectedColor
                ? { backgroundColor: selectedColor.hex }
                : undefined
            }
          />
          <span className="min-w-0 flex-1 truncate text-[16px] leading-[1.3] text-app-text">
            {getColorText(colorState, selectedColor)}
          </span>
          {colorState === "ready" ? (
            <AssetIcon
              className="size-[18px] shrink-0 text-app-text-secondary"
              src={chevronRightIcon}
            />
          ) : null}
        </button>
        {colorState === "error" ? (
          <button
            className={RETRY_BUTTON_CLASSES}
            onClick={onRetryPalette}
            type="button"
          >
            Повторить
          </button>
        ) : null}
      </div>

      {formError ? (
        <p
          className="mt-[15px] text-[13px] leading-[1.4] text-app-destructive"
          role="alert"
        >
          {formError}
        </p>
      ) : null}

      <BottomSheetFooter>
        <BottomSheetPrimaryAction
          aria-busy={isPending || undefined}
          disabled={!canSubmit}
          type="submit"
        >
          {isPending ? "Создаём…" : "Готово"}
        </BottomSheetPrimaryAction>
      </BottomSheetFooter>
    </form>
  );
}
