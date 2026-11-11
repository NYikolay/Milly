import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import {
  buildProjectCreateInput,
  type ProjectCreateFormValues,
} from "./project-create";
import type { ProjectUpdateInput } from "./types";

export type ProjectUpdateErrorResult =
  | { field: "name"; message: string }
  | { field: null; message: string };

export function buildProjectUpdateInput(
  values: ProjectCreateFormValues,
  colorId: number,
  icon: string,
): ProjectUpdateInput {
  return buildProjectCreateInput(values, colorId, icon);
}

const NETWORK_COPY =
  "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.";
const VALIDATION_COPY =
  "Проверьте название, описание и цвет проекта и попробуйте ещё раз.";
const RATE_LIMITED_COPY = "Слишком много запросов. Попробуйте позже.";
const SERVICE_UNAVAILABLE_COPY =
  "Сервис временно недоступен. Попробуйте ещё раз.";
const GENERIC_COPY = "Не удалось изменить проект. Попробуйте ещё раз.";
const DUPLICATE_NAME_COPY = "Проект с таким названием уже есть";
const NOT_FOUND_COPY = "Проект не найден";

export function describeProjectUpdateError(
  error: unknown,
): ProjectUpdateErrorResult {
  if (error instanceof ApiError && error.status === 409) {
    return { field: "name", message: DUPLICATE_NAME_COPY };
  }

  if (error instanceof ApiError && error.status === 404) {
    return { field: null, message: NOT_FOUND_COPY };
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
