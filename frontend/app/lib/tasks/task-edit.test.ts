import { describe, expect, it } from "vitest";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import {
  buildTaskEditInput,
  describeTaskEditError,
  isTaskEditSubmittable,
  taskEditSchema,
} from "./task-edit";

describe("taskEditSchema", () => {
  it("trims the title and rejects an empty title", () => {
    expect(
      taskEditSchema.safeParse({ title: "  Отчёт  ", description: "" }).success,
    ).toBe(true);
    expect(
      taskEditSchema.safeParse({ title: "   ", description: "" }).success,
    ).toBe(false);
  });

  it("rejects title over 120 and description over 5000", () => {
    expect(
      taskEditSchema.safeParse({
        title: "a".repeat(121),
        description: "",
      }).success,
    ).toBe(false);
    expect(
      taskEditSchema.safeParse({
        title: "Задача",
        description: "a".repeat(5001),
      }).success,
    ).toBe(false);
  });
});

describe("buildTaskEditInput", () => {
  it("trims the title and converts a blank description to null", () => {
    expect(
      buildTaskEditInput({ title: "  Отчёт  ", description: "   " }),
    ).toEqual({ title: "Отчёт", description: null });
  });

  it("keeps a non-empty description and sends both fields", () => {
    expect(
      buildTaskEditInput({ title: "Отчёт", description: "Текст" }),
    ).toEqual({ title: "Отчёт", description: "Текст" });
  });
});

describe("isTaskEditSubmittable", () => {
  it("requires a non-empty title and no pending request", () => {
    expect(isTaskEditSubmittable({ title: "Задача", isPending: false })).toBe(
      true,
    );
    expect(isTaskEditSubmittable({ title: "   ", isPending: false })).toBe(
      false,
    );
    expect(isTaskEditSubmittable({ title: "Задача", isPending: true })).toBe(
      false,
    );
  });
});

describe("describeTaskEditError", () => {
  it("maps statuses and network failures to product copy", () => {
    expect(
      describeTaskEditError(
        new ApiError("Not found", {
          status: 404,
          code: "not_found",
          requestId: "test",
        }),
      ),
    ).toBe("Задача не найдена");
    expect(
      describeTaskEditError(
        new ApiError("Bad request", {
          status: 400,
          code: "bad_request",
          requestId: "test",
        }),
      ),
    ).toBe("Проверьте название и описание задачи и попробуйте ещё раз.");
    expect(
      describeTaskEditError(
        new ApiError("Too many requests", {
          status: 429,
          code: "rate_limited",
          requestId: "test",
        }),
      ),
    ).toBe("Слишком много запросов. Попробуйте позже.");
    expect(
      describeTaskEditError(
        new ApiError("Server error", {
          status: 503,
          code: "unavailable",
          requestId: "test",
        }),
      ),
    ).toBe("Сервис временно недоступен. Попробуйте ещё раз.");
    expect(describeTaskEditError(new ApiNetworkError("network"))).toBe(
      "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    );
    expect(describeTaskEditError(new Error("boom"))).toBe(
      "Не удалось сохранить изменения. Попробуйте ещё раз.",
    );
  });
});
