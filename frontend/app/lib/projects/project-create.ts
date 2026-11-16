import type { FieldErrors, Resolver } from "react-hook-form";
import { z } from "zod";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import type { ProjectCreateInput, ProjectResponse } from "./types";

export const PROJECT_NAME_MAX_LENGTH = 120;
export const PROJECT_DESCRIPTION_MAX_LENGTH = 5000;

export type ProjectFormMode = "create" | "edit";

export interface ProjectCreateFormValues {
  name: string;
  description: string;
}

export const projectCreateSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Введите название проекта")
    .max(
      PROJECT_NAME_MAX_LENGTH,
      "Название не должно превышать 120 символов",
    ),
  description: z
    .string()
    .max(
      PROJECT_DESCRIPTION_MAX_LENGTH,
      "Описание не должно превышать 5000 символов",
    ),
});

export const projectCreateResolver: Resolver<ProjectCreateFormValues> = async (
  values,
) => {
  const result = projectCreateSchema.safeParse(values);

  if (result.success) {
    return { values: result.data, errors: {} };
  }

  const issue = result.error.issues[0];
  const type = issue?.code ?? "validation";

  if (issue?.path[0] === "description") {
    const errors: FieldErrors<ProjectCreateFormValues> = {
      description: {
        type,
        message: issue?.message ?? "Описание не должно превышать 5000 символов",
      },
    };

    return { values: {}, errors };
  }

  const errors: FieldErrors<ProjectCreateFormValues> = {
    name: {
      type,
      message: issue?.message ?? "Введите название проекта",
    },
  };

  return { values: {}, errors };
};

export function isProjectCreateSubmittable({
  name,
  hasColor,
  isPending,
}: {
  name: string;
  hasColor: boolean;
  isPending: boolean;
}): boolean {
  return !isPending && hasColor && name.trim().length > 0;
}

export function buildProjectCreateInput(
  values: ProjectCreateFormValues,
  colorId: number,
  icon: string,
): ProjectCreateInput {
  const description =
    values.description.trim().length === 0 ? null : values.description;

  return {
    name: values.name.trim(),
    description,
    color_id: colorId,
    icon,
  };
}

export function insertProjectSorted(
  projects: readonly ProjectResponse[],
  created: ProjectResponse,
): ProjectResponse[] {
  const next = projects.filter((project) => project.id !== created.id);
  next.push(created);
  next.sort((left, right) => {
    const leftArchived = left.archived_at === null ? 0 : 1;
    const rightArchived = right.archived_at === null ? 0 : 1;

    if (leftArchived !== rightArchived) {
      return leftArchived - rightArchived;
    }

    const byName = left.name
      .toLowerCase()
      .localeCompare(right.name.toLowerCase(), "ru");

    return byName !== 0 ? byName : left.id - right.id;
  });

  return next;
}

export type ProjectCreateErrorResult =
  | { field: "name"; message: string }
  | { field: null; message: string };

const NETWORK_COPY =
  "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.";
const VALIDATION_COPY =
  "Проверьте название, описание и цвет проекта и попробуйте ещё раз.";
const RATE_LIMITED_COPY = "Слишком много запросов. Попробуйте позже.";
const SERVICE_UNAVAILABLE_COPY =
  "Сервис временно недоступен. Попробуйте ещё раз.";
const GENERIC_COPY = "Не удалось создать проект. Попробуйте ещё раз.";
const DUPLICATE_NAME_COPY = "Проект с таким названием уже есть";

export function describeProjectCreateError(
  error: unknown,
): ProjectCreateErrorResult {
  if (error instanceof ApiError && error.status === 409) {
    return { field: "name", message: DUPLICATE_NAME_COPY };
  }

  if (error instanceof ApiNetworkError) {
    return { field: null, message: NETWORK_COPY };
  }

  if (error instanceof ApiError) {
    if (error.status === 400 || error.status === 422) {
      return { field: null, message: VALIDATION_COPY };
    }

    if (error.status === 429) {
      return { field: null, message: RATE_LIMITED_COPY };
    }

    if (error.status >= 500) {
      return { field: null, message: SERVICE_UNAVAILABLE_COPY };
    }
  }

  return { field: null, message: GENERIC_COPY };
}
