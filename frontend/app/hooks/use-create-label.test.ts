import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { createLabel } from "~/lib/labels/labels-api";
import { showLabelCreatedToast } from "~/lib/labels/label-toasts";
import type { LabelResponse } from "~/lib/labels/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createCreateLabelMutationOptions } from "./use-create-label";

vi.mock("~/lib/labels/labels-api", () => ({ createLabel: vi.fn() }));
vi.mock("~/lib/labels/label-toasts", () => ({
  showLabelCreatedToast: vi.fn(),
}));

const createLabelMock = vi.mocked(createLabel);
const toastMock = vi.mocked(showLabelCreatedToast);

function label(overrides: Partial<LabelResponse> = {}): LabelResponse {
  return {
    id: 7,
    name: "Срочно",
    color: { id: 4, slug: "red", name: "Красный", hex: "#DC2626" },
    created_at: "2026-11-09T09:00:00Z",
    updated_at: "2026-11-09T09:00:00Z",
    ...overrides,
  };
}

let queryClient: QueryClient;
let haptics: TelegramHaptics;

beforeEach(() => {
  queryClient = new QueryClient();
  haptics = { impact: vi.fn(), notification: vi.fn(), selection: vi.fn() };
  createLabelMock.mockReset();
  toastMock.mockReset();
});

describe("createCreateLabelMutationOptions", () => {
  it("posts name and color_id", async () => {
    createLabelMock.mockResolvedValue(label());
    const options = createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    await options.mutationFn({ name: "Срочно", color_id: 4 });

    expect(createLabelMock).toHaveBeenCalledWith({
      name: "Срочно",
      color_id: 4,
    });
  });

  it("inserts the created label into the cached list and reports success", () => {
    const work = label({ id: 4, name: "Работа" });
    const created = label({ id: 5, name: "Альфа" });
    const onCreated = vi.fn();
    queryClient.setQueryData(["labels"], [work]);
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError: vi.fn(),
    });

    options.onSuccess(created);

    expect(queryClient.getQueryData(["labels"])).toEqual([created, work]);
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["labels"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(toastMock).toHaveBeenCalledTimes(1);
    expect(onCreated).toHaveBeenCalledWith(created);
  });

  it("leaves an absent labels cache absent and still invalidates it", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(label());

    expect(queryClient.getQueryData(["labels"])).toBeUndefined();
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["labels"],
    });
  });

  it("does not change the task detail cache", () => {
    const taskKey = ["tasks", "detail", 42] as const;
    const task = { id: 42, labels: [] };
    queryClient.setQueryData(taskKey, task);
    const options = createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(label());

    expect(queryClient.getQueryData(taskKey)).toEqual(task);
  });

  it("reports an error without touching the labels cache", () => {
    const onError = vi.fn();
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    queryClient.setQueryData(["labels"], [label({ id: 3, name: "Работа" })]);
    const options = createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError,
    });
    const error = new ApiError("Conflict", {
      status: 409,
      code: "conflict",
      requestId: "test",
    });

    options.onError(error);

    expect(haptics.notification).toHaveBeenCalledWith("error");
    expect(onError).toHaveBeenCalledWith(error);
    expect(toastMock).not.toHaveBeenCalled();
    expect(invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(["labels"])).toEqual([
      label({ id: 3, name: "Работа" }),
    ]);
  });
});
