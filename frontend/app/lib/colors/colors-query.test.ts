import { describe, expect, it, vi } from "vitest";

import { fetchColorPalette } from "./colors-api";
import { COLORS_QUERY_KEY, colorsQueryOptions } from "./colors-query";

vi.mock("./colors-api", () => ({ fetchColorPalette: vi.fn() }));

describe("colorsQueryOptions", () => {
  it("uses the shared colors key and fetcher", async () => {
    const colors = [{ id: 1 }];
    vi.mocked(fetchColorPalette).mockResolvedValue(colors as never);
    const signal = new AbortController().signal;
    const queryFn = colorsQueryOptions.queryFn;

    expect(COLORS_QUERY_KEY).toEqual(["colors"]);
    expect(colorsQueryOptions.queryKey).toEqual(COLORS_QUERY_KEY);

    if (!queryFn) throw new Error("queryFn is missing");

    await expect(queryFn({ signal } as never)).resolves.toBe(colors);
    expect(fetchColorPalette).toHaveBeenCalledWith(signal);
  });
});
