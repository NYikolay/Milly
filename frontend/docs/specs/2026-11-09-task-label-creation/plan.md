# Создание метки задачи — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:test-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реализовать создание метки на `/tasks/:id/labels` по фреймам Figma `54:14202`, `54:14481`, `57:9524`, `57:9613`: шторка с названием и цветом, шаг выбора цвета из backend, `POST /labels`, обновление списка `["labels"]` без назначения метки задаче.

**Architecture:** Route `task-labels.tsx` владеет `isCreateOpen` и рендерит `CreateLabelSheet` рядом с нижней навигацией, как `TaskDueSheet` на деталях. `CreateLabelSheet` — одна `BottomSheet` с двумя шагами: форма (`react-hook-form` + `zod`) и список цветов. Палитра грузится через новый `app/lib/colors/` (`GET /color-palette`), создание — через `useCreateLabel` (`POST /labels`), который вставляет метку в кэш `["labels"]`, инвалидирует список, вызывает haptic и toast. Кнопка «Создать метку» в `TaskLabelsView` получает обработчик. Задача и `label_ids` не меняются.

**Tech Stack:** React Router 8 Framework Mode, React 19, TypeScript 5.9 strict, Tailwind CSS 4, TanStack React Query 5, react-hook-form 7, zod 4, Vitest 5 (node, `renderToStaticMarkup`), sonner.

**Spec:** `docs/specs/2026-11-09-task-label-creation/spec.md`

## Global Constraints

- Только токены `app-*`; light/dark через `data-app-theme`, без `dark:` и хардкода hex. Исключение — inline `color.hex` из backend для кружков.
- SSR включён; `useQuery`/`useMutation` только после `AuthGate`; шторка закрыта по умолчанию и не попадает в SSR-разметку.
- Новые зависимости не добавляются.
- Все API-запросы — через `apiRequest`; `fetch` в компонентах не используется.
- Формы — `react-hook-form` + `zod`; ручная валидация не дублируется.
- Палитра: `GET /color-palette`, ключ `["colors"]`, `enabled: open`.
- Создание: `POST /labels` с `{ name, color_id }`; `name` уже обрезан; `color_id` отправляется всегда.
- После успеха: `["labels"]` обновляется и инвалидируется; `["tasks"]`, `["tasks","detail",id]`, `["task-series"]` не трогаются; `PATCH /tasks/{id}` не отправляется.
- Название — 1…60 символов после trim; `409` — ошибка поля «Название», не toast.
- Тексты: «Создание метки», «Выбор цвета метки», «Название *», «Название метки», «Цвет», «Готово», «Создаём…», «Выбрать», «Назад», «Загружаем цвета…», «Не удалось загрузить цвета», «Повторить», «Нет доступных цветов», «Введите название метки», «Название не должно превышать 60 символов», «Метка с таким названием уже есть», «Не удалось создать метку. Попробуйте ещё раз.», «Метка создана».
- TypeScript strict, без `any`; типы — через `import type`; алиас `~/*`.
- Файлы — `kebab-case`, компоненты — `PascalCase`; `default export` только у route-модулей.
- Тесты — Vitest, `app/**/*.test.ts`, среда `node`, без jsdom/Testing Library.
- Линтера нет; `npm run lint` не добавлять.
- Ширины 320/412/448 px, light/dark, safe-area и клавиатура не ломаются.

## Review Focus

- Пустое/пробельное название не отправляется; trim и лимит 60 применяются до запроса.
- Палитра loading/error/empty: «Готово» заблокирована, «Повторить» работает, кэшированные цвета не пропадают при фоновом refetch.
- «Назад» на шаге цвета отбрасывает черновик, «Выбрать» применяет его, крестик сбрасывает всю форму и шаг.
- `409` показывает ошибку под названием и оставляет шторку открытой; прочие ошибки — inline alert и error haptic.
- Успех добавляет метку в `["labels"]` и не меняет метки задачи; повторный `PATCH /tasks/{id}` не уходит.
- Во время pending нет второго запроса и шторка не закрывается.
- Повторное открытие после закрытия начинает с пустого названия, первого цвета и шага формы.

---

### Task 1: Модуль цветов и API создания метки

**Files:**
- Create: `app/lib/colors/types.ts`
- Create: `app/lib/colors/colors-api.ts`
- Create: `app/lib/colors/colors-query.ts`
- Modify: `app/lib/labels/types.ts`
- Modify: `app/lib/projects/types.ts`
- Modify: `app/lib/labels/labels-api.ts`
- Test: `app/lib/colors/colors-api.test.ts`
- Test: `app/lib/colors/colors-query.test.ts`
- Test: `app/lib/labels/labels-api.test.ts`

**Interfaces:**
- Produces:
  - `export interface ColorResponse { id: number; slug: string; name: string; hex: string }`
  - `export interface ColorPaletteResponse { items: ColorResponse[] }`
  - `export async function fetchColorPalette(signal?: AbortSignal): Promise<ColorResponse[]>`
  - `export const COLORS_QUERY_KEY = ["colors"] as const`
  - `export const colorsQueryOptions = queryOptions({...})`
  - `export interface LabelCreateInput { name: string; color_id: number }`
  - `export function createLabel(input: LabelCreateInput, signal?: AbortSignal): Promise<LabelResponse>`
- Consumes: `apiRequest` из `~/lib/api/client`; `LabelResponse` из `~/lib/labels/types`.

- [ ] **Step 1: Написать падающие тесты API и query цветов**

`app/lib/colors/colors-api.test.ts`:

```ts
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
```

`app/lib/colors/colors-query.test.ts`:

```ts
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
```

В `app/lib/labels/labels-api.test.ts` добавить импорт `createLabel` и тест:

```ts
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
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/colors/colors-api.test.ts app/lib/colors/colors-query.test.ts app/lib/labels/labels-api.test.ts`
Expected: FAIL — модулей `colors-api`/`colors-query` нет, `createLabel` не экспортируется.

- [ ] **Step 3: Реализовать модуль цветов и создать API**

`app/lib/colors/types.ts`:

```ts
export interface ColorResponse {
  id: number;
  slug: string;
  name: string;
  hex: string;
}

export interface ColorPaletteResponse {
  items: ColorResponse[];
}
```

`app/lib/colors/colors-api.ts`:

```ts
import { apiRequest } from "~/lib/api/client";

import type { ColorPaletteResponse, ColorResponse } from "./types";

export async function fetchColorPalette(
  signal?: AbortSignal,
): Promise<ColorResponse[]> {
  const response = await apiRequest<ColorPaletteResponse>("/color-palette", {
    signal,
  });

  return response.items;
}
```

`app/lib/colors/colors-query.ts`:

```ts
import { queryOptions } from "@tanstack/react-query";

import { fetchColorPalette } from "./colors-api";

export const COLORS_QUERY_KEY = ["colors"] as const;

export const colorsQueryOptions = queryOptions({
  queryKey: COLORS_QUERY_KEY,
  queryFn: ({ signal }) => fetchColorPalette(signal),
});
```

В `app/lib/labels/types.ts` удалить локальный `ColorResponse`, импортировать его из `~/lib/colors/types` и добавить `LabelCreateInput`:

```ts
import type { ColorResponse } from "~/lib/colors/types";

export interface LabelCreateInput {
  name: string;
  color_id: number;
}

export interface LabelResponse {
  id: number;
  name: string;
  color: ColorResponse;
  created_at: string;
  updated_at: string;
}
```

В `app/lib/projects/types.ts` заменить импорт на `~/lib/colors/types`.

В `app/lib/labels/labels-api.ts` добавить:

```ts
import type { LabelCreateInput, LabelResponse } from "./types";

export function createLabel(
  input: LabelCreateInput,
  signal?: AbortSignal,
): Promise<LabelResponse> {
  return apiRequest<LabelResponse>("/labels", {
    method: "POST",
    body: input,
    signal,
  });
}
```

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/colors app/lib/labels/labels-api.test.ts`
Expected: PASS.

- [ ] **Step 5: Проверить типы**

Run: `npm run typecheck`
Expected: PASS — импорты `ColorResponse` обновлены, `LabelCreateInput` доступен.

---

### Task 2: Чистая модель создания метки

**Files:**
- Create: `app/lib/labels/label-create.ts`
- Test: `app/lib/labels/label-create.test.ts`

**Interfaces:**
- Produces:
  - `export const LABEL_NAME_MAX_LENGTH = 60`
  - `export interface LabelCreateFormValues { name: string }`
  - `export const labelCreateSchema`
  - `export const labelCreateResolver: Resolver<LabelCreateFormValues>`
  - `export type LabelCreateColorState = "loading" | "error" | "empty" | "ready"`
  - `export function getLabelCreateColorState(input: { isPending: boolean; isError: boolean; hasData: boolean; count: number }): LabelCreateColorState`
  - `export function pickInitialColorId(colors: readonly ColorResponse[], currentId: number | null): number | null`
  - `export function insertLabelSorted(labels: readonly LabelResponse[], created: LabelResponse): LabelResponse[]`
  - `export function isLabelCreateSubmittable(input: { name: string; hasColor: boolean; isPending: boolean }): boolean`
  - `export type LabelCreateStep = "form" | "color"`
  - `export interface LabelCreateStepState { step: LabelCreateStep; selectedColorId: number | null; draftColorId: number | null }`
  - `export const initialLabelCreateStepState`
  - `export type LabelCreateStepAction = { type: "sync-colors"; colors: readonly ColorResponse[] } | { type: "open-color"; colorId: number | null } | { type: "select-color"; colorId: number } | { type: "cancel-color" } | { type: "apply-color" } | { type: "reset" }`
  - `export function reduceLabelCreateState(state: LabelCreateStepState, action: LabelCreateStepAction): LabelCreateStepState`
  - `export function getLabelCreateTitle(step: LabelCreateStep): string`
  - `export type LabelCreateErrorResult = { field: "name"; message: string } | { field: null; message: string }`
  - `export function describeLabelCreateError(error: unknown): LabelCreateErrorResult`
- Consumes: `zod`, `Resolver`/`FieldErrors` из `react-hook-form`, `ApiError`/`ApiNetworkError`, `ColorResponse`, `LabelResponse`.

- [ ] **Step 1: Написать падающие тесты модели**

`app/lib/labels/label-create.test.ts`:

```ts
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
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/labels/label-create.test.ts`
Expected: FAIL — модуль `label-create` не существует.

- [ ] **Step 3: Реализовать `app/lib/labels/label-create.ts`**

Сигнатуры и поведение:

```ts
import type { FieldErrors, Resolver } from "react-hook-form";
import { z } from "zod";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";
import type { ColorResponse } from "~/lib/colors/types";

import type { LabelResponse } from "./types";

export const LABEL_NAME_MAX_LENGTH = 60;

export interface LabelCreateFormValues {
  name: string;
}

export const labelCreateSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Введите название метки")
    .max(
      LABEL_NAME_MAX_LENGTH,
      "Название не должно превышать 60 символов",
    ),
});

export const labelCreateResolver: Resolver<LabelCreateFormValues> = async (
  values,
) => {
  const result = labelCreateSchema.safeParse(values);

  if (result.success) {
    return { values: result.data, errors: {} };
  }

  const issue = result.error.issues[0];
  const errors: FieldErrors<LabelCreateFormValues> = {
    name: {
      type: issue?.code ?? "validation",
      message: issue?.message ?? "Введите название метки",
    },
  };

  return { values: {}, errors };
};

export type LabelCreateColorState = "loading" | "error" | "empty" | "ready";

export function getLabelCreateColorState({
  isPending,
  isError,
  hasData,
  count,
}: {
  isPending: boolean;
  isError: boolean;
  hasData: boolean;
  count: number;
}): LabelCreateColorState {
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

export function insertLabelSorted(
  labels: readonly LabelResponse[],
  created: LabelResponse,
): LabelResponse[] {
  const next = labels.filter((label) => label.id !== created.id);
  next.push(created);
  next.sort((left, right) => {
    const byName = left.name
      .toLowerCase()
      .localeCompare(right.name.toLowerCase(), "ru");

    return byName !== 0 ? byName : left.id - right.id;
  });

  return next;
}

export function isLabelCreateSubmittable({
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

export type LabelCreateStep = "form" | "color";

export interface LabelCreateStepState {
  step: LabelCreateStep;
  selectedColorId: number | null;
  draftColorId: number | null;
}

export const initialLabelCreateStepState: LabelCreateStepState = {
  step: "form",
  selectedColorId: null,
  draftColorId: null,
};

export type LabelCreateStepAction =
  | { type: "sync-colors"; colors: readonly ColorResponse[] }
  | { type: "open-color"; colorId: number | null }
  | { type: "select-color"; colorId: number }
  | { type: "cancel-color" }
  | { type: "apply-color" }
  | { type: "reset" };

export function reduceLabelCreateState(
  state: LabelCreateStepState,
  action: LabelCreateStepAction,
): LabelCreateStepState {
  switch (action.type) {
    case "sync-colors": {
      const selectedColorId = pickInitialColorId(
        action.colors,
        state.selectedColorId,
      );
      const draftColorId =
        state.step === "color"
          ? pickInitialColorId(action.colors, state.draftColorId)
          : state.draftColorId;

      return { ...state, selectedColorId, draftColorId };
    }
    case "open-color":
      return {
        ...state,
        step: "color",
        draftColorId: action.colorId,
      };
    case "select-color":
      return { ...state, draftColorId: action.colorId };
    case "cancel-color":
      return { ...state, step: "form", draftColorId: null };
    case "apply-color":
      return {
        ...state,
        step: "form",
        selectedColorId: state.draftColorId ?? state.selectedColorId,
        draftColorId: null,
      };
    case "reset":
      return initialLabelCreateStepState;
  }
}

export function getLabelCreateTitle(step: LabelCreateStep): string {
  return step === "color" ? "Выбор цвета метки" : "Создание метки";
}

export type LabelCreateErrorResult =
  | { field: "name"; message: string }
  | { field: null; message: string };

const NETWORK_COPY =
  "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.";
const VALIDATION_COPY =
  "Проверьте название и цвет метки и попробуйте ещё раз.";
const RATE_LIMITED_COPY = "Слишком много запросов. Попробуйте позже.";
const SERVICE_UNAVAILABLE_COPY =
  "Сервис временно недоступен. Попробуйте ещё раз.";
const GENERIC_COPY = "Не удалось создать метку. Попробуйте ещё раз.";
const DUPLICATE_NAME_COPY = "Метка с таким названием уже есть";

export function describeLabelCreateError(
  error: unknown,
): LabelCreateErrorResult {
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

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/labels/label-create.test.ts`
Expected: PASS.

---

### Task 3: Toast и мутация создания метки

**Files:**
- Create: `app/lib/labels/label-toasts.ts`
- Create: `app/hooks/use-create-label.ts`
- Test: `app/lib/labels/label-toasts.test.ts`
- Test: `app/hooks/use-create-label.test.ts`

**Interfaces:**
- Produces:
  - `export const LABEL_CREATED_TOAST_MESSAGE = "Метка создана"`
  - `export function showLabelCreatedToast(): void`
  - `export interface CreateLabelMutationOptions { mutationFn: (input: LabelCreateInput) => Promise<LabelResponse>; onSuccess: (created: LabelResponse) => void; onError: (error: Error) => void }`
  - `export function createCreateLabelMutationOptions({ queryClient, haptics, onCreated, onError }: { queryClient: QueryClient; haptics: TelegramHaptics; onCreated: (created: LabelResponse) => void; onError: (error: Error) => void }): CreateLabelMutationOptions`
  - `export function useCreateLabel(options: { onCreated: (created: LabelResponse) => void; onError: (error: Error) => void }): UseMutationResult<LabelResponse, Error, LabelCreateInput>`
- Consumes: `createLabel`, `LABELS_QUERY_KEY`, `insertLabelSorted`, `showLabelCreatedToast`, `useTelegram`, `useQueryClient`, `useMutation`.

- [ ] **Step 1: Написать падающие тесты toast и мутации**

`app/lib/labels/label-toasts.test.ts`:

```ts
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
```

`app/hooks/use-create-label.test.ts`:

```ts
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
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/labels/label-toasts.test.ts app/hooks/use-create-label.test.ts`
Expected: FAIL — модулей и хука нет.

- [ ] **Step 3: Реализовать toast и хук**

`app/lib/labels/label-toasts.ts`:

```ts
import { toast } from "sonner";

export const LABEL_CREATED_TOAST_MESSAGE = "Метка создана";

export function showLabelCreatedToast(): void {
  toast.success(LABEL_CREATED_TOAST_MESSAGE);
}
```

`app/hooks/use-create-label.ts`:

```ts
import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { insertLabelSorted } from "~/lib/labels/label-create";
import { createLabel } from "~/lib/labels/labels-api";
import { showLabelCreatedToast } from "~/lib/labels/label-toasts";
import { LABELS_QUERY_KEY } from "~/lib/labels/labels-query";
import type {
  LabelCreateInput,
  LabelResponse,
} from "~/lib/labels/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface CreateLabelMutationOptions {
  mutationFn: (input: LabelCreateInput) => Promise<LabelResponse>;
  onSuccess: (created: LabelResponse) => void;
  onError: (error: Error) => void;
}

export function createCreateLabelMutationOptions({
  queryClient,
  haptics,
  onCreated,
  onError,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onCreated: (created: LabelResponse) => void;
  onError: (error: Error) => void;
}): CreateLabelMutationOptions {
  return {
    mutationFn: (input) => createLabel(input),
    onSuccess: (created) => {
      queryClient.setQueryData<LabelResponse[]>(
        LABELS_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertLabelSorted(current, created),
      );
      void queryClient.invalidateQueries({ queryKey: LABELS_QUERY_KEY });
      haptics.notification("success");
      showLabelCreatedToast();
      onCreated(created);
    },
    onError: (error) => {
      haptics.notification("error");
      onError(error);
    },
  };
}

export function useCreateLabel({
  onCreated,
  onError,
}: {
  onCreated: (created: LabelResponse) => void;
  onError: (error: Error) => void;
}): UseMutationResult<LabelResponse, Error, LabelCreateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError,
    }),
  );
}
```

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/labels/label-toasts.test.ts app/hooks/use-create-label.test.ts`
Expected: PASS.

---

### Task 4: Компоненты формы и выбора цвета

**Files:**
- Create: `app/components/tasks/labels/create-label-form.tsx`
- Create: `app/components/tasks/labels/label-color-step.tsx`
- Test: `app/components/tasks/labels/create-label-form.test.ts`
- Test: `app/components/tasks/labels/label-color-step.test.ts`

**Interfaces:**
- `CreateLabelForm`:
  - Props: `form: UseFormReturn<LabelCreateFormValues>`, `colorState: LabelCreateColorState`, `selectedColor: ColorResponse | null`, `isPending: boolean`, `serverNameError: string | null`, `formError: string | null`, `onNameChange: () => void`, `onOpenColor: () => void`, `onRetryPalette: () => void`, `onSubmit: FormEventHandler<HTMLFormElement>`.
- `LabelColorStep`:
  - Props: `colorState: LabelCreateColorState`, `colors: readonly ColorResponse[]`, `selectedId: number | null`, `onRetry: () => void`, `onSelect: (colorId: number) => void`, `onApply: () => void`.

- [ ] **Step 1: Написать падающие тесты формы**

`app/components/tasks/labels/create-label-form.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import {
  labelCreateResolver,
  type LabelCreateFormValues,
} from "~/lib/labels/label-create";

import {
  CreateLabelForm,
  type CreateLabelFormProps,
} from "./create-label-form";

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

type HarnessProps = Omit<Partial<CreateLabelFormProps>, "form"> & {
  initialName?: string;
};

function Harness(props: HarnessProps) {
  const { initialName = "", ...rest } = props;
  const form = useForm<LabelCreateFormValues>({
    defaultValues: { name: initialName },
    resolver: labelCreateResolver,
  });

  return createElement(CreateLabelForm, {
    form,
    colorState: "ready",
    selectedColor: RED,
    isPending: false,
    serverNameError: null,
    formError: null,
    onNameChange: () => {},
    onOpenColor: () => {},
    onRetryPalette: () => {},
    onSubmit: () => {},
    ...rest,
  });
}

function render(props: HarnessProps = {}): string {
  return renderToStaticMarkup(createElement(Harness, props));
}

describe("CreateLabelForm", () => {
  it("renders the name field, color row and submit button", () => {
    const html = render({ initialName: "Срочно" });

    expect(html).toContain("Название *");
    expect(html).toContain('placeholder="Название метки"');
    expect(html).toContain('maxlength="60"');
    expect(html).toContain('aria-required="true"');
    expect(html).toContain("Цвет");
    expect(html).toContain("Красный");
    expect(html).toContain("#DC2626");
    expect(html).toContain("chevron-right.svg");
    expect(html).toContain("Готово");
  });

  it("disables submit for an empty name", () => {
    const html = render();

    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("enables submit for a non-empty name and a ready color", () => {
    const html = render({ initialName: "Срочно" });

    expect(html).not.toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/,
    );
  });

  it("renders the palette loading state", () => {
    const html = render({
      initialName: "Срочно",
      colorState: "loading",
      selectedColor: null,
    });

    expect(html).toContain("Загружаем цвета…");
    expect(html).not.toContain("chevron-right.svg");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the palette error with retry", () => {
    const html = render({
      colorState: "error",
      selectedColor: null,
    });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the empty palette state", () => {
    const html = render({
      colorState: "empty",
      selectedColor: null,
    });

    expect(html).toContain("Нет доступных цветов");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the server name error", () => {
    const html = render({
      serverNameError: "Метка с таким названием уже есть",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Метка с таким названием уже есть");
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain("aria-describedby");
  });

  it("renders the generic submit error", () => {
    const html = render({
      formError: "Не удалось создать метку. Попробуйте ещё раз.",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось создать метку. Попробуйте ещё раз.");
  });

  it("shows the pending label and disables submit", () => {
    const html = render({ initialName: "Срочно", isPending: true });

    expect(html).toContain("Создаём…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создаём…<\/button>/);
  });

  it("uses app tokens and no dark variants", () => {
    const html = render({ initialName: "Срочно" });

    expect(html).toContain("app-card");
    expect(html).toContain("app-stroke");
    expect(html).toContain("app-accent");
    expect(html).not.toContain("dark:");
  });
});
```

- [ ] **Step 2: Написать падающие тесты шага цвета**

`app/components/tasks/labels/label-color-step.test.ts`:

```tsx
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";

import {
  LabelColorStep,
  type LabelColorStepProps,
} from "./label-color-step";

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

function render(props: Partial<LabelColorStepProps> = {}): string {
  return renderToStaticMarkup(
    createElement(LabelColorStep, {
      colorState: "ready",
      colors: [RED, BLUE],
      selectedId: RED.id,
      onRetry: () => {},
      onSelect: () => {},
      onApply: () => {},
      ...props,
    }),
  );
}

describe("LabelColorStep", () => {
  it("renders a radiogroup with the backend colors", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Цвета метки"');
    expect(html.match(/role="radio"/g)).toHaveLength(2);
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain("Красный");
    expect(html).toContain("Синий");
    expect(html).toContain("#DC2626");
    expect(html).toContain("#2563EB");
    expect(html).toContain("check.svg");
  });

  it("renders dividers only between rows", () => {
    const html = render();

    expect(html.match(/border-b border-app-stroke/g)).toHaveLength(1);
  });

  it("renders the apply button", () => {
    const html = render();

    expect(html).toContain("Выбрать");
    expect(html).not.toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Выбрать<\/button>/,
    );
  });

  it("disables apply without a selected color", () => {
    const html = render({ selectedId: null });

    expect(html).toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Выбрать<\/button>/,
    );
  });

  it("renders the loading state", () => {
    const html = render({ colorState: "loading", colors: [] });

    expect(html).toContain("Загружаем цвета…");
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-live="polite"');
    expect(html).not.toContain('role="radiogroup"');
    expect(html).toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Выбрать<\/button>/,
    );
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
});
```

- [ ] **Step 3: Убедиться, что тесты падают**

Run: `npx vitest run app/components/tasks/labels/create-label-form.test.ts app/components/tasks/labels/label-color-step.test.ts`
Expected: FAIL — компонентов нет.

- [ ] **Step 4: Реализовать `create-label-form.tsx`**

Требования к разметке:

- корень `<form className="flex flex-1 flex-col" noValidate onSubmit={onSubmit}>`;
- группа названия (`flex flex-col gap-[5px]`):
  - `label` `htmlFor={nameId}`, `className="text-[13px] leading-[1.4] text-app-text"`, текст «Название *»;
  - `Controller` для `name`; input с классами:
    `h-[52px] w-full rounded-[25px] border border-app-stroke bg-app-card px-[15px] text-[15px] leading-[1.3] text-app-text outline-none placeholder:text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent`;
  - `aria-invalid={nameError ? true : undefined}`,
    `aria-describedby={nameError ? nameErrorId : undefined}`,
    `aria-required="true"`, `autoComplete="off"`,
    `maxLength={LABEL_NAME_MAX_LENGTH}`, `placeholder="Название метки"`,
    `type="text"`;
  - `onChange` вызывает `field.onChange(event)` и `onNameChange()`;
  - ошибка под полем: `<p className="text-[13px] leading-[1.4] text-app-destructive" id={nameErrorId} role="alert">{nameError}</p>`.
- группа цвета (`mt-[15px] flex flex-col gap-[5px]`):
  - подпись «Цвет» `13px/1.4 app-text`;
  - кнопка `type="button"` `aria-label="Выбрать цвет"`, `disabled={colorState !== "ready" || isPending}`, классы
    `flex h-[52px] w-full items-center gap-[10px] text-left transition-opacity active:opacity-70 disabled:opacity-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent`;
  - кружок `<span aria-hidden="true" className="size-[18px] shrink-0 rounded-full bg-app-track" style={selectedColor ? { backgroundColor: selectedColor.hex } : undefined} />`;
  - текст: `colorState === "ready" && selectedColor ? selectedColor.name : colorState === "loading" ? "Загружаем цвета…" : colorState === "error" ? "Не удалось загрузить цвета" : "Нет доступных цветов"`, классы `min-w-0 flex-1 truncate text-[15px] leading-[1.3] text-app-text`;
  - `AssetIcon` `chevron-right.svg` `size-6 shrink-0 text-app-text-secondary` только при `colorState === "ready"`;
  - при `colorState === "error"` под кнопкой текстовая кнопка «Повторить» с `onClick={onRetryPalette}`.
- общая ошибка (`formError`): `<p className="mt-[15px] text-[13px] leading-[1.4] text-app-destructive" role="alert">{formError}</p>`.
- кнопка: `<div className="mt-auto pt-[15px]"><BottomSheetPrimaryAction aria-busy={isPending || undefined} disabled={!canSubmit} type="submit">{isPending ? "Создаём…" : "Готово"}</BottomSheetPrimaryAction></div>`.
- `canSubmit = isLabelCreateSubmittable({ name, hasColor: colorState === "ready" && selectedColor !== null, isPending })`;
  `name = form.watch("name")`.

- [ ] **Step 5: Реализовать `label-color-step.tsx`**

Требования к разметке:

- корень `<div className="flex flex-1 flex-col">`.
- `loading`:
  `<p aria-live="polite" className="text-[15px] leading-[1.3] text-app-text-secondary" role="status">Загружаем цвета…</p>`.
- `error`:
  `<div className="flex flex-col items-start gap-[10px]"><p className="text-[15px] leading-[1.3] text-app-text-secondary" role="alert">Не удалось загрузить цвета</p><button className="text-[13px] font-semibold text-app-accent transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent" onClick={onRetry} type="button">Повторить</button></div>`.
- `empty`:
  `<p className="text-[15px] leading-[1.3] text-app-text-secondary">Нет доступных цветов</p>`.
- `ready`:
  `<ul aria-label="Цвета метки" className="flex flex-col gap-[5px]" role="radiogroup">` + `<li>` rows;
  row button:
  `flex h-[52px] w-full items-center gap-[15px] text-left transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent`, `aria-checked={isSelected}`, `role="radio"`, `onClick={() => onSelect(color.id)}`, `type="button"`;
  check: if selected `<AssetIcon className="size-6 shrink-0 text-app-accent" src={checkIcon} />`, else `<span aria-hidden="true" className="size-6 shrink-0" />`;
  content: `<span className={cn("flex h-full min-w-0 flex-1 items-center gap-[10px]", index < colors.length - 1 && "border-b border-app-stroke")}>` with circle and name;
  circle: `<span aria-hidden="true" className="size-[18px] shrink-0 rounded-full" style={{ backgroundColor: color.hex }} />`;
  name: `<span className="min-w-0 flex-1 truncate text-[15px] leading-[1.3] text-app-text">{color.name}</span>`.
- кнопка:
  `<div className="mt-auto pt-[15px]"><BottomSheetPrimaryAction disabled={selectedId === null} onClick={onApply}>Выбрать</BottomSheetPrimaryAction></div>`.

- [ ] **Step 6: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/labels/create-label-form.test.ts app/components/tasks/labels/label-color-step.test.ts`
Expected: PASS.

---

### Task 5: Контейнер шторки создания метки

**Files:**
- Create: `app/components/tasks/labels/create-label-sheet.tsx`
- Test: `app/components/tasks/labels/create-label-sheet.test.ts`

**Interfaces:**
- `CreateLabelSheet`:
  - Props: `open: boolean`, `onOpenChange: (open: boolean) => void`.
  - Uses `useReducer(reduceLabelCreateState, initialLabelCreateStepState)`, `useForm`, `useQuery`, `useCreateLabel`, `useTelegram`.
  - Renders one `BottomSheet`; on the form step renders `CreateLabelForm`; on the color step renders `LabelColorStep`.
  - `onCreated` → close and reset; `onError` → `describeLabelCreateError` → field/общая ошибка.
  - `handleOpenChange(false)` сбрасывает форму, шаг, цвета и ошибки; при `mutation.isPending` закрытие игнорируется.
- Consumes: `colorsQueryOptions`, `useCreateLabel`, `CreateLabelForm`, `LabelColorStep`, `label-create` helpers.

- [ ] **Step 1: Написать падающий тест контейнера**

`app/components/tasks/labels/create-label-sheet.test.ts`:

```tsx
import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import type { LabelResponse } from "~/lib/labels/types";

import {
  CreateLabelSheet,
  type CreateLabelSheetProps,
} from "./create-label-sheet";

const sheet = vi.hoisted(() => ({
  open: false,
  title: "",
  onBack: undefined as (() => void) | undefined,
  expanded: false,
  showCloseButton: false,
  swipeToClose: false,
  panelAnimateLayout: false,
  bodyClassName: "",
  enabled: undefined as boolean | undefined,
  mutate: vi.fn(),
  isPending: false,
  createOptions: undefined as
    | {
        onCreated: (created: LabelResponse) => void;
        onError: (error: Error) => void;
      }
    | undefined,
}));

const palette = vi.hoisted(() => ({
  state: undefined as
    | {
        data: ColorResponse[] | undefined;
        isPending: boolean;
        isError: boolean;
        refetch: () => void;
      }
    | undefined,
}));

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: (options: { enabled: boolean }) => {
    sheet.enabled = options.enabled;
    return palette.state;
  },
}));

vi.mock("~/hooks/use-create-label", () => ({
  useCreateLabel: (options: {
    onCreated: (created: LabelResponse) => void;
    onError: (error: Error) => void;
  }) => {
    sheet.createOptions = options;
    return { mutate: sheet.mutate, isPending: sheet.isPending };
  },
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      impact: () => {},
      notification: () => {},
      selection: () => {},
    },
  }),
}));

vi.mock("~/components/ui/bottom-sheet", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/ui/bottom-sheet")
  >();

  return {
    ...actual,
    BottomSheet: (props: {
      open: boolean;
      title: string;
      onBack?: () => void;
      expanded?: boolean;
      showCloseButton?: boolean;
      swipeToClose?: boolean;
      panelAnimateLayout?: boolean;
      bodyClassName?: string;
      children: ReactNode;
    }) => {
      sheet.open = props.open;
      sheet.title = props.title;
      sheet.onBack = props.onBack;
      sheet.expanded = props.expanded === true;
      sheet.showCloseButton = props.showCloseButton === true;
      sheet.swipeToClose = props.swipeToClose === true;
      sheet.panelAnimateLayout = props.panelAnimateLayout === true;
      sheet.bodyClassName = props.bodyClassName ?? "";

      return createElement("div", null, props.children);
    },
  };
});

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

function render(props: Partial<CreateLabelSheetProps> = {}): string {
  return renderToStaticMarkup(
    createElement(CreateLabelSheet, {
      open: true,
      onOpenChange: () => {},
      ...props,
    }),
  );
}

describe("CreateLabelSheet", () => {
  it("configures the form step as a compact swipeable sheet", () => {
    palette.state = {
      data: [RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };

    const html = render();

    expect(sheet.open).toBe(true);
    expect(sheet.title).toBe("Создание метки");
    expect(sheet.onBack).toBeUndefined();
    expect(sheet.expanded).toBe(false);
    expect(sheet.showCloseButton).toBe(true);
    expect(sheet.swipeToClose).toBe(true);
    expect(sheet.panelAnimateLayout).toBe(true);
    expect(sheet.bodyClassName).toBe("p-[15px]");
    expect(sheet.enabled).toBe(true);
    expect(sheet.createOptions).toBeDefined();
    expect(html).toContain("Название *");
    expect(html).toContain("Красный");
    expect(html).toContain("Готово");
  });

  it("keeps the palette query disabled while closed", () => {
    palette.state = {
      data: [RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };

    render({ open: false });

    expect(sheet.open).toBe(false);
    expect(sheet.enabled).toBe(false);
  });

  it("renders the palette loading state", () => {
    palette.state = {
      data: undefined,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    };

    const html = render();

    expect(html).toContain("Загружаем цвета…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the palette error state", () => {
    palette.state = {
      data: undefined,
      isPending: false,
      isError: true,
      refetch: vi.fn(),
    };

    const html = render();

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
  });

  it("passes the created callback and error callback to the mutation", () => {
    palette.state = {
      data: [RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };

    render();

    expect(sheet.createOptions?.onCreated).toBeTypeOf("function");
    expect(sheet.createOptions?.onError).toBeTypeOf("function");
  });
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `npx vitest run app/components/tasks/labels/create-label-sheet.test.ts`
Expected: FAIL — компонента нет.

- [ ] **Step 3: Реализовать `create-label-sheet.tsx`**

Структура:

```tsx
import { useEffect, useReducer, useState } from "react";
import type { ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";

import { BottomSheet } from "~/components/ui/bottom-sheet";
import { useCreateLabel } from "~/hooks/use-create-label";
import { colorsQueryOptions } from "~/lib/colors/colors-query";
import type { ColorResponse } from "~/lib/colors/types";
import {
  describeLabelCreateError,
  getLabelCreateColorState,
  getLabelCreateTitle,
  initialLabelCreateStepState,
  labelCreateResolver,
  reduceLabelCreateState,
  type LabelCreateFormValues,
} from "~/lib/labels/label-create";
import { useTelegram } from "~/providers/telegram-provider";

import { CreateLabelForm } from "./create-label-form";
import { LabelColorStep } from "./label-color-step";

const EMPTY_COLORS: readonly ColorResponse[] = [];

export interface CreateLabelSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateLabelSheet({
  open,
  onOpenChange,
}: CreateLabelSheetProps): ReactElement {
  const { haptics } = useTelegram();
  const paletteQuery = useQuery({
    ...colorsQueryOptions,
    enabled: open,
  });
  const colors = paletteQuery.data ?? EMPTY_COLORS;
  const colorState = getLabelCreateColorState({
    isPending: paletteQuery.isPending,
    isError: paletteQuery.isError,
    hasData: paletteQuery.data !== undefined,
    count: colors.length,
  });
  const [stepState, dispatch] = useReducer(
    reduceLabelCreateState,
    initialLabelCreateStepState,
  );
  const [serverNameError, setServerNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<LabelCreateFormValues>({
    defaultValues: { name: "" },
    mode: "onChange",
    resolver: labelCreateResolver,
  });
  const mutation = useCreateLabel({
    onCreated: () => closeSheet(),
    onError: (error) => {
      const result = describeLabelCreateError(error);

      if (result.field === "name") {
        setServerNameError(result.message);
        return;
      }

      setFormError(result.message);
    },
  });
  const selectedColorId =
    stepState.selectedColorId ?? colors[0]?.id ?? null;
  const selectedColor =
    colors.find((color) => color.id === selectedColorId) ?? null;
  const isColorStep = stepState.step === "color";

  useEffect(() => {
    if (open) {
      dispatch({ type: "sync-colors", colors });
    }
  }, [open, colors]);

  function closeSheet() {
    form.reset();
    dispatch({ type: "reset" });
    setServerNameError(null);
    setFormError(null);
    onOpenChange(false);
  }

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen && mutation.isPending) {
      return;
    }

    if (!nextOpen) {
      closeSheet();
      return;
    }

    onOpenChange(true);
  }

  function handleNameChange() {
    setServerNameError(null);
    setFormError(null);
  }

  function handleOpenColor() {
    if (colorState !== "ready" || mutation.isPending) {
      return;
    }

    haptics.selection();
    dispatch({ type: "open-color", colorId: selectedColorId });
  }

  function handleSelectColor(colorId: number) {
    haptics.selection();
    dispatch({ type: "select-color", colorId });
  }

  function handleCancelColor() {
    haptics.selection();
    dispatch({ type: "cancel-color" });
  }

  function handleApplyColor() {
    if (stepState.draftColorId === null) {
      return;
    }

    haptics.selection();
    dispatch({ type: "apply-color" });
  }

  function handleSubmit(values: LabelCreateFormValues) {
    if (colorState !== "ready" || selectedColorId === null) {
      return;
    }

    setServerNameError(null);
    setFormError(null);
    mutation.mutate({
      name: values.name,
      color_id: selectedColorId,
    });
  }

  return (
    <BottomSheet
      bodyClassName="p-[15px]"
      expanded={isColorStep}
      onBack={isColorStep ? handleCancelColor : undefined}
      onOpenChange={handleOpenChange}
      open={open}
      panelAnimateLayout
      showCloseButton
      swipeToClose
      title={getLabelCreateTitle(stepState.step)}
    >
      {isColorStep ? (
        <LabelColorStep
          colorState={colorState}
          colors={colors}
          onApply={handleApplyColor}
          onRetry={() => void paletteQuery.refetch()}
          onSelect={handleSelectColor}
          selectedId={stepState.draftColorId}
        />
      ) : (
        <CreateLabelForm
          colorState={colorState}
          form={form}
          formError={formError}
          isPending={mutation.isPending}
          onNameChange={handleNameChange}
          onOpenColor={handleOpenColor}
          onRetryPalette={() => void paletteQuery.refetch()}
          onSubmit={form.handleSubmit(handleSubmit)}
          selectedColor={selectedColor}
          serverNameError={serverNameError}
        />
      )}
    </BottomSheet>
  );
}
```

- [ ] **Step 4: Убедиться, что тест проходит**

Run: `npx vitest run app/components/tasks/labels/create-label-sheet.test.ts`
Expected: PASS.

---

### Task 6: Подключение к экрану меток

**Files:**
- Modify: `app/components/tasks/labels/task-labels-view.tsx`
- Modify: `app/components/tasks/labels/task-labels-view.test.ts`
- Modify: `app/routes/task-labels.tsx`
- Modify: `app/routes/task-labels.test.ts`

**Interfaces:**
- `TaskLabelsView` получает `onCreateLabel: () => void`; кнопка «Создать метку» вызывает его.
- Route добавляет `isCreateOpen`, `handleCreateOpenChange`, `CreateLabelSheet` и передаёт `onCreateLabel`.
- Consumes: `CreateLabelSheet`, `haptics.selection`.

- [ ] **Step 1: Обновить тесты view и route (падающие)**

В `app/components/tasks/labels/task-labels-view.test.ts`:
- в `render` добавить `onCreateLabel: () => {}` в пропсы;
- добавить тест:

```ts
it("keeps the create button available in every state", () => {
  expect(render()).toContain("Создать метку");
  expect(render({ labels: [] })).toContain("Создать метку");
  expect(render({ labels: [], isLabelsLoading: true })).toContain(
    "Создать метку",
  );
  expect(render({ labels: [], isLabelsError: true })).toContain(
    "Создать метку",
  );
});
```

В `app/routes/task-labels.test.ts`:
- добавить в `LabelsViewState` поле `onCreateLabel: () => void`;
- добавить в `routeState`:

```ts
createSheet: undefined as
  | { open: boolean; onOpenChange: (open: boolean) => void }
  | undefined,
```

- добавить мок:

```ts
vi.mock("~/components/tasks/labels/create-label-sheet", () => ({
  CreateLabelSheet: (props: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
  }) => {
    routeState.createSheet = props;
    return createElement("div", null, "CREATE_LABEL_SHEET");
  },
}));
```

- в `beforeEach` сбросить `routeState.createSheet = undefined;`
- добавить тест:

```ts
it("renders the create label sheet closed and wires the create handler", () => {
  renderRoute();

  expect(routeState.createSheet?.open).toBe(false);
  expect(typeof routeState.viewProps?.onCreateLabel).toBe("function");
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/components/tasks/labels/task-labels-view.test.ts app/routes/task-labels.test.ts`
Expected: FAIL — у view нет пропа `onCreateLabel`, route не рендерит шторку.

- [ ] **Step 3: Обновить `TaskLabelsView`**

Добавить в `TaskLabelsViewProps`:

```ts
onCreateLabel: () => void;
```

Добавить в деструктуризацию `onCreateLabel` и повесить `onClick={onCreateLabel}` на кнопку «Создать метку». Остальная разметка не меняется.

- [ ] **Step 4: Обновить route `task-labels.tsx`**

- Импортировать `useState` и `CreateLabelSheet`.
- Добавить состояние:

```ts
const [isCreateOpen, setIsCreateOpen] = useState(false);
```

- Добавить обработчик:

```ts
function handleCreateOpenChange(open: boolean) {
  setIsCreateOpen(open);
  if (open) haptics.selection();
}
```

- Передать в view:

```tsx
onCreateLabel={() => handleCreateOpenChange(true)}
```

- Отрисовывать шторку после `BottomNavigationDock`:

```tsx
<CreateLabelSheet
  onOpenChange={handleCreateOpenChange}
  open={isCreateOpen}
/>
```

- [ ] **Step 5: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/labels/task-labels-view.test.ts app/routes/task-labels.test.ts app/components/tasks/labels/create-label-sheet.test.ts`
Expected: PASS.

- [ ] **Step 6: Проверить типы**

Run: `npm run typecheck`
Expected: PASS.

---

### Task 7: Документация и финальная проверка

**Files:**
- Modify: `AGENTS.md`
- Modify: `docs/agents/features/task-labels.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/data-and-state.md`
- Modify: `docs/agents/structure.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/specs/2026-11-09-task-labels/spec.md`

**Interfaces:**
- Consumes: реализованные API, хук, шторка и тексты.

- [ ] **Step 1: Обновить `AGENTS.md`**

- В быстрой карте добавить:
  - `app/lib/colors/` — `GET /color-palette`, ключ `["colors"]`;
  - `app/hooks/use-create-label.ts` — `POST /labels`, кэш `["labels"]`;
  - `app/components/tasks/labels/` — `create-label-sheet`, `create-label-form`, `label-color-step`.
- В инвариантах заменить «кнопка «Создать метку» пока ничего не делает» на:
  - кнопка «Создать метку» на `/tasks/:id/labels` открывает `CreateLabelSheet`;
  - форма: название 1…60 после trim, цвет из `GET /color-palette`;
  - `POST /labels` с `{ name, color_id }`; `409` — ошибка поля;
  - успех инвалидирует `["labels"]`, не меняет задачу и не отправляет `PATCH`;
  - созданная метка не назначается задаче автоматически.
- В разделе проверок оставить `npm test`, `npm run typecheck`, `npm run build`; для UI — SSR/Telegram.

- [ ] **Step 2: Обновить `docs/agents/features/task-labels.md`**

- Заменить описание кнопки-заглушки на сценарий создания.
- Добавить раздел «Создание метки»:
  - точка входа, `CreateLabelSheet`, шаги «форма»/«цвет»;
  - валидация и тексты;
  - `GET /color-palette`, состояния палитры;
  - `POST /labels`, `409`, общие ошибки;
  - успех: haptic, toast, `["labels"]`, без `PATCH /tasks`;
  - сброс при закрытии;
  - темы/доступность.

- [ ] **Step 3: Обновить остальные `docs/agents/`**

- `ui.md`: кнопка «Создать метку» больше не заглушка; добавить поле ввода 52px/25px, строку цвета, `radiogroup` цветов, `check.svg`, `chevron-right.svg`.
- `data-and-state.md`: добавить `["colors"]`, `colorsQueryOptions`, `createLabel`, `useCreateLabel`, правило «создание метки не меняет задачу».
- `structure.md`: добавить `app/lib/colors/`, `app/components/tasks/labels/create-label-*.tsx`, `label-color-step.tsx`, `app/hooks/use-create-label.ts`.
- `qa.md`: добавить раздел «Создание метки» с проверками:
  - открытие/закрытие, фокус, клавиатура;
  - пустое имя, 60/61 символ, trim;
  - палитра light/dark, загрузка/ошибка/пусто/повтор;
  - «Назад»/«Выбрать»/крестик;
  - успех, `409`, 5xx/network;
  - метка появляется в списке, задача не меняется;
  - ширины 320/412/448, safe-area, Telegram.

- [ ] **Step 4: Добавить пометку в старую спецификацию**

В начало `docs/specs/2026-11-09-task-labels/spec.md` после metadata добавить:

```markdown
> Примечание (2026-11-09): создание метки и экраны выбора цвета теперь
> реализуются по спецификации
> `docs/specs/2026-11-09-task-label-creation/spec.md`; кнопка «Создать
> метку» больше не заглушка. Остальные требования этого документа
> сохраняются.
```

- [ ] **Step 5: Полный прогон тестов**

Run: `npm test`
Expected: PASS, все существующие и новые тесты.

- [ ] **Step 6: Typecheck**

Run: `npm run typecheck`
Expected: PASS.

- [ ] **Step 7: Production-сборка**

Run: `npm run build`
Expected: PASS.

- [ ] **Step 8: Проверить SSR-ответ**

Запустить `npm run dev` (или `npm start` после сборки) и выполнить:

```bash
curl -s http://localhost:5173/tasks/1/labels | grep -E "Выбор меток|Создать метку|Создание метки" || true
```

Expected: SSR-ответ не падает; «Создание метки» не появляется в
начальной разметке (шторка закрыта), «Выбор меток»/«Создать метку»
могут зависеть от авторизации. Дополнительно открыть экран в браузере
после `AuthGate`.

- [ ] **Step 9: Ручная проверка**

Проверить по `docs/agents/qa.md`:

- light/dark;
- ширины 320/412/448 px;
- safe-area и клавиатура;
- Telegram Mini App;
- создание метки, `409`, отмена, повторное открытие;
- отсутствие `PATCH /tasks/{id}` после создания (Network).

---

## Self-Review

- **Spec coverage:** FR-1 → Task 5, Task 6; FR-2 → Task 1, Task 3;
  FR-3 → Task 2, Task 4; FR-4 → Task 2, Task 4, Task 5; FR-5 → Task 3,
  Task 5; FR-6 → Task 4, Task 5; FR-7 → Task 1–Task 7.
- **Step scan:** каждый шаг содержит либо тест с точными assert-ами,
  либо сигнатуру/разметку с конкретными значениями; нет шагов «сделать
  красиво» или «добавить валидацию».
- **Type consistency:** `ColorResponse` переносится один раз в
  `app/lib/colors/types.ts`; `LabelCreateInput` использует `color_id`;
  `CreateLabelSheet` передаёт `onCreated`/`onError` в `useCreateLabel`;
  `CreateLabelForm` и `LabelColorStep` используют общий
  `LabelCreateColorState`.
- **Review Focus:** пустое имя и 60 символов покрыты тестами resolver и
  `isLabelCreateSubmittable`; состояния палитры — `getLabelCreateColorState`
  и компонентные тесты; «Назад»/«Выбрать»/reset — тесты редьюсера;
  `409`/общие ошибки — `describeLabelCreateError`; успех без `PATCH` —
  тест `use-create-label`; повторное открытие — редьюсер reset и
  компонентный тест закрытой шторки.
- **Proportion:** план описывает интерфейсы, тесты и ключевую разметку;
  полные тела компонентов не переписаны, кроме случаев, где сигнатура
  и тест не фиксируют поведение (редьюсер, маппинг ошибок).
