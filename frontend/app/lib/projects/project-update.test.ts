import { describe, expect, it } from "vitest";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import {
  buildProjectUpdateInput,
  describeProjectUpdateError,
} from "./project-update";

describe("buildProjectUpdateInput", () => {
  it("builds the update input with all four fields", () => {
    expect(
      buildProjectUpdateInput(
        { name: "  Работа  ", description: "   " },
        2,
        "book",
      ),
    ).toEqual({
      name: "Работа",
      description: null,
      color_id: 2,
      icon: "book",
    });
  });
});

describe("describeProjectUpdateError", () => {
  it("maps duplicate names to the name field", () => {
    expect(
      describeProjectUpdateError(
        new ApiError("Conflict", {
          status: 409,
          code: "conflict",
          requestId: "test",
        }),
      ),
    ).toEqual({ field: "name", message: "Проект с таким названием уже есть" });
  });

  it("maps missing projects and generic failures", () => {
    expect(
      describeProjectUpdateError(
        new ApiError("Not found", {
          status: 404,
          code: "not_found",
          requestId: "test",
        }),
      ),
    ).toEqual({ field: null, message: "Проект не найден" });
    expect(describeProjectUpdateError(new Error("boom"))).toEqual({
      field: null,
      message: "Не удалось изменить проект. Попробуйте ещё раз.",
    });
  });

  it("maps network, validation, rate-limit and server errors", () => {
    expect(describeProjectUpdateError(new ApiNetworkError("Network"))).toEqual({
      field: null,
      message: "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    });
    expect(
      describeProjectUpdateError(
        new ApiError("Bad request", {
          status: 400,
          code: "bad_request",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message:
        "Проверьте название, описание и цвет проекта и попробуйте ещё раз.",
    });
    expect(
      describeProjectUpdateError(
        new ApiError("Unprocessable", {
          status: 422,
          code: "validation_error",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message:
        "Проверьте название, описание и цвет проекта и попробуйте ещё раз.",
    });
    expect(
      describeProjectUpdateError(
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
      describeProjectUpdateError(
        new ApiError("Server", {
          status: 503,
          code: "service_unavailable",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message: "Сервис временно недоступен. Попробуйте ещё раз.",
    });
  });
});
