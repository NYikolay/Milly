import { apiRequest } from "~/lib/api/client";

import type { ColorPaletteResponse, ColorResponse } from "./types";

export async function fetchColorPalette(
  signal?: AbortSignal,
): Promise<ColorResponse[]> {
  const response = await apiRequest<ColorPaletteResponse>("/color-palette", {
    signal,
  });

  return response.items;
}
