import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "~/lib/api/client";
import { fetchColorPalette } from "./colors-api";

vi.mock("~/lib/api/client", () => ({ apiRequest: vi.fn() }));

const apiRequestMock = vi.mocked(apiRequest);

beforeEach(() => apiRequestMock.mockReset());

describe("fetchColorPalette", () => {
  it("returns palette items from GET /color-palette", async () => {
    const colors = [
      { id: 1, slug: "blue", name: "Синий", hex: "#2563EB" },
      { id: 2, slug: "red", name: "Красный", hex: "#DC2626" },
    ];
    apiRequestMock.mockResolvedValue({ items: colors });

    await expect(fetchColorPalette()).resolves.toEqual(colors);
    expect(apiRequestMock).toHaveBeenCalledWith("/color-palette", {
      signal: undefined,
    });
  });

  it("passes the abort signal", async () => {
    apiRequestMock.mockResolvedValue({ items: [] });
    const signal = new AbortController().signal;

    await fetchColorPalette(signal);

    expect(apiRequestMock).toHaveBeenCalledWith("/color-palette", { signal });
  });
});
