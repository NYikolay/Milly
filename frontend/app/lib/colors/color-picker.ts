import type { ColorResponse } from "./types";

export type ColorPickerState = "loading" | "error" | "empty" | "ready";

export function getColorPickerState({
  isPending,
  isError,
  hasData,
  count,
}: {
  isPending: boolean;
  isError: boolean;
  hasData: boolean;
  count: number;
}): ColorPickerState {
  if (isPending && !hasData) return "loading";
  if (isError && !hasData) return "error";
  if (count === 0) return "empty";
  return "ready";
}

export function pickInitialColorId(
  colors: readonly ColorResponse[],
  currentId: number | null,
): number | null {
  if (currentId !== null && colors.some((color) => color.id === currentId)) {
    return currentId;
  }

  return colors[0]?.id ?? null;
}
