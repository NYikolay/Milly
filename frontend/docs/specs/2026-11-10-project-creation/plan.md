# Создание проекта — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:test-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реализовать создание проекта на новом маршруте `/tasks/projects/new` по фреймам Figma `54:12028` и `54:11550`: предпросмотр, название, описание, выбор цвета из backend, выбор иконки, `POST /projects`, обновление кэша проектов и возврат на список.

**Architecture:** Кнопка «Создать проект» на `/tasks/projects` ведёт на отдельный route-модуль `route("tasks/projects/new", "routes/task-project-create.tsx")` внутри `_app`. Route владеет формой, состоянием выбранных цвета/иконки, палитрой `["colors"]` и мутацией `useCreateProject`. Презентационные компоненты — `ProjectCreateView`, `ProjectCreateForm`, `ProjectColorGrid`, `ProjectIconGrid` — лежат в `app/components/tasks/projects/`. Чистая модель (схема, payload, сортировка кэша, ошибки) — в `app/lib/projects/project-create.ts`; общие состояния палитры вынесены в `app/lib/colors/color-picker.ts` и переиспользуются созданием метки.

**Tech Stack:** React Router 8 Framework Mode, React 19, TypeScript 5.9 strict, Tailwind CSS 4, TanStack React Query 5, react-hook-form 7, zod 4, Vitest 5 (среда `node`, `renderToStaticMarkup`), sonner.

**Spec:** `docs/specs/2026-11-10-project-creation/spec.md`

## Global Constraints

- Только токены `app-*`; light/dark через `data-app-theme`, без `dark:` и хардкода hex. Исключение — inline `color.hex` для предпросмотра/кружков и существующий белый глиф `ProjectIconBadge`.
- SSR включён; `useQuery`/`useMutation` только после `AuthGate`; форма создания не попадает в SSR-разметку, для booting используется `ProjectCreateSkeleton`.
- Новые зависимости не добавляются.
- Все API-запросы — через `apiRequest`; `fetch` в компонентах не используется.
- Формы — `react-hook-form` + `zod`; ручная валидация не дублируется.
- Палитра: существующий `GET /color-palette`, ключ `["colors"]`, порядок backend.
- Создание: `POST /projects` с `{ name, description, color_id, icon }`; `name` обрезан, пустое описание — `null`, `color_id` и `icon` отправляются всегда.
- После успеха: `["projects"]` и `["projects","overview"]` обновляются вставкой в backend-порядке и инвалидируются; `["tasks"]` и `["task-series"]` не трогаются.
- Название — 1…120 после trim; описание — до 5000; `409` — ошибка поля «Название», не toast.
- Тексты: «Создание проекта», «Название», «Описание», «Создать», «Создаём…», «Загружаем цвета…», «Не удалось загрузить цвета», «Повторить», «Нет доступных цветов», «Введите название проекта», «Название не должно превышать 120 символов», «Описание не должно превышать 5000 символов», «Проект с таким названием уже есть», «Не удалось создать проект. Попробуйте ещё раз.», «Проект создан».
- TypeScript strict, без `any`; типы — через `import type`; алиас `~/*`.
- Файлы — `kebab-case`, компоненты — `PascalCase`; `default export` только у route-модулей.
- Тесты — Vitest, `app/**/*.test.ts`, среда `node`, без jsdom/Testing Library.
- Линтера нет; `npm run lint` не добавлять.
- Ширины 320/412/448 px, light/dark, safe-area и клавиатура не ломаются.

## Review Focus

- Пустое/пробельное название и описание: `name` после trim не пустой, `description` из пробелов уходит как `null`, лимиты 120/5000 не обходятся.
- Палитра loading/error/empty: «Создать» заблокирована, «Повторить» работает, кэшированные цвета не пропадают при фоновом refetch, выбранный цвет падает на первый активный.
- Выбор цвета и иконки: состояние применяется сразу, предпросмотр обновляется, haptic selection, выбранные элементы имеют видимое кольцо/рамку и `aria-checked`.
- `409` показывает ошибку под названием и оставляет экран открытым; `400/422/429/5xx`, сеть и прочие — общая ошибка и error haptic.
- Успех: `replace`-переход на список, toast «Проект создан», проект сразу в обоих кэшах в backend-порядке, `["tasks"]`/`["task-series"]` не инвалидируются.
- Pending: второй submit не уходит, поля/цвета/иконки disabled, уход с экрана не отменяет запрос и не вызывает принудительный переход с размонтированного экрана.

---

### Task 1: Общая модель палитры и чистая модель создания проекта

**Files:**
- Create: `app/lib/colors/color-picker.ts`
- Create: `app/lib/projects/project-create.ts`
- Modify: `app/lib/labels/label-create.ts`
- Modify: `app/lib/projects/types.ts`
- Test: `app/lib/colors/color-picker.test.ts`
- Test: `app/lib/projects/project-create.test.ts`

**Interfaces:**
- Produces:
  - `export type ColorPickerState = "loading" | "error" | "empty" | "ready"`
  - `export function getColorPickerState(input: { isPending: boolean; isError: boolean; hasData: boolean; count: number }): ColorPickerState`
  - `export function pickInitialColorId(colors: readonly ColorResponse[], currentId: number | null): number | null`
  - `export const PROJECT_NAME_MAX_LENGTH = 120`
  - `export const PROJECT_DESCRIPTION_MAX_LENGTH = 5000`
  - `export interface ProjectCreateFormValues { name: string; description: string }`
  - `export const projectCreateSchema: z.ZodType<ProjectCreateFormValues>`
  - `export const projectCreateResolver: Resolver<ProjectCreateFormValues>`
  - `export function isProjectCreateSubmittable(input: { name: string; hasColor: boolean; isPending: boolean }): boolean`
  - `export function buildProjectCreateInput(values: ProjectCreateFormValues, colorId: number, icon: string): ProjectCreateInput`
  - `export function insertProjectSorted(projects: readonly ProjectResponse[], created: ProjectResponse): ProjectResponse[]`
  - `export type ProjectCreateErrorResult = { field: "name"; message: string } | { field: null; message: string }`
  - `export function describeProjectCreateError(error: unknown): ProjectCreateErrorResult`
  - `export interface ProjectCreateInput { name: string; description: string | null; color_id: number; icon: string }` в `app/lib/projects/types.ts`
- Consumes: `zod`, `Resolver`/`FieldErrors` из `react-hook-form`, `ApiError`/`ApiNetworkError`, `ColorResponse`.

- [ ] **Step 1: Написать падающие тесты общей палитры**

`app/lib/colors/color-picker.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import {
  getColorPickerState,
  pickInitialColorId,
} from "./color-picker";
import type { ColorResponse } from "./types";

const BLUE: ColorResponse = {
  id: 1,
  slug: "blue",
  name: "Синий",
  hex: "#2563EB",
};
const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

describe("getColorPickerState", () => {
  it("reports loading until the first palette response", () => {
    expect(
      getColorPickerState({
        isPending: true,
        isError: false,
        hasData: false,
        count: 0,
      }),
    ).toBe("loading");
  });

  it("reports error only without cached data", () => {
    expect(
      getColorPickerState({
        isPending: false,
        isError: true,
        hasData: false,
        count: 0,
      }),
    ).toBe("error");
    expect(
      getColorPickerState({
        isPending: false,
        isError: true,
        hasData: true,
        count: 2,
      }),
    ).toBe("ready");
  });

  it("reports empty and ready states", () => {
    expect(
      getColorPickerState({
        isPending: false,
        isError: false,
        hasData: true,
        count: 0,
      }),
    ).toBe("empty");
    expect(
      getColorPickerState({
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
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/colors/color-picker.test.ts`
Expected: FAIL — модуля `color-picker` нет.

- [ ] **Step 3: Реализовать `app/lib/colors/color-picker.ts`**

```ts
import type { ColorResponse } from "./types";

export type ColorPickerState = "loading" | "error" | "empty" | "ready";

export function getColorPickerState({
  isPending,
  isError,
  hasData,
  count,
}: {
  isPending: boolean;
  isError: boolean;
  hasData: boolean;
  count: number;
}): ColorPickerState {
  if (isPending && !hasData) return "loading";
  if (isError && !hasData) return "error";
  if (count === 0) return "empty";
  return "ready";
}

export function pickInitialColorId(
  colors: readonly ColorResponse[],
  currentId: number | null,
): number | null {
  if (currentId !== null && colors.some((color) => color.id === currentId)) {
    return currentId;
  }

  return colors[0]?.id ?? null;
}
```

- [ ] **Step 4: Перевести `label-create.ts` на общий модуль**

В `app/lib/labels/label-create.ts` удалить локальные определения `LabelCreateColorState`, `getLabelCreateColorState` и `pickInitialColorId`; добавить импорт и ре-экспорт, чтобы существующие импорты и тесты не менялись:

```ts
import {
  getColorPickerState,
  pickInitialColorId,
} from "~/lib/colors/color-picker";
import type { ColorPickerState } from "~/lib/colors/color-picker";

export type LabelCreateColorState = ColorPickerState;
export const getLabelCreateColorState = getColorPickerState;
export { pickInitialColorId };
```

`reduceLabelCreateState` продолжает использовать `pickInitialColorId` из импорта.

- [ ] **Step 5: Написать падающие тесты чистой модели проекта**

`app/lib/projects/project-create.test.ts`:

```ts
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
```

- [ ] **Step 6: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/projects/project-create.test.ts`
Expected: FAIL — модуля `project-create` и `ProjectCreateInput` нет.

- [ ] **Step 7: Реализовать `ProjectCreateInput` в `app/lib/projects/types.ts`**

```ts
export interface ProjectCreateInput {
  name: string;
  description: string | null;
  color_id: number;
  icon: string;
}
```

- [ ] **Step 8: Реализовать `app/lib/projects/project-create.ts`**

```ts
import type { FieldErrors, Resolver } from "react-hook-form";
import { z } from "zod";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";

import type { ProjectCreateInput, ProjectResponse } from "./types";

export const PROJECT_NAME_MAX_LENGTH = 120;
export const PROJECT_DESCRIPTION_MAX_LENGTH = 5000;

export interface ProjectCreateFormValues {
  name: string;
  description: string;
}

export const projectCreateSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Введите название проекта")
    .max(
      PROJECT_NAME_MAX_LENGTH,
      "Название не должно превышать 120 символов",
    ),
  description: z
    .string()
    .max(
      PROJECT_DESCRIPTION_MAX_LENGTH,
      "Описание не должно превышать 5000 символов",
    ),
});

export const projectCreateResolver: Resolver<ProjectCreateFormValues> = async (
  values,
) => {
  const result = projectCreateSchema.safeParse(values);

  if (result.success) {
    return { values: result.data, errors: {} };
  }

  const issue = result.error.issues[0];
  const type = issue?.code ?? "validation";

  if (issue?.path[0] === "description") {
    const errors: FieldErrors<ProjectCreateFormValues> = {
      description: {
        type,
        message: issue?.message ?? "Описание не должно превышать 5000 символов",
      },
    };

    return { values: {}, errors };
  }

  const errors: FieldErrors<ProjectCreateFormValues> = {
    name: {
      type,
      message: issue?.message ?? "Введите название проекта",
    },
  };

  return { values: {}, errors };
};

export function isProjectCreateSubmittable({
  name,
  hasColor,
  isPending,
}: {
  name: string;
  hasColor: boolean;
  isPending: boolean;
}): boolean {
  return !isPending && hasColor && name.trim().length > 0;
}

export function buildProjectCreateInput(
  values: ProjectCreateFormValues,
  colorId: number,
  icon: string,
): ProjectCreateInput {
  const description =
    values.description.trim().length === 0 ? null : values.description;

  return {
    name: values.name.trim(),
    description,
    color_id: colorId,
    icon,
  };
}

export function insertProjectSorted(
  projects: readonly ProjectResponse[],
  created: ProjectResponse,
): ProjectResponse[] {
  const next = projects.filter((project) => project.id !== created.id);
  next.push(created);
  next.sort((left, right) => {
    const leftArchived = left.archived_at === null ? 0 : 1;
    const rightArchived = right.archived_at === null ? 0 : 1;

    if (leftArchived !== rightArchived) {
      return leftArchived - rightArchived;
    }

    const byName = left.name
      .toLowerCase()
      .localeCompare(right.name.toLowerCase(), "ru");

    return byName !== 0 ? byName : left.id - right.id;
  });

  return next;
}

export type ProjectCreateErrorResult =
  | { field: "name"; message: string }
  | { field: null; message: string };

const NETWORK_COPY =
  "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.";
const VALIDATION_COPY =
  "Проверьте название, описание и цвет проекта и попробуйте ещё раз.";
const RATE_LIMITED_COPY = "Слишком много запросов. Попробуйте позже.";
const SERVICE_UNAVAILABLE_COPY =
  "Сервис временно недоступен. Попробуйте ещё раз.";
const GENERIC_COPY = "Не удалось создать проект. Попробуйте ещё раз.";
const DUPLICATE_NAME_COPY = "Проект с таким названием уже есть";

export function describeProjectCreateError(
  error: unknown,
): ProjectCreateErrorResult {
  if (error instanceof ApiError && error.status === 409) {
    return { field: "name", message: DUPLICATE_NAME_COPY };
  }

  if (error instanceof ApiNetworkError) {
    return { field: null, message: NETWORK_COPY };
  }

  if (error instanceof ApiError) {
    if (error.status === 400 || error.status === 422) {
      return { field: null, message: VALIDATION_COPY };
    }

    if (error.status === 429) {
      return { field: null, message: RATE_LIMITED_COPY };
    }

    if (error.status >= 500) {
      return { field: null, message: SERVICE_UNAVAILABLE_COPY };
    }
  }

  return { field: null, message: GENERIC_COPY };
}
```

- [ ] **Step 9: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/colors/color-picker.test.ts app/lib/projects/project-create.test.ts app/lib/labels/label-create.test.ts`
Expected: PASS — новые тесты и существующие тесты меток зелёные.

- [ ] **Step 10: Проверить типы**

Run: `npm run typecheck`
Expected: PASS.

---

### Task 2: API создания, toast и полный набор иконок

**Files:**
- Modify: `app/lib/projects/projects-api.ts`
- Modify: `app/lib/projects/project-toasts.ts`
- Modify: `app/lib/projects/project-icons.ts`
- Test: `app/lib/projects/projects-api.test.ts`
- Test: `app/lib/projects/project-toasts.test.ts`
- Test: `app/lib/projects/project-icons.test.ts` (существующий файл, дополняется)

**Interfaces:**
- Produces:
  - `export function createProject(input: ProjectCreateInput, signal?: AbortSignal): Promise<ProjectResponse>`
  - `export const PROJECT_CREATED_TOAST_MESSAGE = "Проект создан"`
  - `export function showProjectCreatedToast(): void`
  - `export interface ProjectIconOption { key: string; label: string; src: string }`
  - `export const PROJECT_ICON_OPTIONS: readonly ProjectIconOption[]`
  - `export const DEFAULT_PROJECT_ICON_KEY = "book"`
- Consumes: `apiRequest`, `ProjectCreateInput`, `ProjectResponse`, `toast`.

- [ ] **Step 1: Добавить падающие тесты API, toast и иконок**

В `app/lib/projects/projects-api.test.ts` добавить `createProject` в импорт и блок:

```ts
describe("createProject", () => {
  it("posts the project payload and returns the created project", async () => {
    const created = project({ id: 11, name: "Работа" });
    apiRequestMock.mockResolvedValue(created);
    const input = {
      name: "Работа",
      description: "Рабочие задачи",
      color_id: 4,
      icon: "briefcase",
    };

    await expect(createProject(input)).resolves.toEqual(created);
    expect(apiRequestMock).toHaveBeenCalledWith("/projects", {
      method: "POST",
      body: input,
      signal: undefined,
    });
  });
});
```

В `app/lib/projects/project-toasts.test.ts` добавить импорт `showProjectCreatedToast` и тест:

```ts
it("shows a success toast after creating a project", () => {
  showProjectCreatedToast();

  expect(sonner.success).toHaveBeenCalledWith("Проект создан");
});
```

В существующий `app/lib/projects/project-icons.test.ts` добавить
`DEFAULT_PROJECT_ICON_KEY` и `PROJECT_ICON_OPTIONS` в импорт и новый блок
(существующие тесты `getProjectIcon`/`NO_PROJECT_ICON` сохраняются):

```ts
describe("PROJECT_ICON_OPTIONS", () => {
  it("contains all 22 project icons in a stable, unique order", () => {
    const keys = PROJECT_ICON_OPTIONS.map((option) => option.key);

    expect(keys).toHaveLength(22);
    expect(new Set(keys).size).toBe(22);
    expect(keys.slice(0, 2)).toEqual(["book", "briefcase"]);
    expect(PROJECT_ICON_OPTIONS[0]?.label).toBe("Книга");
    expect(PROJECT_ICON_OPTIONS[1]?.label).toBe("Портфель");
    expect(keys).toContain(DEFAULT_PROJECT_ICON_KEY);
  });
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/projects/projects-api.test.ts app/lib/projects/project-toasts.test.ts app/lib/projects/project-icons.test.ts`
Expected: FAIL — `createProject`, `showProjectCreatedToast`, `PROJECT_ICON_OPTIONS` не экспортируются.

- [ ] **Step 3: Реализовать API и toast**

В `app/lib/projects/projects-api.ts`:

```ts
import type { ProjectCreateInput, ProjectResponse } from "./types";

export function createProject(
  input: ProjectCreateInput,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>("/projects", {
    method: "POST",
    body: input,
    signal,
  });
}
```

В `app/lib/projects/project-toasts.ts`:

```ts
export const PROJECT_CREATED_TOAST_MESSAGE = "Проект создан";

export function showProjectCreatedToast(): void {
  toast.success(PROJECT_CREATED_TOAST_MESSAGE);
}
```

- [ ] **Step 4: Реализовать `PROJECT_ICON_OPTIONS`**

В `app/lib/projects/project-icons.ts` после `PROJECT_ICONS` добавить:

```ts
export interface ProjectIconOption {
  key: string;
  label: string;
  src: string;
}

export const DEFAULT_PROJECT_ICON_KEY = "book";

export const PROJECT_ICON_OPTIONS: readonly ProjectIconOption[] = [
  { key: "book", label: "Книга", src: bookIcon },
  { key: "briefcase", label: "Портфель", src: briefcaseIcon },
  { key: "bookmark", label: "Закладка", src: bookmarkIcon },
  { key: "cake", label: "Торт", src: cakeIcon },
  { key: "calendar", label: "Календарь", src: calendarIcon },
  { key: "campfire", label: "Костёр", src: campfireIcon },
  { key: "cash-banknote", label: "Деньги", src: cashBanknoteIcon },
  { key: "credit-card", label: "Карта", src: creditCardIcon },
  { key: "device-desktop", label: "Компьютер", src: deviceDesktopIcon },
  { key: "file", label: "Файл", src: fileIcon },
  { key: "file-music", label: "Музыка", src: fileMusicIcon },
  { key: "flame", label: "Огонь", src: flameIcon },
  { key: "gift", label: "Подарок", src: giftIcon },
  { key: "leaf", label: "Лист", src: leafIcon },
  { key: "list", label: "Список", src: listIcon },
  { key: "message-circle", label: "Сообщение", src: messageCircleIcon },
  { key: "moon", label: "Луна", src: moonIcon },
  { key: "palette", label: "Палитра", src: paletteIcon },
  { key: "pill", label: "Таблетка", src: pillIcon },
  { key: "plane", label: "Самолёт", src: planeIcon },
  { key: "school", label: "Учёба", src: schoolIcon },
  { key: "sun", label: "Солнце", src: sunIcon },
];
```

`getProjectIcon` не меняется.

- [ ] **Step 5: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/projects/projects-api.test.ts app/lib/projects/project-toasts.test.ts app/lib/projects/project-icons.test.ts`
Expected: PASS.

---

### Task 3: Мутация создания проекта

**Files:**
- Create: `app/hooks/use-create-project.ts`
- Test: `app/hooks/use-create-project.test.ts`

**Interfaces:**
- Produces:
  - `export interface CreateProjectMutationOptions { mutationFn: (input: ProjectCreateInput) => Promise<ProjectResponse>; onSuccess: (created: ProjectResponse) => void; onError: (error: Error) => void }`
  - `export function createCreateProjectMutationOptions({ queryClient, haptics, onCreated, onError }: { queryClient: QueryClient; haptics: TelegramHaptics; onCreated: (created: ProjectResponse) => void; onError: (error: Error) => void }): CreateProjectMutationOptions`
  - `export function useCreateProject(options: { onCreated: (created: ProjectResponse) => void; onError: (error: Error) => void }): UseMutationResult<ProjectResponse, Error, ProjectCreateInput>`
- Consumes: `createProject`, `insertProjectSorted`, `showProjectCreatedToast`, `PROJECTS_QUERY_KEY`, `PROJECT_OVERVIEW_QUERY_KEY`, `useTelegram`, `useQueryClient`, `useMutation`.

- [ ] **Step 1: Написать падающий тест мутации**

`app/hooks/use-create-project.test.ts`:

```ts
import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { createProject } from "~/lib/projects/projects-api";
import { showProjectCreatedToast } from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import { createCreateProjectMutationOptions } from "./use-create-project";

vi.mock("~/lib/projects/projects-api", () => ({ createProject: vi.fn() }));
vi.mock("~/lib/projects/project-toasts", () => ({
  showProjectCreatedToast: vi.fn(),
}));

const createProjectMock = vi.mocked(createProject);
const toastMock = vi.mocked(showProjectCreatedToast);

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

let queryClient: QueryClient;
let haptics: TelegramHaptics;

beforeEach(() => {
  queryClient = new QueryClient();
  haptics = { impact: vi.fn(), notification: vi.fn(), selection: vi.fn() };
  createProjectMock.mockReset();
  toastMock.mockReset();
});

describe("createCreateProjectMutationOptions", () => {
  it("posts the project payload", async () => {
    const created = project();
    const input = {
      name: "Работа",
      description: null,
      color_id: 4,
      icon: "briefcase",
    };
    createProjectMock.mockResolvedValue(created);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    await expect(options.mutationFn(input)).resolves.toBe(created);
    expect(createProjectMock).toHaveBeenCalledWith(input);
  });

  it("inserts the created project into both caches and reports success", () => {
    const work = project({ id: 5, name: "Работа" });
    const archived = project({
      id: 1,
      name: "Архив",
      archived_at: "2026-11-09T10:00:00.000Z",
    });
    const created = project({ id: 7, name: "Альфа" });
    const onCreated = vi.fn();
    queryClient.setQueryData(["projects"], [work]);
    queryClient.setQueryData(["projects", "overview"], [archived, work]);
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError: vi.fn(),
    });

    options.onSuccess(created);

    expect(queryClient.getQueryData(["projects"])).toEqual([created, work]);
    expect(queryClient.getQueryData(["projects", "overview"])).toEqual([
      created,
      work,
      archived,
    ]);
    expect(invalidateQueries).toHaveBeenCalledTimes(1);
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
    expect(haptics.notification).toHaveBeenCalledWith("success");
    expect(toastMock).toHaveBeenCalledTimes(1);
    expect(onCreated).toHaveBeenCalledWith(created);
  });

  it("leaves absent caches absent and still invalidates projects", () => {
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(project());

    expect(queryClient.getQueryData(["projects"])).toBeUndefined();
    expect(queryClient.getQueryData(["projects", "overview"])).toBeUndefined();
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["projects"],
    });
  });

  it("does not touch tasks or series caches", () => {
    const tasksKey = ["tasks"] as const;
    const seriesKey = ["task-series"] as const;
    queryClient.setQueryData(tasksKey, [{ id: 1 }]);
    queryClient.setQueryData(seriesKey, [{ id: 2 }]);
    const options = createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated: vi.fn(),
      onError: vi.fn(),
    });

    options.onSuccess(project());

    expect(queryClient.getQueryData(tasksKey)).toEqual([{ id: 1 }]);
    expect(queryClient.getQueryData(seriesKey)).toEqual([{ id: 2 }]);
  });

  it("reports an error without touching caches or invalidating", () => {
    const onError = vi.fn();
    const invalidateQueries = vi
      .spyOn(queryClient, "invalidateQueries")
      .mockResolvedValue(undefined);
    queryClient.setQueryData(["projects"], [project({ id: 5 })]);
    const options = createCreateProjectMutationOptions({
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
    expect(queryClient.getQueryData(["projects"])).toEqual([
      project({ id: 5 }),
    ]);
  });
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `npx vitest run app/hooks/use-create-project.test.ts`
Expected: FAIL — модуля и хука нет.

- [ ] **Step 3: Реализовать `app/hooks/use-create-project.ts`**

```ts
import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { insertProjectSorted } from "~/lib/projects/project-create";
import { createProject } from "~/lib/projects/projects-api";
import { showProjectCreatedToast } from "~/lib/projects/project-toasts";
import {
  PROJECT_OVERVIEW_QUERY_KEY,
  PROJECTS_QUERY_KEY,
} from "~/lib/projects/projects-query";
import type {
  ProjectCreateInput,
  ProjectResponse,
} from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface CreateProjectMutationOptions {
  mutationFn: (input: ProjectCreateInput) => Promise<ProjectResponse>;
  onSuccess: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}

export function createCreateProjectMutationOptions({
  queryClient,
  haptics,
  onCreated,
  onError,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onCreated: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}): CreateProjectMutationOptions {
  return {
    mutationFn: (input) => createProject(input),
    onSuccess: (created) => {
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECTS_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertProjectSorted(current, created),
      );
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertProjectSorted(current, created),
      );
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
      haptics.notification("success");
      showProjectCreatedToast();
      onCreated(created);
    },
    onError: (error) => {
      haptics.notification("error");
      onError(error);
    },
  };
}

export function useCreateProject({
  onCreated,
  onError,
}: {
  onCreated: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}): UseMutationResult<ProjectResponse, Error, ProjectCreateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError,
    }),
  );
}
```

- [ ] **Step 4: Убедиться, что тест проходит**

Run: `npx vitest run app/hooks/use-create-project.test.ts`
Expected: PASS.

---

### Task 4: Крупный вариант `ProjectIconBadge`

**Files:**
- Modify: `app/components/tasks/quick-add/project-icon-badge.tsx`
- Test: `app/components/tasks/quick-add/project-icon-badge.test.ts`

**Interfaces:**
- Produces:
  - `export type ProjectIconBadgeSize = "default" | "large"`
  - `ProjectIconBadgeProps` получает `size?: ProjectIconBadgeSize`
  - `size="large"` — `75×75`, padding `12.5px`, глиф `50×50`
  - поведение по умолчанию не меняется (`28×28`, padding `5px`, глиф `18×18`)

- [ ] **Step 1: Добавить падающий тест**

В `app/components/tasks/quick-add/project-icon-badge.test.ts` добавить:

```ts
it("renders a 75px colored circle with a 50px glyph for the large size", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectIconBadge, {
      colorHex: "#16A34A",
      icon: "/icons/book.svg",
      size: "large",
    }),
  );

  expect(html).toContain("size-[75px]");
  expect(html).toContain("p-[12.5px]");
  expect(html).toContain("size-[50px]");
  expect(html).toContain("background-color:#16A34A");
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `npx vitest run app/components/tasks/quick-add/project-icon-badge.test.ts`
Expected: FAIL — `size` не поддерживается, нет классов `size-[75px]`.

- [ ] **Step 3: Реализовать вариант**

`app/components/tasks/quick-add/project-icon-badge.tsx`:

```tsx
export type ProjectIconBadgeSize = "default" | "large";

export interface ProjectIconBadgeProps {
  icon: string;
  colorHex: string | null;
  className?: string;
  size?: ProjectIconBadgeSize;
}

export function ProjectIconBadge({
  icon,
  colorHex,
  className,
  size = "default",
}: ProjectIconBadgeProps): ReactElement {
  const isNoProject = colorHex === null;
  const isLarge = size === "large";

  return (
    <span
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full",
        isLarge ? "size-[75px] p-[12.5px]" : "size-7 p-[5px]",
        isNoProject ? "bg-app-track text-app-text" : "text-white",
        className,
      )}
      style={isNoProject ? undefined : { backgroundColor: colorHex }}
    >
      <AssetIcon className={isLarge ? "size-[50px]" : "size-4.5"} src={icon} />
    </span>
  );
}
```

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/quick-add/project-icon-badge.test.ts`
Expected: PASS — старые тесты дефолтного размера и новый тест.

---

### Task 5: Сетка цветов и сетка иконок

**Files:**
- Create: `app/components/tasks/projects/project-color-grid.tsx`
- Create: `app/components/tasks/projects/project-icon-grid.tsx`
- Test: `app/components/tasks/projects/project-color-grid.test.ts`
- Test: `app/components/tasks/projects/project-icon-grid.test.ts`

**Interfaces:**
- `ProjectColorGrid`:
  - Props: `colorState: ColorPickerState`, `colors: readonly ColorResponse[]`, `selectedId: number | null`, `isPending?: boolean`, `onRetry: () => void`, `onSelect: (colorId: number) => void`.
- `ProjectIconGrid`:
  - Props: `selectedKey: string`, `isPending?: boolean`, `onSelect: (key: string) => void`.

- [ ] **Step 1: Написать падающий тест сетки цветов**

`app/components/tasks/projects/project-color-grid.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";

import {
  ProjectColorGrid,
  type ProjectColorGridProps,
} from "./project-color-grid";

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

function render(props: Partial<ProjectColorGridProps> = {}): string {
  return renderToStaticMarkup(
    createElement(ProjectColorGrid, {
      colorState: "ready",
      colors: [RED, BLUE],
      selectedId: RED.id,
      onRetry: () => {},
      onSelect: () => {},
      ...props,
    }),
  );
}

describe("ProjectColorGrid", () => {
  it("renders a radiogroup with backend colors and a selected ring", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Цвет проекта"');
    expect(html.match(/role="radio"/g)).toHaveLength(2);
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain('aria-label="Красный"');
    expect(html).toContain('aria-label="Синий"');
    expect(html).toContain("#DC2626");
    expect(html).toContain("#2563EB");
    expect(html).toContain("border-app-stroke");
  });

  it("renders the loading state", () => {
    const html = render({ colorState: "loading", colors: [] });

    expect(html).toContain("Загружаем цвета…");
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-live="polite"');
    expect(html).not.toContain('role="radiogroup"');
  });

  it("renders the error state with retry", () => {
    const html = render({ colorState: "error", colors: [] });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toContain('role="alert"');
    expect(html).not.toContain('role="radiogroup"');
  });

  it("renders the empty state", () => {
    const html = render({ colorState: "empty", colors: [] });

    expect(html).toContain("Нет доступных цветов");
    expect(html).not.toContain('role="radiogroup"');
  });

  it("disables color buttons while pending", () => {
    const html = render({ isPending: true });

    expect(html.match(/<button(?=[^>]*disabled="")[^>]*role="radio"/g)).toHaveLength(2);
  });

  it("does not render dark variants", () => {
    expect(render()).not.toContain("dark:");
  });
});
```

- [ ] **Step 2: Написать падающий тест сетки иконок**

`app/components/tasks/projects/project-icon-grid.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import {
  ProjectIconGrid,
  type ProjectIconGridProps,
} from "./project-icon-grid";

function render(props: Partial<ProjectIconGridProps> = {}): string {
  return renderToStaticMarkup(
    createElement(ProjectIconGrid, {
      selectedKey: "book",
      onSelect: () => {},
      ...props,
    }),
  );
}

describe("ProjectIconGrid", () => {
  it("renders all 22 icons with book and briefcase first", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Иконка проекта"');
    expect(html.match(/role="radio"/g)).toHaveLength(22);
    expect(html).toContain('aria-label="Книга"');
    expect(html).toContain('aria-label="Портфель"');
    expect(html).toContain('aria-label="Солнце"');
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain("border-app-accent");
    expect(html).toContain("bg-app-track");
  });

  it("disables icon buttons while pending", () => {
    const html = render({ isPending: true });

    expect(html.match(/<button(?=[^>]*disabled="")[^>]*role="radio"/g)).toHaveLength(22);
  });

  it("does not render dark variants", () => {
    expect(render()).not.toContain("dark:");
  });
});
```

- [ ] **Step 3: Убедиться, что тесты падают**

Run: `npx vitest run app/components/tasks/projects/project-color-grid.test.ts app/components/tasks/projects/project-icon-grid.test.ts`
Expected: FAIL — компонентов нет.

- [ ] **Step 4: Реализовать `project-color-grid.tsx`**

```tsx
import type { ReactElement } from "react";

import { cn } from "~/lib/cn";
import type { ColorPickerState } from "~/lib/colors/color-picker";
import type { ColorResponse } from "~/lib/colors/types";

const STATUS_TEXT_CLASSES =
  "px-[5px] py-[5px] text-[15px] leading-[1.3] text-app-text-secondary";
const RETRY_BUTTON_CLASSES =
  "text-[13px] font-semibold text-app-accent transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export interface ProjectColorGridProps {
  colorState: ColorPickerState;
  colors: readonly ColorResponse[];
  selectedId: number | null;
  isPending?: boolean;
  onRetry: () => void;
  onSelect: (colorId: number) => void;
}

export function ProjectColorGrid({
  colorState,
  colors,
  selectedId,
  isPending = false,
  onRetry,
  onSelect,
}: ProjectColorGridProps): ReactElement {
  return (
    <div className="rounded-[25px] bg-app-card p-[10px]">
      {colorState === "loading" ? (
        <p aria-live="polite" className={STATUS_TEXT_CLASSES} role="status">
          Загружаем цвета…
        </p>
      ) : null}

      {colorState === "error" ? (
        <div className="flex flex-col items-start gap-[10px] px-[5px] py-[5px]">
          <p className={STATUS_TEXT_CLASSES} role="alert">
            Не удалось загрузить цвета
          </p>
          <button
            className={RETRY_BUTTON_CLASSES}
            onClick={onRetry}
            type="button"
          >
            Повторить
          </button>
        </div>
      ) : null}

      {colorState === "empty" ? (
        <p className={STATUS_TEXT_CLASSES}>Нет доступных цветов</p>
      ) : null}

      {colorState === "ready" ? (
        <ul
          aria-label="Цвет проекта"
          className="grid grid-cols-[repeat(auto-fit,minmax(40px,1fr))] gap-[5px]"
          role="radiogroup"
        >
          {colors.map((color) => {
            const isSelected = color.id === selectedId;

            return (
              <li className="flex justify-center" key={color.id} role="presentation">
                <button
                  aria-checked={isSelected}
                  aria-label={color.name}
                  className={cn(
                    "flex size-10 items-center justify-center rounded-full border transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50",
                    isSelected ? "border-app-stroke" : "border-transparent",
                  )}
                  disabled={isPending}
                  onClick={() => onSelect(color.id)}
                  role="radio"
                  type="button"
                >
                  <span
                    aria-hidden="true"
                    className="size-[35px] rounded-full"
                    style={{ backgroundColor: color.hex }}
                  />
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
```

- [ ] **Step 5: Реализовать `project-icon-grid.tsx`**

```tsx
import type { ReactElement } from "react";

import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import { PROJECT_ICON_OPTIONS } from "~/lib/projects/project-icons";

export interface ProjectIconGridProps {
  selectedKey: string;
  isPending?: boolean;
  onSelect: (key: string) => void;
}

export function ProjectIconGrid({
  selectedKey,
  isPending = false,
  onSelect,
}: ProjectIconGridProps): ReactElement {
  return (
    <div className="rounded-[25px] bg-app-card p-[10px]">
      <ul
        aria-label="Иконка проекта"
        className="grid grid-cols-[repeat(auto-fit,minmax(40px,1fr))] gap-[5px]"
        role="radiogroup"
      >
        {PROJECT_ICON_OPTIONS.map((option) => {
          const isSelected = option.key === selectedKey;

          return (
            <li
              className="flex justify-center"
              key={option.key}
              role="presentation"
            >
              <button
                aria-checked={isSelected}
                aria-label={option.label}
                className={cn(
                  "flex size-[35px] items-center justify-center rounded-full border bg-app-track text-app-text transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50",
                  isSelected ? "border-app-accent" : "border-transparent",
                )}
                disabled={isPending}
                onClick={() => onSelect(option.key)}
                role="radio"
                type="button"
              >
                <AssetIcon className="size-6" src={option.src} />
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
```

- [ ] **Step 6: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/projects/project-color-grid.test.ts app/components/tasks/projects/project-icon-grid.test.ts`
Expected: PASS.

---

### Task 6: Форма и экран создания

**Files:**
- Create: `app/components/tasks/projects/project-create-form.tsx`
- Create: `app/components/tasks/projects/project-create-view.tsx`
- Test: `app/components/tasks/projects/project-create-form.test.ts`
- Test: `app/components/tasks/projects/project-create-view.test.ts`

**Interfaces:**
- `ProjectCreateForm`:
  - Props: `form: UseFormReturn<ProjectCreateFormValues>`, `colorState: ColorPickerState`, `colors: readonly ColorResponse[]`, `selectedColorId: number | null`, `selectedIconKey: string`, `isPending: boolean`, `serverNameError: string | null`, `formError: string | null`, `onSelectColor: (colorId: number) => void`, `onSelectIcon: (key: string) => void`, `onRetryPalette: () => void`, `onNameChange: () => void`, `onDescriptionChange: () => void`, `onSubmit: FormEventHandler<HTMLFormElement>`.
- `ProjectCreateView`:
  - Props: все пропсы `ProjectCreateForm` + `onSelectSegment: (id: TaskSegmentId) => void`.

- [ ] **Step 1: Написать падающий тест формы**

`app/components/tasks/projects/project-create-form.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import {
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";

import {
  ProjectCreateForm,
  type ProjectCreateFormProps,
} from "./project-create-form";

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

type HarnessProps = Omit<Partial<ProjectCreateFormProps>, "form"> & {
  initialName?: string;
  initialDescription?: string;
};

function Harness(props: HarnessProps) {
  const {
    initialName = "",
    initialDescription = "",
    ...rest
  } = props;
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: {
      name: initialName,
      description: initialDescription,
    },
    resolver: projectCreateResolver,
  });

  return createElement(ProjectCreateForm, {
    form,
    colorState: "ready",
    colors: [RED, BLUE],
    selectedColorId: RED.id,
    selectedIconKey: "book",
    isPending: false,
    serverNameError: null,
    formError: null,
    onSelectColor: () => {},
    onSelectIcon: () => {},
    onRetryPalette: () => {},
    onNameChange: () => {},
    onDescriptionChange: () => {},
    onSubmit: () => {},
    ...rest,
  });
}

function render(props: HarnessProps = {}): string {
  return renderToStaticMarkup(createElement(Harness, props));
}

describe("ProjectCreateForm", () => {
  it("renders the preview, fields, color grid, icon grid and submit button", () => {
    const html = render({
      initialName: "Работа",
      initialDescription: "Рабочие задачи",
    });

    expect(html).toContain("Название проекта");
    expect(html).toContain("Описание проекта");
    expect(html).toContain('placeholder="Название"');
    expect(html).toContain('placeholder="Описание"');
    expect(html).toContain('maxlength="120"');
    expect(html).toContain('maxlength="5000"');
    expect(html).toContain("size-[75px]");
    expect(html).toContain("size-[50px]");
    expect(html).toContain("#DC2626");
    expect(html).toContain("book.svg");
    expect(html).toContain('aria-label="Цвет проекта"');
    expect(html).toContain('aria-label="Иконка проекта"');
    expect(html).toContain("Создать");
  });

  it("disables submit for an empty name", () => {
    const html = render();

    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/);
  });

  it("enables submit for a non-empty name and a ready color", () => {
    const html = render({ initialName: "Работа" });

    expect(html).not.toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/,
    );
  });

  it("renders the palette loading state and keeps submit disabled", () => {
    const html = render({
      initialName: "Работа",
      colorState: "loading",
      colors: [],
      selectedColorId: null,
    });

    expect(html).toContain("Загружаем цвета…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/);
  });

  it("renders the palette error with retry and no color selection", () => {
    const html = render({
      initialName: "Работа",
      colorState: "error",
      colors: [],
      selectedColorId: null,
    });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/);
  });

  it("renders the server name error", () => {
    const html = render({
      initialName: "Работа",
      serverNameError: "Проект с таким названием уже есть",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Проект с таким названием уже есть");
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain("aria-describedby");
  });

  it("renders the general submit error", () => {
    const html = render({
      initialName: "Работа",
      formError: "Не удалось создать проект. Попробуйте ещё раз.",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось создать проект. Попробуйте ещё раз.");
  });

  it("shows the pending label and disables fields, grids and submit", () => {
    const html = render({ initialName: "Работа", isPending: true });

    expect(html).toContain("Создаём…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создаём…<\/button>/);
    expect(html).toMatch(/<input(?=[^>]*disabled="")/);
    expect(html).toMatch(/<textarea(?=[^>]*disabled="")/);
    expect(
      html.match(/<button(?=[^>]*disabled="")[^>]*role="radio"/g),
    ).toHaveLength(24);
  });

  it("uses app tokens and no dark variants", () => {
    const html = render({ initialName: "Работа" });

    expect(html).toContain("app-card");
    expect(html).toContain("app-track");
    expect(html).toContain("app-accent");
    expect(html).not.toContain("dark:");
  });
});
```

- [ ] **Step 2: Написать падающий тест экрана**

`app/components/tasks/projects/project-create-view.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import {
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";

import {
  ProjectCreateView,
  type ProjectCreateViewProps,
} from "./project-create-view";

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

type HarnessProps = Omit<Partial<ProjectCreateViewProps>, "form">;

function Harness(props: HarnessProps) {
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: { name: "Работа", description: "" },
    resolver: projectCreateResolver,
  });

  return createElement(ProjectCreateView, {
    form,
    colorState: "ready",
    colors: [RED],
    selectedColorId: RED.id,
    selectedIconKey: "book",
    isPending: false,
    serverNameError: null,
    formError: null,
    onSelectSegment: () => {},
    onSelectColor: () => {},
    onSelectIcon: () => {},
    onRetryPalette: () => {},
    onNameChange: () => {},
    onDescriptionChange: () => {},
    onSubmit: () => {},
    ...props,
  });
}

function render(props: HarnessProps = {}): string {
  return renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(Harness, props),
    ),
  );
}

describe("ProjectCreateView", () => {
  it("renders the projects segment, hidden title and the form", () => {
    const html = render();

    expect(html).toContain('aria-label="Разделы задач"');
    expect(html).toContain(">Проекты<");
    expect(html).toContain("Создание проекта");
    expect(html).toContain('placeholder="Название"');
    expect(html).toContain("Создать");
  });

  it("does not render bottom navigation or dark variants", () => {
    const html = render();

    expect(html).not.toContain("Основная навигация");
    expect(html).not.toContain("dark:");
  });
});
```

- [ ] **Step 3: Убедиться, что тесты падают**

Run: `npx vitest run app/components/tasks/projects/project-create-form.test.ts app/components/tasks/projects/project-create-view.test.ts`
Expected: FAIL — компонентов нет.

- [ ] **Step 4: Реализовать `project-create-form.tsx`**

Требования к разметке:

- идентификаторы через `useId()`: `nameId`, `nameErrorId`, `descriptionId`, `descriptionErrorId`; `label`/input/textarea/error связываются через `htmlFor`, `id`, `aria-describedby`;
- `const nameError = serverNameError ?? form.formState.errors.name?.message ?? null;`
- `const descriptionError = form.formState.errors.description?.message ?? null;`
- корень `<form aria-label="Создание проекта" className="flex flex-1 flex-col gap-2" noValidate onSubmit={onSubmit}>`;
- карточка предпросмотра: `flex shrink-0 flex-col items-center gap-[15px] rounded-[25px] bg-app-card px-[15px] py-3`;
  - `ProjectIconBadge size="large"` с `colorHex={selectedColor?.hex ?? null}` и `icon={getProjectIcon(selectedIconKey)}`;
  - группа названия: `flex w-full flex-col gap-[5px]`, скрытый `label` «Название проекта» + `Controller` для `name`;
  - input: `h-[50px] w-full rounded-[25px] bg-app-track px-[15px] text-[15px] leading-[1.3] text-app-text outline-none placeholder:text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50`;
  - `aria-required="true"`, `autoComplete="off"`, `maxLength={PROJECT_NAME_MAX_LENGTH}`, `placeholder="Название"`, `type="text"`;
  - `onChange` вызывает `field.onChange(event)` и `onNameChange()`;
  - ошибка названия: `text-[13px] leading-[1.4] text-app-destructive`, `role="alert"`, `aria-describedby`;
  - группа описания: `flex w-full flex-col gap-[5px]`, скрытый `label` «Описание проекта» + `Controller` для `description`;
  - textarea: `h-[100px] w-full resize-none rounded-[25px] bg-app-track px-[15px] py-[15px] text-[15px] leading-[1.3] text-app-text outline-none placeholder:text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50`;
  - `maxLength={PROJECT_DESCRIPTION_MAX_LENGTH}`, `placeholder="Описание"`;
  - `onChange` вызывает `field.onChange(event)` и `onDescriptionChange()`;
  - ошибка описания — тем же блоком.
- `ProjectColorGrid` с `isPending`;
- `ProjectIconGrid` с `isPending`;
- общая ошибка: `text-[13px] leading-[1.4] text-app-destructive`, `role="alert"`;
- submit: `mt-auto pt-[15px]` + `BottomSheetPrimaryAction aria-busy={isPending || undefined} disabled={!canSubmit} type="submit"`; текст `isPending ? "Создаём…" : "Создать"`.

`canSubmit`:

```ts
const name = form.watch("name");
const selectedColor = colors.find((color) => color.id === selectedColorId) ?? null;
const canSubmit = isProjectCreateSubmittable({
  name,
  hasColor: colorState === "ready" && selectedColor !== null,
  isPending,
});
```

- [ ] **Step 5: Реализовать `project-create-view.tsx`**

```tsx
import type { ReactElement } from "react";

import { TaskSegments } from "~/components/tasks/task-segments";
import type { TaskSegmentId } from "~/components/tasks/task-segments";

import { ProjectCreateForm } from "./project-create-form";
import type { ProjectCreateFormProps } from "./project-create-form";

export interface ProjectCreateViewProps extends ProjectCreateFormProps {
  onSelectSegment: (id: TaskSegmentId) => void;
}

export function ProjectCreateView({
  onSelectSegment,
  ...formProps
}: ProjectCreateViewProps): ReactElement {
  return (
    <div className="flex flex-1 flex-col gap-2">
      <h1 className="sr-only">Создание проекта</h1>
      <div className="pb-[15px] pt-[15px]">
        <TaskSegments onSelect={onSelectSegment} value="projects" />
      </div>
      <ProjectCreateForm {...formProps} />
    </div>
  );
}
```

- [ ] **Step 6: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/projects/project-create-form.test.ts app/components/tasks/projects/project-create-view.test.ts`
Expected: PASS.

---

### Task 7: Скелетон и route `/tasks/projects/new`

**Files:**
- Create: `app/components/tasks/projects/project-create-skeleton.tsx`
- Create: `app/routes/task-project-create.tsx`
- Modify: `app/routes.ts`
- Modify: `app/components/layout/route-skeleton.tsx`
- Test: `app/components/tasks/projects/project-create-skeleton.test.ts`
- Test: `app/routes/task-project-create.test.ts`
- Test: `app/components/layout/route-skeleton.test.ts`

**Interfaces:**
- `ProjectCreateSkeleton(): ReactElement`
- Route default export `TaskProjectCreate`, `meta`.
- Route registers `tasks/projects/new` and uses `ProjectCreateView`, `useCreateProject`, `colorsQueryOptions`, `getColorPickerState`, `pickInitialColorId`, `buildProjectCreateInput`, `describeProjectCreateError`, `DEFAULT_PROJECT_ICON_KEY`.

- [ ] **Step 1: Написать падающий тест скелетона**

`app/components/tasks/projects/project-create-skeleton.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectCreateSkeleton } from "./project-create-skeleton";

describe("ProjectCreateSkeleton", () => {
  it("renders a loading status with the creation layout", () => {
    const html = renderToStaticMarkup(createElement(ProjectCreateSkeleton));

    expect(html).toContain('role="status"');
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('aria-label="Загружаем создание проекта"');
    expect(html).toContain("h-[50px]");
    expect(html).toContain("h-[279px]");
  });
});
```

- [ ] **Step 2: Написать падающий тест route**

`app/routes/task-project-create.test.ts`:

```ts
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import { ApiError, ApiNetworkError } from "~/lib/api/errors";
import type { ProjectCreateFormValues } from "~/lib/projects/project-create";
import type { ProjectResponse } from "~/lib/projects/types";

interface PaletteQueryState {
  data: ColorResponse[] | undefined;
  isPending: boolean;
  isError: boolean;
  refetch: () => void;
}

interface CreateOptions {
  onCreated: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}

interface ViewState {
  colorState: string;
  colors: readonly ColorResponse[];
  selectedColorId: number | null;
  selectedIconKey: string;
  isPending: boolean;
  serverNameError: string | null;
  formError: string | null;
  onSelectColor: (colorId: number) => void;
  onSelectIcon: (key: string) => void;
  onRetryPalette: () => void;
  onSelectSegment: (id: string) => void;
  onSubmit: () => void;
}

const routeState = vi.hoisted(() => ({
  palette: undefined as PaletteQueryState | undefined,
  queryOptions: undefined as unknown,
  formValues: { name: "", description: "" } as ProjectCreateFormValues,
  formOptions: undefined as unknown,
  createOptions: undefined as CreateOptions | undefined,
  mutate: vi.fn(),
  isPending: false,
  viewProps: undefined as ViewState | undefined,
  navigate: vi.fn(),
  onSelectTab: vi.fn(),
  onSelectSegment: vi.fn(),
  selection: vi.fn(),
  onBackButton: undefined as (() => void) | undefined,
  bottomNavActive: undefined as string | undefined,
  bottomNavSelect: undefined as ((id: string) => void) | undefined,
  stateSlots: [] as unknown[],
  stateCursor: 0,
  effectCleanup: undefined as (() => void) | undefined,
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();

  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = routeState.stateCursor++;

      if (!(index in routeState.stateSlots)) {
        routeState.stateSlots[index] =
          typeof initial === "function" ? (initial as () => unknown)() : initial;
      }

      function setState(next: unknown): void {
        const previous = routeState.stateSlots[index];

        routeState.stateSlots[index] =
          typeof next === "function"
            ? (next as (previous: unknown) => unknown)(previous)
            : next;
      }

      return [routeState.stateSlots[index], setState];
    },
    useEffect: (effect: () => void | (() => void)) => {
      const cleanup = effect();

      routeState.effectCleanup =
        typeof cleanup === "function" ? cleanup : undefined;
    },
  };
});

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: (options: unknown) => {
    routeState.queryOptions = options;

    return routeState.palette;
  },
}));

vi.mock("react-hook-form", () => ({
  useForm: (options: unknown) => {
    routeState.formOptions = options;

    return {
      control: {},
      formState: { errors: {} },
      handleSubmit:
        (handler: (values: ProjectCreateFormValues) => void) => () =>
          handler(routeState.formValues),
      watch: () => routeState.formValues.name,
      reset: vi.fn(),
    };
  },
}));

vi.mock("react-router", () => ({
  useNavigate: () => routeState.navigate,
}));

vi.mock("~/lib/colors/colors-query", () => ({
  colorsQueryOptions: { queryKey: ["colors"], queryFn: vi.fn() },
}));

vi.mock("~/hooks/use-create-project", () => ({
  useCreateProject: (options: CreateOptions) => {
    routeState.createOptions = options;

    return {
      mutate: routeState.mutate,
      isPending: routeState.isPending,
    };
  },
}));

vi.mock("~/hooks/use-bottom-navigation", () => ({
  useBottomNavigation: () => routeState.onSelectTab,
}));

vi.mock("~/hooks/use-task-segment-navigation", () => ({
  useTaskSegmentNavigation: () => routeState.onSelectSegment,
}));

vi.mock("~/hooks/use-telegram-back-button", () => ({
  useTelegramBackButton: (onBack: () => void) => {
    routeState.onBackButton = onBack;
  },
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      selection: routeState.selection,
      impact: () => undefined,
      notification: () => undefined,
    },
  }),
}));

vi.mock("~/components/home/bottom-navigation-dock", () => ({
  BottomNavigationDock: ({
    active,
    onSelect,
  }: {
    active?: string;
    onSelect?: (id: string) => void;
  }) => {
    routeState.bottomNavActive = active;
    routeState.bottomNavSelect = onSelect;

    return null;
  },
}));

vi.mock("~/components/tasks/projects/project-create-view", () => ({
  ProjectCreateView: (props: ViewState) => {
    routeState.viewProps = props;

    return createElement("div", null, "CREATE_VIEW");
  },
}));

import TaskProjectCreate, { meta } from "./task-project-create";

const BLUE: ColorResponse = {
  id: 1,
  slug: "blue",
  name: "Синий",
  hex: "#2563EB",
};
const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "Работа",
    description: null,
    icon: "briefcase",
    color: BLUE,
    progress: { total: 0, completed: 0, remaining: 0 },
    archived_at: null,
    created_at: "2026-11-10T10:00:00.000Z",
    updated_at: "2026-11-10T10:00:00.000Z",
    ...overrides,
  };
}

function renderRoute(): string {
  routeState.stateCursor = 0;

  return renderToStaticMarkup(createElement(TaskProjectCreate));
}

describe("TaskProjectCreate route", () => {
  beforeEach(() => {
    routeState.stateSlots.length = 0;
    routeState.stateCursor = 0;
    routeState.queryOptions = undefined;
    routeState.palette = {
      data: [BLUE, RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };
    routeState.formValues = { name: "", description: "" };
    routeState.formOptions = undefined;
    routeState.createOptions = undefined;
    routeState.mutate.mockClear();
    routeState.isPending = false;
    routeState.viewProps = undefined;
    routeState.navigate.mockClear();
    routeState.onSelectTab.mockClear();
    routeState.onSelectSegment.mockClear();
    routeState.selection.mockClear();
    routeState.onBackButton = undefined;
    routeState.bottomNavActive = undefined;
    routeState.bottomNavSelect = undefined;
    routeState.effectCleanup = undefined;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders the create view with the first active color and default icon", () => {
    const html = renderRoute();

    expect(html).toContain("CREATE_VIEW");
    expect(routeState.viewProps?.colorState).toBe("ready");
    expect(routeState.viewProps?.colors).toEqual([BLUE, RED]);
    expect(routeState.viewProps?.selectedColorId).toBe(BLUE.id);
    expect(routeState.viewProps?.selectedIconKey).toBe("book");
    expect(routeState.viewProps?.isPending).toBe(false);
    expect(routeState.viewProps?.serverNameError).toBeNull();
    expect(routeState.viewProps?.formError).toBeNull();
    expect(routeState.viewProps?.onSelectSegment).toBe(
      routeState.onSelectSegment,
    );
    expect(routeState.queryOptions).toEqual(
      expect.objectContaining({ queryKey: ["colors"] }),
    );
  });

  it("renders the palette loading and error states", () => {
    routeState.palette = {
      data: undefined,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    };
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("loading");
    expect(routeState.viewProps?.selectedColorId).toBeNull();

    const refetch = vi.fn();
    routeState.palette = {
      data: undefined,
      isPending: false,
      isError: true,
      refetch,
    };
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("error");
    routeState.viewProps?.onRetryPalette();
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("keeps the palette ready when cached data fails to refresh", () => {
    routeState.palette = {
      data: [BLUE],
      isPending: false,
      isError: true,
      refetch: vi.fn(),
    };
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("ready");
  });

  it("selects a color and an icon with selection haptics", () => {
    renderRoute();
    routeState.viewProps?.onSelectColor(RED.id);
    renderRoute();

    expect(routeState.viewProps?.selectedColorId).toBe(RED.id);
    expect(routeState.selection).toHaveBeenCalledTimes(1);

    routeState.viewProps?.onSelectIcon("briefcase");
    renderRoute();

    expect(routeState.viewProps?.selectedIconKey).toBe("briefcase");
    expect(routeState.selection).toHaveBeenCalledTimes(2);
  });

  it("submits the trimmed values with the selected color and icon", () => {
    renderRoute();
    routeState.viewProps?.onSelectColor(RED.id);
    renderRoute();
    routeState.viewProps?.onSelectIcon("briefcase");
    renderRoute();
    routeState.formValues = { name: "  Работа  ", description: "   " };
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).toHaveBeenCalledWith({
      name: "Работа",
      description: null,
      color_id: RED.id,
      icon: "briefcase",
    });
  });

  it("does not submit without a ready color or while pending", () => {
    routeState.palette = {
      data: undefined,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    };
    renderRoute();
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).not.toHaveBeenCalled();

    routeState.palette = {
      data: [BLUE],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };
    routeState.isPending = true;
    renderRoute();
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).not.toHaveBeenCalled();
  });

  it("navigates to the projects list after success", () => {
    renderRoute();
    routeState.createOptions?.onCreated(project());

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects", {
      replace: true,
    });
  });

  it("does not force navigation after unmount", () => {
    renderRoute();
    routeState.effectCleanup?.();
    routeState.createOptions?.onCreated(project());

    expect(routeState.navigate).not.toHaveBeenCalled();
  });

  it("shows a 409 under the name field", () => {
    renderRoute();
    routeState.createOptions?.onError(
      new ApiError("Conflict", {
        status: 409,
        code: "conflict",
        requestId: "test",
      }),
    );
    renderRoute();

    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );
    expect(routeState.viewProps?.formError).toBeNull();
  });

  it("shows other errors as a general form error", () => {
    renderRoute();
    routeState.createOptions?.onError(new ApiNetworkError("Network"));
    renderRoute();

    expect(routeState.viewProps?.formError).toBe(
      "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    );
    expect(routeState.viewProps?.serverNameError).toBeNull();
  });

  it("uses the tasks bottom navigation", () => {
    renderRoute();

    expect(routeState.bottomNavActive).toBe("tasks");
    expect(routeState.bottomNavSelect).toBe(routeState.onSelectTab);
  });

  it("returns to the list without history", () => {
    vi.stubGlobal("window", { history: { state: {} } });

    renderRoute();
    routeState.onBackButton?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects");
    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("goes back through history when possible", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.onBackButton?.();

    expect(routeState.navigate).toHaveBeenCalledWith(-1);
    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("returns the public meta title and description", () => {
    expect(meta({} as never)).toContainEqual({
      title: "Создание проекта — Milly",
    });
    expect(meta({} as never)).toContainEqual({
      name: "description",
      content: "Создание проекта в Milly",
    });
  });
});
```

- [ ] **Step 3: Расширить падающий тест `RouteSkeleton`**

В `app/components/layout/route-skeleton.test.ts` добавить mock:

```ts
vi.mock("~/components/tasks/projects/project-create-skeleton", () => ({
  ProjectCreateSkeleton: () =>
    createElement("div", null, "PROJECT_CREATE_SKELETON"),
}));
```

и тесты:

```ts
it("renders the project create skeleton on the creation path", () => {
  const html = renderAt("/tasks/projects/new");

  expect(html).toContain("PROJECT_CREATE_SKELETON");
  expect(html).not.toContain("DETAIL_SKELETON");
  expect(html).not.toMatch(/>PROJECTS_SKELETON</);
});

it("renders the project create skeleton with a trailing slash", () => {
  const html = renderAt("/tasks/projects/new/");

  expect(html).toContain("PROJECT_CREATE_SKELETON");
  expect(html).not.toContain("DETAIL_SKELETON");
});
```

- [ ] **Step 4: Убедиться, что тесты падают**

Run: `npx vitest run app/components/tasks/projects/project-create-skeleton.test.ts app/routes/task-project-create.test.ts app/components/layout/route-skeleton.test.ts`
Expected: FAIL — скелетона, route и ветки `RouteSkeleton` нет.

- [ ] **Step 5: Реализовать `project-create-skeleton.tsx`**

```tsx
import type { ReactElement } from "react";

import { Skeleton } from "~/components/ui/skeleton";

export function ProjectCreateSkeleton(): ReactElement {
  return (
    <div
      aria-busy="true"
      aria-label="Загружаем создание проекта"
      className="flex flex-1 flex-col gap-2"
      role="status"
    >
      <div className="pb-[15px] pt-[15px]">
        <Skeleton className="h-[50px] rounded-[36px]" />
      </div>
      <Skeleton className="h-[279px] w-full rounded-[25px]" />
      <Skeleton className="h-[105px] w-full rounded-[25px]" />
      <Skeleton className="h-[135px] w-full rounded-[25px]" />
      <Skeleton className="mt-auto h-[50px] w-full rounded-[25px]" />
    </div>
  );
}
```

- [ ] **Step 6: Реализовать route-модуль**

`app/routes/task-project-create.tsx`:

```tsx
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { ProjectCreateView } from "~/components/tasks/projects/project-create-view";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useCreateProject } from "~/hooks/use-create-project";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { useTelegramBackButton } from "~/hooks/use-telegram-back-button";
import {
  getColorPickerState,
  pickInitialColorId,
} from "~/lib/colors/color-picker";
import { colorsQueryOptions } from "~/lib/colors/colors-query";
import type { ColorResponse } from "~/lib/colors/types";
import { shouldGoBack } from "~/lib/errors/navigation";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import {
  buildProjectCreateInput,
  describeProjectCreateError,
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";
import { DEFAULT_PROJECT_ICON_KEY } from "~/lib/projects/project-icons";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-project-create";

const EMPTY_COLORS: readonly ColorResponse[] = [];

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Создание проекта — Milly" },
    { name: "description", content: "Создание проекта в Milly" },
  ];
}

export default function TaskProjectCreate() {
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const paletteQuery = useQuery(colorsQueryOptions);
  const colors = paletteQuery.data ?? EMPTY_COLORS;
  const colorState = getColorPickerState({
    isPending: paletteQuery.isPending,
    isError: paletteQuery.isError,
    hasData: paletteQuery.data !== undefined,
    count: colors.length,
  });
  const [selectedColorId, setSelectedColorId] = useState<number | null>(null);
  const [selectedIconKey, setSelectedIconKey] = useState(
    DEFAULT_PROJECT_ICON_KEY,
  );
  const [serverNameError, setServerNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const effectiveColorId = pickInitialColorId(colors, selectedColorId);
  const isMountedRef = useRef(true);
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: { name: "", description: "" },
    mode: "onChange",
    resolver: projectCreateResolver,
  });
  const mutation = useCreateProject({
    onCreated: () => {
      if (!isMountedRef.current) return;
      void navigate("/tasks/projects", { replace: true });
    },
    onError: (error) => {
      if (!isMountedRef.current) return;

      const result = describeProjectCreateError(error);

      if (result.field === "name") {
        setServerNameError(result.message);
        return;
      }

      setFormError(result.message);
    },
  });
  useTelegramBackButton(handleBack);

  useEffect(() => {
    isMountedRef.current = true;

    return () => {
      isMountedRef.current = false;
    };
  }, []);

  function handleBack() {
    haptics.selection();

    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }

    void navigate("/tasks/projects");
  }

  function handleSelectColor(colorId: number) {
    haptics.selection();
    setSelectedColorId(colorId);
  }

  function handleSelectIcon(iconKey: string) {
    haptics.selection();
    setSelectedIconKey(iconKey);
  }

  function handleNameChange() {
    setServerNameError(null);
    setFormError(null);
  }

  function handleDescriptionChange() {
    setFormError(null);
  }

  function handleSubmit(values: ProjectCreateFormValues) {
    if (mutation.isPending) return;
    if (colorState !== "ready" || effectiveColorId === null) return;

    setServerNameError(null);
    setFormError(null);
    mutation.mutate(
      buildProjectCreateInput(values, effectiveColorId, selectedIconKey),
    );
  }

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{ paddingBottom: CONTENT_BOTTOM_PADDING }}
      >
        <ProjectCreateView
          colorState={colorState}
          colors={colors}
          form={form}
          formError={formError}
          isPending={mutation.isPending}
          onDescriptionChange={handleDescriptionChange}
          onNameChange={handleNameChange}
          onRetryPalette={() => void paletteQuery.refetch()}
          onSelectColor={handleSelectColor}
          onSelectIcon={handleSelectIcon}
          onSelectSegment={onSelectSegment}
          onSubmit={form.handleSubmit(handleSubmit)}
          selectedColorId={effectiveColorId}
          selectedIconKey={selectedIconKey}
        />
      </div>
      <BottomNavigationDock active="tasks" onSelect={onSelectTab} />
    </main>
  );
}
```

- [ ] **Step 7: Зарегистрировать маршрут**

В `app/routes.ts` добавить до `tasks/:id`:

```ts
route("tasks/projects", "routes/task-projects.tsx"),
route("tasks/projects/new", "routes/task-project-create.tsx"),
route("tasks/projects/archive", "routes/task-projects-archive.tsx"),
```

- [ ] **Step 8: Добавить ветку в `RouteSkeleton`**

В `app/components/layout/route-skeleton.tsx`:

```ts
import { ProjectCreateSkeleton } from "~/components/tasks/projects/project-create-skeleton";

const isProjectCreate =
  pathname === "/tasks/projects/new" ||
  pathname === "/tasks/projects/new/";

// внутри цепочки после isProjectsArchive и до isSearch/isTaskDetail:
{isProjects ? (
  <ProjectsPageSkeleton />
) : isProjectsArchive ? (
  <ArchiveProjectsSkeleton />
) : isProjectCreate ? (
  <ProjectCreateSkeleton />
) : isSearch ? (
  ...
```

Порядок важен: `isProjectCreate` должен проверяться до `isTaskDetail`, иначе путь попадёт в `TaskDetailSkeleton`.

- [ ] **Step 9: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/projects/project-create-skeleton.test.ts app/routes/task-project-create.test.ts app/components/layout/route-skeleton.test.ts`
Expected: PASS.

- [ ] **Step 10: Проверить типы**

Run: `npm run typecheck`
Expected: PASS — route-типы в `.react-router/types` сгенерированы `react-router typegen`.

---

### Task 8: Подключение кнопки «Создать проект» на списке

**Files:**
- Modify: `app/components/tasks/projects/create-project-button.tsx`
- Modify: `app/components/tasks/projects/projects-view.tsx`
- Modify: `app/routes/task-projects.tsx`
- Test: `app/components/tasks/projects/create-project-button.test.ts`
- Test: `app/components/tasks/projects/projects-view.test.ts`
- Test: `app/routes/task-projects.test.ts`

**Interfaces:**
- `CreateProjectButtonProps { onCreate: () => void }`
- `ProjectsViewProps` получает обязательный `onCreate: () => void`
- Route `/tasks/projects` вызывает `useNavigate`, делает selection haptic и переходит на `/tasks/projects/new`.

- [ ] **Step 1: Обновить падающие тесты кнопки и списка**

`app/components/tasks/projects/create-project-button.test.ts` заменить тест на:

```ts
it("renders the active create action", () => {
  const html = renderToStaticMarkup(
    createElement(CreateProjectButton, { onCreate: () => {} }),
  );

  expect(html).toContain("Создать проект");
  expect(html).not.toContain('aria-disabled="true"');
  expect(html).toContain("bg-app-card");
  expect(html).toContain("text-app-accent");
  expect(html).toContain("focus-visible:outline-app-accent");
  expect(html).not.toContain("dark:");
});
```

В `app/components/tasks/projects/projects-view.test.ts`:

- добавить `onCreate: () => undefined` в объект пропсов по умолчанию в `render`;
- заменить тест `"renders the create button as aria-disabled"` на:

```ts
it("renders an active create button", () => {
  const html = render({
    overview: overviewOf(activeProjects(2), []),
  });

  expect(button(html, "Создать проект")).not.toContain(
    'aria-disabled="true"',
  );
});
```

- [ ] **Step 2: Обновить падающий тест route `/tasks/projects`**

В `app/routes/task-projects.test.ts`:

1. В hoisted-состояние добавить `navigate: vi.fn()`.
2. Добавить mock:

```ts
vi.mock("react-router", () => ({
  useNavigate: () => routeState.navigate,
}));
```

3. В интерфейс `ProjectsViewState` добавить `onCreate: () => void`.
4. В `beforeEach` добавить `routeState.navigate.mockClear();`.
5. Добавить тест:

```ts
it("opens project creation with a selection haptic", () => {
  renderRoute();

  routeState.viewProps?.onCreate();

  expect(routeState.selection).toHaveBeenCalledTimes(1);
  expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects/new");
});
```

- [ ] **Step 3: Убедиться, что тесты падают**

Run: `npx vitest run app/components/tasks/projects/create-project-button.test.ts app/components/tasks/projects/projects-view.test.ts app/routes/task-projects.test.ts`
Expected: FAIL — кнопка всё ещё `aria-disabled`, `onCreate` отсутствует, route не переходит.

- [ ] **Step 4: Реализовать кнопку и проп списка**

`app/components/tasks/projects/create-project-button.tsx`:

```tsx
import type { ReactElement } from "react";

export interface CreateProjectButtonProps {
  onCreate: () => void;
}

export function CreateProjectButton({
  onCreate,
}: CreateProjectButtonProps): ReactElement {
  return (
    <button
      className="h-[50px] w-full rounded-[25px] bg-app-card text-[15px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70"
      onClick={onCreate}
      type="button"
    >
      Создать проект
    </button>
  );
}
```

В `ProjectsViewProps` добавить `onCreate: () => void`, деструктурировать и передать в обе кнопки:

```tsx
<CreateProjectButton onCreate={onCreate} />
```

- [ ] **Step 5: Реализовать переход в route `/tasks/projects`**

В `app/routes/task-projects.tsx`:

```tsx
import { useNavigate } from "react-router";
// ...
const navigate = useNavigate();
// ...
function handleCreate() {
  haptics.selection();
  void navigate("/tasks/projects/new");
}
// ...
<ProjectsView
  // ...
  onCreate={handleCreate}
/>
```

- [ ] **Step 6: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/projects/create-project-button.test.ts app/components/tasks/projects/projects-view.test.ts app/routes/task-projects.test.ts`
Expected: PASS.

---

### Task 9: Документация и финальная проверка

**Files:**
- Modify: `AGENTS.md`
- Modify: `docs/agents/features/projects.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/data-and-state.md`
- Modify: `docs/agents/structure.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/specs/2026-11-10-projects-list-archive/spec.md`

**Interfaces:**
- Документация должна совпадать с фактической реализацией: маршрут `/tasks/projects/new`, форма, палитра, иконки, `POST /projects`, кэш, ошибки, возврат, скелетон.

- [ ] **Step 1: Обновить `AGENTS.md`**

- В таблицу «Быстрая карта» добавить `app/lib/projects/project-create.ts`, `app/hooks/use-create-project.ts`, маршрут `/tasks/projects/new` и компоненты создания.
- В инварианты добавить: создание проекта подключено; кнопка «Создать проект» ведёт на `/tasks/projects/new`; `POST /projects`; после успеха replace-переход, toast «Проект создан», вставка в `["projects"]` и `["projects","overview"]`, инвалидация `["projects"]`; `["tasks"]`/`["task-series"]` не трогаются; редактирование по-прежнему `aria-disabled`.
- В раздел проверок добавить `npm test`, `npm run typecheck`, `npm run build` для нового экрана и ручные проверки `/tasks/projects/new`.

- [ ] **Step 2: Обновить `docs/agents/features/projects.md`**

Добавить раздел «Создание проекта»:

- маршрут, вход с `/tasks/projects`, сегменты/нижняя навигация, BackButton;
- предпросмотр, поля, лимиты, обязательность, placeholder и скрытые label;
- 22 иконки и порядок, значение по умолчанию `book`;
- палитра `["colors"]`, состояния и retry, выбор первого активного цвета;
- `POST /projects`, payload, 409 и общие ошибки, pending;
- успех и обновление кэша, replace-переход;
- уход во время pending и mounted guard;
- скелетон `ProjectCreateSkeleton` и SSR.
- В существующих разделах заменить утверждения, что создание не подключено, на «кнопка активна»; пункт «Редактировать» оставить `aria-disabled`.

- [ ] **Step 3: Обновить `docs/agents/ui.md`**

- Добавить геометрию экрана создания: карточка `279px`, поля `50/100px`, карточки цветов/иконок, ячейки `40/35px`, кнопка `50px`.
- Указать `ProjectIconBadge size="large"` (`75×75`, глиф `50×50`).
- Указать кольцо выбранного цвета `app-stroke` и рамку выбранной иконки `app-accent`.

- [ ] **Step 4: Обновить `docs/agents/data-and-state.md`**

- Добавить `createProject` (`POST /projects`) и `useCreateProject`.
- Описать обновление `["projects"]` и `["projects","overview"]`, сортировку вставки, инвалидацию только `["projects"]`, отсутствие инвалидации задач.
- Убрать строку «Создание и редактирование проекта не подключены»; заменить на «создание подключено, редактирование — нет».

- [ ] **Step 5: Обновить `docs/agents/structure.md`**

Добавить:

- `app/components/tasks/projects/project-create-view.tsx`, `project-create-form.tsx`, `project-color-grid.tsx`, `project-icon-grid.tsx`, `project-create-skeleton.tsx`;
- `app/hooks/use-create-project.ts`;
- `app/lib/projects/project-create.ts`;
- `app/lib/colors/color-picker.ts`;
- `app/routes/task-project-create.tsx` (`/tasks/projects/new`).

- [ ] **Step 6: Обновить `docs/agents/qa.md`**

В разделе `/tasks/projects` заменить проверку неактивной кнопки на активную и переход на `/tasks/projects/new`. Добавить раздел `/tasks/projects/new`:

- light/dark, ширины 320/412/448, safe-area, клавиатура;
- предпросмотр, поля, лимиты, скрытые label;
- палитра loading/error/empty/ready, retry, кэш;
- 22 иконки, выбор цвета/иконки, haptics;
- submit, pending, 409 под полем, общая ошибка, сохранение данных;
- успех: replace-переход, toast, карточка сразу в списке;
- BackButton и fallback `/tasks/projects`;
- уход во время pending: запрос завершается, toast/кэш обновляются, принудительного перехода нет;
- SSR: `curl -s http://localhost:3000/tasks/projects/new` содержит только скелетон/публичный meta, без полей и палитры.

- [ ] **Step 7: Добавить пометку в старую спецификацию**

В `docs/specs/2026-11-10-projects-list-archive/spec.md` добавить в начало или в раздел про создание:

```md
> Примечание (2026-11-10): создание проекта реализовано по спецификации
> `docs/specs/2026-11-10-project-creation/spec.md`; кнопка «Создать
> проект» больше не заглушка. Редактирование проекта остаётся вне scope.
```

- [ ] **Step 8: Прогнать полную проверку**

Run: `npm test`
Expected: PASS — все старые и новые тесты.

Run: `npm run typecheck`
Expected: PASS.

Run: `npm run build`
Expected: PASS — SSR-сборка собирается.

- [ ] **Step 9: Проверить SSR и вручную**

- `npm run dev` + `curl -s http://localhost:3000/tasks/projects/new | grep -i "создание проекта"` — в SSR нет формы/полей, только скелетон и публичный meta.
- Пройти ручной чеклист `docs/agents/qa.md` для `/tasks/projects/new` в Telegram (light/dark, 320/412/448, safe-area, клавиатура, BackButton, палитра, 409, pending, успех).
- Проверить, что после успеха карточка проекта сразу видна в списке и пункт «Редактировать» по-прежнему `aria-disabled`.
