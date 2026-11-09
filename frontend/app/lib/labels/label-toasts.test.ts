import { beforeEach, describe, expect, it, vi } from "vitest";

import { showLabelCreatedToast } from "./label-toasts";

const sonner = vi.hoisted(() => ({
  success: vi.fn(),
}));

vi.mock("sonner", () => ({ toast: sonner }));

beforeEach(() => sonner.success.mockClear());

describe("label toasts", () => {
  it("shows a success toast after creating a label", () => {
    showLabelCreatedToast();

    expect(sonner.success).toHaveBeenCalledWith("Метка создана");
  });
});
