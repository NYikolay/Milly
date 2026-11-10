import { describe, expect, it } from "vitest";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import {
  buildProjectCreateInput,
  describeProjectCreateError,
  insertProjectSorted,
  isProjectCreateSubmittable,
  PROJECT_DESCRIPTION_MAX_LENGTH,
  PROJECT_NAME_MAX_LENGTH,
  projectCreateResolver,
  projectCreateSchema,
} from "./project-create";
import type { ProjectResponse } from "./types";

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "Работа",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#2563EB" },
    progress: { total: 0, completed: 0, remaining: 0 },
    archived_at: null,
    created_at: "2026-11-10T10:00:00.000Z",
    updated_at: "2026-11-10T10:00:00.000Z",
    ...overrides,
  };
}

describe("projectCreateSchema", () => {
  it("trims the name and accepts 1..120 characters", () => {
    expect(projectCreateSchema.parse({ name: "  Работа  ", description: "" })).toEqual({
      name: "Работа",
      description: "",
    });
    expect(
      projectCreateSchema.safeParse({
        name: "x".repeat(PROJECT_NAME_MAX_LENGTH),
        description: "",
      }).success,
    ).toBe(true);
  });

  it("rejects empty, whitespace-only and too-long names", () => {
    expect(projectCreateSchema.safeParse({ name: "", description: "" }).success).toBe(false);
    expect(projectCreateSchema.safeParse({ name: "   ", description: "" }).success).toBe(false);
    expect(
      projectCreateSchema.safeParse({
        name: "x".repeat(PROJECT_NAME_MAX_LENGTH + 1),
        description: "",
      }).success,
    ).toBe(false);
  });

  it("accepts a 5000-character description and rejects a longer one", () => {
    expect(
      projectCreateSchema.safeParse({
        name: "Работа",
        description: "x".repeat(PROJECT_DESCRIPTION_MAX_LENGTH),
      }).success,
    ).toBe(true);
    expect(
      projectCreateSchema.safeParse({
        name: "Работа",
        description: "x".repeat(PROJECT_DESCRIPTION_MAX_LENGTH + 1),
      }).success,
    ).toBe(false);
  });

  it("maps a name issue to the name field", async () => {
    const result = await projectCreateResolver(
      { name: "   ", description: "" },
      undefined,
      {} as never,
    );

    expect(result.values).toEqual({});
    expect(result.errors.name?.message).toBe("Введите название проекта");
  });

  it("maps a description issue to the description field", async () => {
    const result = await projectCreateResolver(
      { name: "Работа", description: "x".repeat(5001) },
      undefined,
      {} as never,
    );

    expect(result.values).toEqual({});
    expect(result.errors.description?.message).toBe(
      "Описание не должно превышать 5000 символов",
    );
  });

  it("returns trimmed name and untouched description", async () => {
    const result = await projectCreateResolver(
      { name: "  Работа ", description: "  Рабочие задачи  " },
      undefined,
      {} as never,
    );

    expect(result.errors).toEqual({});
    expect(result.values).toEqual({
      name: "Работа",
      description: "  Рабочие задачи  ",
    });
  });
});

describe("isProjectCreateSubmittable", () => {
  it("requires a non-empty name, a color and no pending mutation", () => {
    expect(
      isProjectCreateSubmittable({ name: "  ", hasColor: true, isPending: false }),
    ).toBe(false);
    expect(
      isProjectCreateSubmittable({ name: "Работа", hasColor: false, isPending: false }),
    ).toBe(false);
    expect(
      isProjectCreateSubmittable({ name: "Работа", hasColor: true, isPending: true }),
    ).toBe(false);
    expect(
      isProjectCreateSubmittable({ name: " Работа ", hasColor: true, isPending: false }),
    ).toBe(true);
  });
});

describe("buildProjectCreateInput", () => {
  it("trims the name, converts a blank description to null and keeps selected color/icon", () => {
    expect(
      buildProjectCreateInput(
        { name: "  Работа  ", description: "   " },
        4,
        "briefcase",
      ),
    ).toEqual({
      name: "Работа",
      description: null,
      color_id: 4,
      icon: "briefcase",
    });
  });

  it("preserves a non-empty description", () => {
    expect(
      buildProjectCreateInput(
        { name: "Работа", description: "  Рабочие задачи  " },
        4,
        "book",
      ).description,
    ).toBe("  Рабочие задачи  ");
  });
});

describe("insertProjectSorted", () => {
  it("keeps active projects before archived and sorts by lower(name), then id", () => {
    const archived = project({
      id: 1,
      name: "Архив",
      archived_at: "2026-11-09T10:00:00.000Z",
    });
    const work = project({ id: 5, name: "Работа" });
    const created = project({ id: 7, name: "Альфа" });

    const next = insertProjectSorted([archived, work], created);

    expect(next.map((item) => item.name)).toEqual(["Альфа", "Работа", "Архив"]);
  });

  it("uses id as a tie-breaker for equal names", () => {
    const next = insertProjectSorted(
      [project({ id: 8, name: "работа" })],
      project({ id: 2, name: "Работа" }),
    );

    expect(next.map((item) => item.id)).toEqual([2, 8]);
  });

  it("replaces an existing project with the same id and does not mutate the input", () => {
    const current = [project({ id: 10, name: "Старое" })];

    const next = insertProjectSorted(current, project({ id: 10, name: "Новое" }));

    expect(next).toHaveLength(1);
    expect(next[0].name).toBe("Новое");
    expect(current[0].name).toBe("Старое");
  });
});

describe("describeProjectCreateError", () => {
  it("maps 409 to the name field", () => {
    expect(
      describeProjectCreateError(
        new ApiError("Conflict", {
          status: 409,
          code: "conflict",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: "name",
      message: "Проект с таким названием уже есть",
    });
  });

  it("maps network, validation, rate-limit and server errors", () => {
    expect(describeProjectCreateError(new ApiNetworkError("Network"))).toEqual({
      field: null,
      message: "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    });
    expect(
      describeProjectCreateError(
        new ApiError("Bad request", {
          status: 400,
          code: "bad_request",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message: "Проверьте название, описание и цвет проекта и попробуйте ещё раз.",
    });
    expect(
      describeProjectCreateError(
        new ApiError("Unprocessable", {
          status: 422,
          code: "validation_error",
          requestId: "test",
        }),
      ),
    ).toEqual({
      field: null,
      message: "Проверьте название, описание и цвет проекта и попробуйте ещё раз.",
    });
    expect(
      describeProjectCreateError(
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
      describeProjectCreateError(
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
    expect(describeProjectCreateError(new Error("boom"))).toEqual({
      field: null,
      message: "Не удалось создать проект. Попробуйте ещё раз.",
    });
  });
});
