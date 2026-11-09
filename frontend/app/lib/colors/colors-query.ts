import { queryOptions } from "@tanstack/react-query";

import { fetchColorPalette } from "./colors-api";

export const COLORS_QUERY_KEY = ["colors"] as const;

export const colorsQueryOptions = queryOptions({
  queryKey: COLORS_QUERY_KEY,
  queryFn: ({ signal }) => fetchColorPalette(signal),
});
