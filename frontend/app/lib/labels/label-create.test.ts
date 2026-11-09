import { describe, expect, it } from "vitest";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";
import type { ColorResponse } from "~/lib/colors/types";

import {
  describeLabelCreateError,
  getLabelCreateColorState,
  getLabelCreateTitle,
  initialLabelCreateStepState,
  insertLabelSorted,
  isLabelCreateSubmittable,
  LABEL_NAME_MAX_LENGTH,
  labelCreateResolver,
  labelCreateSchema,
  pickInitialColorId,
  reduceLabelCreateState,
} from "./label-create";
import type { LabelResponse } from "./types";

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};
const BLUE: ColorResponse = {
  id: 1,
  slug: "blue",
  name: "Синий",
  hex: "#2563EB",
};

function label(overrides: Partial<LabelResponse> = {}): LabelResponse {
  return {
    id: 3,
    name: "Срочно",
    color: RED,
    created_at: "2026-11-09T09:00:00Z",
    updated_at: "2026-11-09T09:00:00Z",
    ...overrides,
  };
}

describe("labelCreateSchema", () => {
  it("trims the name and accepts 1..60 characters", () => {
    expect(labelCreateSchema.parse({ name: "  Срочно  " })).toEqual({
      name: "Срочно",
    });
    expect(
      labelCreateSchema.safeParse({ name: "x".repeat(LABEL_NAME_MAX_LENGTH) })
        .success,
    ).toBe(true);
  });

  it("rejects empty, whitespace-only and too-long names", () => {
    expect(labelCreateSchema.safeParse({ name: "" }).success).toBe(false);
    expect(labelCreateSchema.safeParse({ name: "   " }).success).toBe(false);
    expect(
      labelCreateSchema.safeParse({ name: "x".repeat(LABEL_NAME_MAX_LENGTH + 1) })
        .success,
    ).toBe(false);
  });

  it("maps the validation message to the name field", async () => {
    const result = await labelCreateResolver(
      { name: "   " },
      undefined,
      {} as never,
    );

    expect(result.values).toEqual({});
    expect(result.errors.name?.message).toBe("Введите название метки");
  });

  it("returns the trimmed values from the resolver", async () => {
    const result = await labelCreateResolver(
      { name: "  Срочно " },
      undefined,
      {} as never,
    );

    expect(result.errors).toEqual({});
    expect(result.values).toEqual({ name: "Срочно" });
  });
});

describe("getLabelCreateColorState", () => {
  it("reports loading until the first palette response", () => {
    expect(
      getLabelCreateColorState({
        isPending: true,
        isError: false,
        hasData: false,
        count: 0,
      }),
    ).toBe("loading");
  });

  it("reports error only without cached data", () => {
    expect(
      getLabelCreateColorState({
        isPending: false,
        isError: true,
        hasData: false,
        count: 0,
      }),
    ).toBe("error");
    expect(
      getLabelCreateColorState({
        isPending: false,
        isError: true,
        hasData: true,
        count: 2,
      }),
    ).toBe("ready");
  });

  it("reports empty and ready states", () => {
    expect(
      getLabelCreateColorState({
        isPending: false,
        isError: false,
        hasData: true,
        count: 0,
      }),
    ).toBe("empty");
    expect(
      getLabelCreateColorState({
        isPending: false,
        isError: false,
        hasData: true,
        count: 2,
      }),
    ).toBe("ready");
  });
});

describe("pickInitialColorId", () => {
  it("keeps a still-valid current color", () => {
    expect(pickInitialColorId([RED, BLUE], RED.id)).toBe(RED.id);
  });

  it("falls back to the first color for null or missing ids", () => {
    expect(pickInitialColorId([BLUE, RED], null)).toBe(BLUE.id);
    expect(pickInitialColorId([BLUE, RED], 99)).toBe(BLUE.id);
  });

  it("returns null for an empty palette", () => {
    expect(pickInitialColorId([], null)).toBeNull();
  });
});

describe("insertLabelSorted", () => {
  it("inserts a label in backend order and does not mutate the input", () => {
    const work = label({ id: 4, name: "Работа" });
    const urgent = label({ id: 3, name: "Срочно" });
    const current = [work];
    const created = label({ id: 5, name: "Альфа" });

    const next = insertLabelSorted(current, created);

    expect(next.map((item) => item.name)).toEqual(["Альфа", "Работа"]);
    expect(current).toEqual([work]);
  });

  it("replaces an existing label with the same id", () => {
    const current = [label({ id: 3, name: "Срочно" })];

    const next = insertLabelSorted(
      current,
      label({ id: 3, name: "Очень срочно" }),
    );

    expect(next).toHaveLength(1);
    expect(next[0].name).toBe("Очень срочно");
  });

  it("uses id as a tie-breaker for equal names", () => {
    const next = insertLabelSorted(
      [label({ id: 8, name: "Работа" })],
      label({ id: 2, name: "работа" }),
    );

    expect(next.map((item) => item.id)).toEqual([2, 8]);
  });
});

describe("isLabelCreateSubmittable", () => {
  it("requires a non-empty name, a color and no pending mutation", () => {
    expect(
      isLabelCreateSubmittable({ name: "  ", hasColor: true, isPending: false }),
    ).toBe(false);
    expect(
      isLabelCreateSubmittable({ name: "Срочно", hasColor: false, isPending: false }),
    ).toBe(false);
    expect(
      isLabelCreateSubmittable({ name: "Срочно", hasColor: true, isPending: true }),
    ).toBe(false);
    expect(
      isLabelCreateSubmittable({ name: " Срочно ", hasColor: true, isPending: false }),
    ).toBe(true);
  });
});

describe("reduceLabelCreateState", () => {
  it("starts on the form step with no colors", () => {
    expect(initialLabelCreateStepState).toEqual({
      step: "form",
      selectedColorId: null,
      draftColorId: null,
    });
  });

  it("syncs the first active color", () => {
    const next = reduceLabelCreateState(initialLabelCreateStepState, {
      type: "sync-colors",
      colors: [BLUE, RED],
    });

    expect(next.selectedColorId).toBe(BLUE.id);
  });

  it("opens the color step with the passed selected color", () => {
    const next = reduceLabelCreateState(
      { step: "form", selectedColorId: RED.id, draftColorId: null },
      { type: "open-color", colorId: RED.id },
    );

    expect(next).toEqual({
      step: "color",
      selectedColorId: RED.id,
      draftColorId: RED.id,
    });
  });

  it("selects a draft color without touching the selected color", () => {
    const next = reduceLabelCreateState(
      { step: "color", selectedColorId: RED.id, draftColorId: RED.id },
      { type: "select-color", colorId: BLUE.id },
    );

    expect(next.selectedColorId).toBe(RED.id);
    expect(next.draftColorId).toBe(BLUE.id);
  });

  it("discards the draft on cancel", () => {
    const next = reduceLabelCreateState(
      { step: "color", selectedColorId: RED.id, draftColorId: BLUE.id },
      { type: "cancel-color" },
    );

    expect(next).toEqual({
      step: "form",
      selectedColorId: RED.id,
      draftColorId: null,
    });
  });

  it("commits the draft on apply", () => {
    const next = reduceLabelCreateState(
      { step: "color", selectedColorId: RED.id, draftColorId: BLUE.id },
      { type: "apply-color" },
    );

    expect(next).toEqual({
      step: "form",
      selectedColorId: BLUE.id,
      draftColorId: null,
    });
  });

  it("keeps the selected color when applying without a draft", () => {
    const next = reduceLabelCreateState(
      { step: "color", selectedColorId: RED.id, draftColorId: null },
      { type: "apply-color" },
    );

    expect(next.selectedColorId).toBe(RED.id);
    expect(next.step).toBe("form");
  });

  it("resets all step state", () => {
    expect(
      reduceLabelCreateState(
        { step: "color", selectedColorId: RED.id, draftColorId: BLUE.id },
        { type: "reset" },
      ),
    ).toEqual(initialLabelCreateStepState);
  });

  it("replaces a missing draft when the palette changes", () => {
    const next = reduceLabelCreateState(
      { step: "color", selectedColorId: RED.id, draftColorId: 99 },
      { type: "sync-colors", colors: [BLUE] },
    );

    expect(next.selectedColorId).toBe(BLUE.id);
    expect(next.draftColorId).toBe(BLUE.id);
  });
});

describe("getLabelCreateTitle", () => {
  it("returns the Figma titles", () => {
    expect(getLabelCreateTitle("form")).toBe("Создание метки");
    expect(getLabelCreateTitle("color")).toBe("Выбор цвета метки");
  });
});

describe("describeLabelCreateError", () => {
  it("maps 409 to the name field", () => {
    expect(
      describeLabelCreateError(
        new ApiError("Conflict", {
          status: 409,
          code: "conflict",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: "name",
      message: "Метка с таким названием уже есть",
    });
  });

  it("maps network, validation, rate-limit and server errors", () => {
    expect(
      describeLabelCreateError(new ApiNetworkError("Network")),
    ).toEqual({
      field: null,
      message: "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    });
    expect(
      describeLabelCreateError(
        new ApiError("Bad request", {
          status: 400,
          code: "bad_request",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message: "Проверьте название и цвет метки и попробуйте ещё раз.",
    });
    expect(
      describeLabelCreateError(
        new ApiError("Too many", {
          status: 429,
          code: "rate_limited",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message: "Слишком много запросов. Попробуйте позже.",
    });
    expect(
      describeLabelCreateError(
        new ApiError("Server", {
          status: 500,
          code: "internal_error",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message: "Сервис временно недоступен. Попробуйте ещё раз.",
    });
  });

  it("falls back to the generic copy", () => {
    expect(describeLabelCreateError(new Error("boom"))).toEqual({
      field: null,
      message: "Не удалось создать метку. Попробуйте ещё раз.",
    });
  });
});
