import { useId } from "react";
import type { FormEventHandler, ReactElement } from "react";
import { Controller } from "react-hook-form";
import type { UseFormReturn } from "react-hook-form";

import { ProjectIconBadge } from "~/components/tasks/quick-add/project-icon-badge";
import type { ColorPickerState } from "~/lib/colors/color-picker";
import type { ColorResponse } from "~/lib/colors/types";
import {
  isProjectCreateSubmittable,
  PROJECT_DESCRIPTION_MAX_LENGTH,
  PROJECT_NAME_MAX_LENGTH,
} from "~/lib/projects/project-create";
import type {
  ProjectCreateFormValues,
  ProjectFormMode,
} from "~/lib/projects/project-create";
import { getProjectIcon } from "~/lib/projects/project-icons";

import { ProjectColorGrid } from "./project-color-grid";
import { ProjectIconGrid } from "./project-icon-grid";

const NAME_INPUT_CLASSES =
  "h-[50px] w-full rounded-[20px] bg-app-track px-[15px] text-[16px] leading-[1.3] text-app-text outline-none placeholder:text-app-input-hint focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent/45 disabled:opacity-50";
const DESCRIPTION_INPUT_CLASSES =
  "h-[100px] w-full resize-none rounded-[20px] bg-app-track px-[15px] py-[15px] text-[16px] leading-[1.3] text-app-text outline-none placeholder:text-app-input-hint focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent/45 disabled:opacity-50";
const ERROR_CLASSES = "text-[13px] leading-[1.4] text-app-destructive";
const PRIMARY_ACTION_CLASSES =
  "flex h-[50px] w-full items-center justify-center rounded-[28px] bg-app-accent text-[16px] font-semibold text-white transition-opacity active:opacity-70 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export interface ProjectCreateFormProps {
  form: UseFormReturn<ProjectCreateFormValues>;
  mode?: ProjectFormMode;
  colorState: ColorPickerState;
  colors: readonly ColorResponse[];
  selectedColorId: number | null;
  selectedIconKey: string;
  isPending: boolean;
  serverNameError: string | null;
  formError: string | null;
  onSelectColor: (colorId: number) => void;
  onSelectIcon: (key: string) => void;
  onRetryPalette: () => void;
  onNameChange: () => void;
  onDescriptionChange: () => void;
  onSubmit: FormEventHandler<HTMLFormElement>;
}

export function ProjectCreateForm({
  form,
  mode = "create",
  colorState,
  colors,
  selectedColorId,
  selectedIconKey,
  isPending,
  serverNameError,
  formError,
  onSelectColor,
  onSelectIcon,
  onRetryPalette,
  onNameChange,
  onDescriptionChange,
  onSubmit,
}: ProjectCreateFormProps): ReactElement {
  const nameId = useId();
  const nameErrorId = useId();
  const descriptionId = useId();
  const descriptionErrorId = useId();

  const isEdit = mode === "edit";
  const nameError =
    serverNameError ?? form.formState.errors.name?.message ?? null;
  const descriptionError =
    form.formState.errors.description?.message ?? null;
  const name = form.watch("name");
  const selectedColor =
    colors.find((color) => color.id === selectedColorId) ?? null;
  const canSubmit = isProjectCreateSubmittable({
    name,
    hasColor: colorState === "ready" && selectedColor !== null,
    isPending,
  });

  return (
    <form
      aria-label={isEdit ? "Редактирование проекта" : "Создание проекта"}
      className="flex flex-1 flex-col gap-2"
      noValidate
      onSubmit={onSubmit}
    >
      <div className="flex shrink-0 flex-col items-center gap-[15px] rounded-[28px] bg-app-card px-[15px] py-3">
        <ProjectIconBadge
          colorHex={selectedColor?.hex ?? null}
          icon={getProjectIcon(selectedIconKey)}
          size="large"
        />

        <div className="flex w-full flex-col gap-[5px]">
          <label className="sr-only" htmlFor={nameId}>
            Название проекта
          </label>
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
                className={NAME_INPUT_CLASSES}
                disabled={isPending}
                id={nameId}
                maxLength={PROJECT_NAME_MAX_LENGTH}
                onChange={(event) => {
                  field.onChange(event);
                  onNameChange();
                }}
                placeholder="Название"
                type="text"
              />
            )}
          />
          {nameError ? (
            <p className={ERROR_CLASSES} id={nameErrorId} role="alert">
              {nameError}
            </p>
          ) : null}
        </div>

        <div className="flex w-full flex-col gap-[5px]">
          <label className="sr-only" htmlFor={descriptionId}>
            Описание проекта
          </label>
          <Controller
            control={form.control}
            name="description"
            render={({ field }) => (
              <textarea
                {...field}
                aria-describedby={
                  descriptionError ? descriptionErrorId : undefined
                }
                aria-invalid={descriptionError ? true : undefined}
                className={DESCRIPTION_INPUT_CLASSES}
                disabled={isPending}
                id={descriptionId}
                maxLength={PROJECT_DESCRIPTION_MAX_LENGTH}
                onChange={(event) => {
                  field.onChange(event);
                  onDescriptionChange();
                }}
                placeholder="Описание"
              />
            )}
          />
          {descriptionError ? (
            <p className={ERROR_CLASSES} id={descriptionErrorId} role="alert">
              {descriptionError}
            </p>
          ) : null}
        </div>
      </div>

      <div className="pt-[15px]">
        <ProjectColorGrid
          colorState={colorState}
          colors={colors}
          isPending={isPending}
          onRetry={onRetryPalette}
          onSelect={onSelectColor}
          selectedId={selectedColorId}
        />
      </div>

      <div className="pt-[15px]">
        <ProjectIconGrid
          isPending={isPending}
          onSelect={onSelectIcon}
          selectedKey={selectedIconKey}
        />
      </div>

      {formError ? (
        <p className={ERROR_CLASSES} role="alert">
          {formError}
        </p>
      ) : null}

      <div className="mt-auto pt-[15px]">
        <button
          aria-busy={isPending || undefined}
          className={PRIMARY_ACTION_CLASSES}
          disabled={!canSubmit}
          type="submit"
        >
          {isEdit
            ? isPending
              ? "Сохраняем…"
              : "Сохранить"
            : isPending
              ? "Создаём…"
              : "Создать"}
        </button>
      </div>
    </form>
  );
}
