import type { FieldErrors, Resolver } from "react-hook-form";
import { z } from "zod";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";
import {
  getColorPickerState,
  pickInitialColorId,
} from "~/lib/colors/color-picker";
import type { ColorPickerState } from "~/lib/colors/color-picker";
import type { ColorResponse } from "~/lib/colors/types";

import type { LabelResponse } from "./types";

export const LABEL_NAME_MAX_LENGTH = 60;

export interface LabelCreateFormValues {
  name: string;
}

export const labelCreateSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Введите название метки")
    .max(
      LABEL_NAME_MAX_LENGTH,
      "Название не должно превышать 60 символов",
    ),
});

export const labelCreateResolver: Resolver<LabelCreateFormValues> = async (
  values,
) => {
  const result = labelCreateSchema.safeParse(values);

  if (result.success) {
    return { values: result.data, errors: {} };
  }

  const issue = result.error.issues[0];
  const errors: FieldErrors<LabelCreateFormValues> = {
    name: {
      type: issue?.code ?? "validation",
      message: issue?.message ?? "Введите название метки",
    },
  };

  return { values: {}, errors };
};

export type LabelCreateColorState = ColorPickerState;
export const getLabelCreateColorState = getColorPickerState;
export { pickInitialColorId };

export function insertLabelSorted(
  labels: readonly LabelResponse[],
  created: LabelResponse,
): LabelResponse[] {
  const next = labels.filter((label) => label.id !== created.id);
  next.push(created);
  next.sort((left, right) => {
    const byName = left.name
      .toLowerCase()
      .localeCompare(right.name.toLowerCase(), "ru");

    return byName !== 0 ? byName : left.id - right.id;
  });

  return next;
}

export function isLabelCreateSubmittable({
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

export type LabelCreateStep = "form" | "color";

export interface LabelCreateStepState {
  step: LabelCreateStep;
  selectedColorId: number | null;
  draftColorId: number | null;
}

export const initialLabelCreateStepState: LabelCreateStepState = {
  step: "form",
  selectedColorId: null,
  draftColorId: null,
};

export type LabelCreateStepAction =
  | { type: "sync-colors"; colors: readonly ColorResponse[] }
  | { type: "open-color"; colorId: number | null }
  | { type: "select-color"; colorId: number }
  | { type: "cancel-color" }
  | { type: "apply-color" }
  | { type: "reset" };

export function reduceLabelCreateState(
  state: LabelCreateStepState,
  action: LabelCreateStepAction,
): LabelCreateStepState {
  switch (action.type) {
    case "sync-colors": {
      const selectedColorId = pickInitialColorId(
        action.colors,
        state.selectedColorId,
      );
      const draftColorId =
        state.step === "color"
          ? pickInitialColorId(action.colors, state.draftColorId)
          : state.draftColorId;

      return { ...state, selectedColorId, draftColorId };
    }
    case "open-color":
      return {
        ...state,
        step: "color",
        draftColorId: action.colorId,
      };
    case "select-color":
      return { ...state, draftColorId: action.colorId };
    case "cancel-color":
      return { ...state, step: "form", draftColorId: null };
    case "apply-color":
      return {
        ...state,
        step: "form",
        selectedColorId: state.draftColorId ?? state.selectedColorId,
        draftColorId: null,
      };
    case "reset":
      return initialLabelCreateStepState;
  }
}

export function getLabelCreateTitle(step: LabelCreateStep): string {
  return step === "color" ? "Выбор цвета метки" : "Создание метки";
}

export type LabelCreateErrorResult =
  | { field: "name"; message: string }
  | { field: null; message: string };

const NETWORK_COPY =
  "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.";
const VALIDATION_COPY =
  "Проверьте название и цвет метки и попробуйте ещё раз.";
const RATE_LIMITED_COPY = "Слишком много запросов. Попробуйте позже.";
const SERVICE_UNAVAILABLE_COPY =
  "Сервис временно недоступен. Попробуйте ещё раз.";
const GENERIC_COPY = "Не удалось создать метку. Попробуйте ещё раз.";
const DUPLICATE_NAME_COPY = "Метка с таким названием уже есть";

export function describeLabelCreateError(
  error: unknown,
): LabelCreateErrorResult {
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
