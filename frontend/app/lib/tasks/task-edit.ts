import type { FieldErrors, Resolver } from "react-hook-form";
import { z } from "zod";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import type { TaskUpdateInput } from "./types";

export const TASK_TITLE_MAX_LENGTH = 120;
export const TASK_DESCRIPTION_MAX_LENGTH = 5000;

export interface TaskEditFormValues {
  title: string;
  description: string;
}

export const taskEditSchema: z.ZodType<TaskEditFormValues> = z.object({
  title: z
    .string()
    .trim()
    .min(1, "Введите название задачи")
    .max(TASK_TITLE_MAX_LENGTH, "Название не должно превышать 120 символов"),
  description: z
    .string()
    .max(
      TASK_DESCRIPTION_MAX_LENGTH,
      "Описание не должно превышать 5000 символов",
    ),
});

export const taskEditResolver: Resolver<TaskEditFormValues> = async (
  values,
) => {
  const result = taskEditSchema.safeParse(values);

  if (result.success) {
    return { values: result.data, errors: {} };
  }

  const issue = result.error.issues[0];
  const type = issue?.code ?? "validation";

  if (issue?.path[0] === "description") {
    const errors: FieldErrors<TaskEditFormValues> = {
      description: {
        type,
        message: issue?.message ?? "Описание не должно превышать 5000 символов",
      },
    };

    return { values: {}, errors };
  }

  const errors: FieldErrors<TaskEditFormValues> = {
    title: {
      type,
      message: issue?.message ?? "Введите название задачи",
    },
  };

  return { values: {}, errors };
};

export function isTaskEditSubmittable({
  title,
  isPending,
}: {
  title: string;
  isPending: boolean;
}): boolean {
  return !isPending && title.trim().length > 0;
}

export function buildTaskEditInput(
  values: TaskEditFormValues,
): TaskUpdateInput {
  const description =
    values.description.trim().length === 0 ? null : values.description;

  return {
    title: values.title.trim(),
    description,
  };
}

const NOT_FOUND_COPY = "Задача не найдена";
const NETWORK_COPY =
  "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.";
const VALIDATION_COPY =
  "Проверьте название и описание задачи и попробуйте ещё раз.";
const RATE_LIMITED_COPY = "Слишком много запросов. Попробуйте позже.";
const SERVICE_UNAVAILABLE_COPY =
  "Сервис временно недоступен. Попробуйте ещё раз.";
const GENERIC_COPY = "Не удалось сохранить изменения. Попробуйте ещё раз.";

export function describeTaskEditError(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return NOT_FOUND_COPY;
  }

  if (error instanceof ApiNetworkError) {
    return NETWORK_COPY;
  }

  if (error instanceof ApiError) {
    if (error.status === 400 || error.status === 422) {
      return VALIDATION_COPY;
    }

    if (error.status === 429) {
      return RATE_LIMITED_COPY;
    }

    if (error.status >= 500) {
      return SERVICE_UNAVAILABLE_COPY;
    }
  }

  return GENERIC_COPY;
}
