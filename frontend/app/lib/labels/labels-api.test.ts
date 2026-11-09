import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "~/lib/api/client";
import { createLabel, fetchLabels } from "./labels-api";

vi.mock("~/lib/api/client", () => ({ apiRequest: vi.fn() }));

const apiRequestMock = vi.mocked(apiRequest);

beforeEach(() => apiRequestMock.mockReset());

describe("fetchLabels", () => {
  it("returns label items from GET /labels", async () => {
    const label = {
      id: 3,
      name: "Личное",
      color: { id: 4, slug: "green", name: "Зелёный", hex: "#16A34A" },
      created_at: "2026-11-05T09:00:00Z",
      updated_at: "2026-11-05T09:00:00Z",
    };
    apiRequestMock.mockResolvedValue({ items: [label] });

    await expect(fetchLabels()).resolves.toEqual([label]);
    expect(apiRequestMock).toHaveBeenCalledWith("/labels", {
      signal: undefined,
    });
  });
});

describe("createLabel", () => {
  it("posts name and color_id and returns the created label", async () => {
    const created = {
      id: 7,
      name: "Срочно",
      color: { id: 4, slug: "red", name: "Красный", hex: "#DC2626" },
      created_at: "2026-11-09T09:00:00Z",
      updated_at: "2026-11-09T09:00:00Z",
    };
    apiRequestMock.mockResolvedValue(created);

    await expect(
      createLabel({ name: "Срочно", color_id: 4 }),
    ).resolves.toEqual(created);
    expect(apiRequestMock).toHaveBeenCalledWith("/labels", {
      method: "POST",
      body: { name: "Срочно", color_id: 4 },
      signal: undefined,
    });
  });
});
