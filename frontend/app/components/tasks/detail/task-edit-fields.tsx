import { useId } from "react";
import type { ReactElement } from "react";
import { Controller } from "react-hook-form";
import type { UseFormReturn } from "react-hook-form";

import {
  TASK_DESCRIPTION_MAX_LENGTH,
  TASK_TITLE_MAX_LENGTH,
  type TaskEditFormValues,
} from "~/lib/tasks/task-edit";

const TITLE_INPUT_CLASSES =
  "h-[50px] w-full rounded-[25px] bg-app-track px-[15px] text-[15px] leading-[1.3] text-app-text outline-none placeholder:text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50";
const DESCRIPTION_INPUT_CLASSES =
  "h-[100px] w-full resize-none rounded-[25px] bg-app-track px-[15px] py-[15px] text-[15px] leading-[1.3] text-app-text outline-none placeholder:text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50";
const ERROR_CLASSES = "text-[13px] leading-[1.4] text-app-destructive";

export interface TaskEditFieldsProps {
  form: UseFormReturn<TaskEditFormValues>;
  isPending: boolean;
  onTitleChange: () => void;
  onDescriptionChange: () => void;
}

export function TaskEditFields({
  form,
  isPending,
  onTitleChange,
  onDescriptionChange,
}: TaskEditFieldsProps): ReactElement {
  const titleId = useId();
  const titleErrorId = useId();
  const descriptionId = useId();
  const descriptionErrorId = useId();

  const titleError = form.formState.errors.title?.message ?? null;
  const descriptionError = form.formState.errors.description?.message ?? null;

  return (
    <div className="flex flex-col gap-[10px] rounded-[25px] bg-app-card px-[15px] py-[15px]">
      <div className="flex w-full flex-col gap-[5px]">
        <label className="sr-only" htmlFor={titleId}>
          Название задачи
        </label>
        <Controller
          control={form.control}
          name="title"
          render={({ field }) => (
            <input
              {...field}
              aria-describedby={titleError ? titleErrorId : undefined}
              aria-invalid={titleError ? true : undefined}
              aria-required="true"
              autoComplete="off"
              className={TITLE_INPUT_CLASSES}
              disabled={isPending}
              id={titleId}
              maxLength={TASK_TITLE_MAX_LENGTH}
              onChange={(event) => {
                field.onChange(event);
                onTitleChange();
              }}
              placeholder="Название"
              type="text"
            />
          )}
        />
        {titleError ? (
          <p className={ERROR_CLASSES} id={titleErrorId} role="alert">
            {titleError}
          </p>
        ) : null}
      </div>

      <div className="flex w-full flex-col gap-[5px]">
        <label className="sr-only" htmlFor={descriptionId}>
          Описание задачи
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
              maxLength={TASK_DESCRIPTION_MAX_LENGTH}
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
  );
}
