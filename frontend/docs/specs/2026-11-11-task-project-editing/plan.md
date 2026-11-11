# Редактирование задачи и проекта, FAB проектов — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:test-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реализовать четыре правки: контурная иконка `tag-raw` в строке «Метки» и синяя строка перехода на `/tasks/:id/edit`; экран редактирования задачи, повторяющий детали; FAB создания проекта вместо полноширинной кнопки на `/tasks/projects`; экран редактирования проекта `/tasks/projects/:id/edit` с предзаполненной формой создания.

**Architecture:** Контейнер `TaskDetailScreen` переиспользуется деталями и редактированием задачи; режим `view | edit` выбирает между `TaskDetailView` и `TaskEditScreen`. Чистая модель задачи — `app/lib/tasks/task-edit.ts`, мутация — `useUpdateTaskContent`. Для проектов общий FAB выносится в `FloatingActionButton`; форма создания получает режим `create | edit`; редактирование проекта использует `GET /projects/{id}` и `PATCH /projects/{id}`, кэш `["projects"]`/`["projects","overview"]`/`["projects","detail",id]`.

**Tech Stack:** React Router 8 Framework Mode, React 19, TypeScript 5.9 strict, Tailwind CSS 4, TanStack React Query 5, react-hook-form 7, zod 4, Vitest 5 (`node`, `renderToStaticMarkup`), sonner.

**Spec:** `docs/specs/2026-11-11-task-project-editing/spec.md`

## Global Constraints

- Только токены `app-*`; light/dark через `data-app-theme`, без `dark:` и хардкода hex. Исключение — inline `color.hex` проектов/меток.
- SSR включён; данные и формы не попадают в SSR-разметку; для booting — скелетоны, публичные `meta` допустимы.
- Все API-запросы — через `apiRequest`; `fetch` в компонентах не используется.
- Формы — `react-hook-form` + `zod`; ручная валидация не дублируется.
- Новые зависимости не добавляются.
- Название задачи — 1…120 после trim; описание задачи — до 5000; пустое описание уходит как `null`.
- Название проекта — 1…120 после trim; описание — до 5000; `409` — ошибка поля, не toast.
- `PATCH /tasks/{id}` для этой итерации отправляет только `{ title, description }`.
- `PATCH /projects/{id}` отправляет все четыре поля: `{ name, description, color_id, icon }`.
- После сохранения задачи инвалидируются `["tasks","detail",id]`, `["tasks"]`, `["task-series"]`; `["projects"]` не трогается.
- После сохранения проекта обновляются `["projects","detail",id]`, `["projects"]`, `["projects","overview"]`; `["tasks"]` и `["task-series"]` не инвалидируются.
- FAB: `50×50`, `rounded-full`, `bg-app-card`, `text-app-accent`, `edit.svg`, `bottom: calc(max(30px, var(--app-inset-bottom)) + 80px)`.
- Тексты: «Изменить название и описание задачи», «Редактирование задачи», «Сохранить», «Сохраняем…», «Введите название задачи», «Название не должно превышать 120 символов», «Описание не должно превышать 5000 символов», «Не удалось сохранить изменения. Попробуйте ещё раз.», «Задача не найдена», «Создать проект», «Редактирование проекта», «Проект изменён», «Проект с таким названием уже есть», «Не удалось изменить проект. Попробуйте ещё раз.».
- TypeScript strict, без `any`; типы — через `import type`; алиас `~/*`.
- Файлы — `kebab-case`, компоненты — `PascalCase`; `default export` только у route-модулей.
- Тесты — Vitest, `app/**/*.test.ts`, среда `node`, без jsdom/Testing Library; мутации — фабрики опций с реальным `QueryClient`.
- Линтера нет; `npm run lint` не добавлять.
- Ширины 320/412/448 px, light/dark, safe-area и клавиатура не ломаются.

## Review Focus

- Пустое/пробельное название задачи, описание из пробелов и лимиты 120/5000: форма не отправляет невалидные значения; `description` уходит `null`, а не пустой строкой.
- Поведение экрана редактирования задачи при завершении/удалении/шторке срока: несохранённые поля теряются без предупреждения, удаление уводит на `/tasks`, а не на удалённые детали.
- Прямой заход на `/tasks/projects/:id/edit` без кэша списка: работает `GET /projects/{id}`, `404`/ошибка показываются, цвет не из палитры падает на первый активный, иконка `null` — на `book`.
- Сохранение проекта: отправляются все четыре поля, `409` показывается под названием, оба списка и детальный ключ обновляются, `["tasks"]`/`["task-series"]` не инвалидируются, повторный submit не уходит.
- FAB и safe-area: старый полноширинный блок полностью удалён, FAB виден в пустом и непустом списке, контент использует `CONTENT_BOTTOM_PADDING_WITH_FAB`, на архиве FAB нет, `AddTaskButton` не изменился визуально.
- Строка редактирования в карточке задачи: `tag-raw` в ведущей иконке, разделитель под «Проектом», отсутствие шеврона, скрытие строки на самом экране редактирования и корректные варианты скелетона.

---

### Task 1: Иконка `tag-raw`, строка редактирования и скелетон карточки задачи

**Files:**
- Modify: `app/components/tasks/detail/task-detail-card.tsx`
- Modify: `app/components/tasks/detail/task-detail-card.test.ts`
- Modify: `app/components/tasks/detail/task-detail-skeleton.tsx`
- Modify: `app/components/tasks/detail/task-detail-skeleton.test.ts`

**Interfaces:**
- Produces:
  - `TaskDetailCardProps.onEditClick?: () => void`
  - `TaskDetailSkeletonProps { variant?: "view" | "edit" }`
- Consumes: `edit.svg`, `tag-raw.svg`, `AssetIcon`, `cn`, существующие `DetailRow`.

- [ ] **Step 1: Написать падающие тесты карточки**

Добавить в `app/components/tasks/detail/task-detail-card.test.ts`:

```ts
it("uses the outline tag icon for the labels row", () => {
  const html = render({ task: task({ labels: [{ id: 3, name: "Личное" }] }) });

  expect(html.match(/tag-raw\.svg/g)?.length).toBe(2);
  expect(html).not.toContain("tag.svg");
});

it("renders the edit content row and keeps the project divider", () => {
  const html = render({ onEditClick: () => undefined });

  expect(html).toContain('aria-label="Изменить название и описание задачи"');
  expect(html).toContain("Изменить название и описание задачи");
  expect(html).toContain("edit.svg");
  expect(html).toContain("text-app-accent");
  expect(html).toContain("border-t border-app-stroke");

  const projectRow = html.match(
    /<div[^>]*aria-label="Изменить проект"[^>]*>/,
  )?.[0] ?? "";
  expect(projectRow).toContain("border-b border-app-stroke");
});

it("does not render the edit content row without a handler", () => {
  const html = render();

  expect(html).not.toContain("Изменить название и описание задачи");
  expect(html).not.toContain("edit.svg");

  const projectRow = html.match(
    /<div[^>]*aria-label="Изменить проект"[^>]*>/,
  )?.[0] ?? "";
  expect(projectRow).not.toContain("border-b border-app-stroke");
});
```

`render()` в этом файле уже принимает `Partial<TaskDetailCardProps>`.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/detail/task-detail-card.test.ts`
Expected: FAIL — `onEditClick` отсутствует в типе/разметке, ведущая иконка всё ещё `tag.svg`.

- [ ] **Step 3: Реализовать изменения карточки**

В `app/components/tasks/detail/task-detail-card.tsx`:
- убрать импорт `tag.svg`;
- добавить `editIcon from "~/assets/icons/edit.svg?no-inline"`;
- в `TaskDetailCardProps` добавить `onEditClick?: () => void`;
- в строке «Метки» заменить `iconSrc={tagIcon}` на `iconSrc={tagRawIcon}`;
- у строки «Проект» поставить `isLast={onEditClick === undefined}`;
- после строки «Проект» условно рендерить:

```tsx
{onEditClick ? (
  <button
    aria-label="Изменить название и описание задачи"
    className="flex h-[47px] w-full items-center gap-[5px] border-t border-app-stroke text-left text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70"
    onClick={onEditClick}
    type="button"
  >
    <AssetIcon className="size-[18px] shrink-0" src={editIcon} />
    <span className="text-[15px] leading-[1.3]">
      Изменить название и описание задачи
    </span>
  </button>
) : null}
```

- [ ] **Step 4: Запустить тесты карточки**

Run: `npx vitest run app/components/tasks/detail/task-detail-card.test.ts`
Expected: PASS.

- [ ] **Step 5: Написать падающие тесты скелетона**

В `app/components/tasks/detail/task-detail-skeleton.test.ts` обновить существующую проверку `h-[47px]` с `5` на `6` и добавить:

```ts
it("renders six property rows in the view variant", () => {
  const html = renderToStaticMarkup(
    createElement(TaskDetailSkeleton, { variant: "view" }),
  );

  expect(html.match(/border-b border-app-stroke/g)?.length).toBe(5);
});

it("renders two input fields and five property rows in the edit variant", () => {
  const html = renderToStaticMarkup(
    createElement(TaskDetailSkeleton, { variant: "edit" }),
  );

  expect(html.match(/border-b border-app-stroke/g)?.length).toBe(4);
  expect(html.match(/rounded-\[25px\]/g)?.length).toBeGreaterThanOrEqual(3);
});
```

- [ ] **Step 6: Запустить тесты скелетона и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/detail/task-detail-skeleton.test.ts`
Expected: FAIL — у компонента нет `variant`, строк пять.

- [ ] **Step 7: Реализовать варианты скелетона**

В `task-detail-skeleton.tsx`:
- `export interface TaskDetailSkeletonProps { variant?: "view" | "edit" }`;
- `const ROW_COUNT = 6` для view, `const EDIT_ROW_COUNT = 5` для edit;
- для `edit` вместо заголовка/описания рендерить два блока: `h-[50px] rounded-[25px]` и `h-[100px] rounded-[25px]` с отступами `px-[15px] py-[15px]`;
- карточка edit — 5 строк; снизу три кнопки `h-[50px] rounded-[25px]`;
- `aria-label="Загружаем задачу"` и `role="status"` сохранить.

- [ ] **Step 8: Запустить тесты скелетона**

Run: `npx vitest run app/components/tasks/detail/task-detail-skeleton.test.ts`
Expected: PASS.

- [ ] **Step 9: Проверить типы и зафиксировать**

Run: `npm run typecheck`
Expected: PASS.

```bash
git add app/components/tasks/detail/task-detail-card.tsx app/components/tasks/detail/task-detail-card.test.ts app/components/tasks/detail/task-detail-skeleton.tsx app/components/tasks/detail/task-detail-skeleton.test.ts
git commit -m "feat: add task edit row and outline label icon"
```

---

### Task 2: Слоты `header`/`footerAction` в `TaskDetailView`

**Files:**
- Modify: `app/components/tasks/detail/task-detail-view.tsx`
- Modify: `app/components/tasks/detail/task-detail-view.test.ts`

**Interfaces:**
- Produces:
  - `TaskDetailViewProps.header?: ReactNode`
  - `TaskDetailViewProps.footerAction?: ReactNode`
  - `TaskDetailViewProps.onEditClick?: () => void`
- Consumes: `TaskDetailCard.onEditClick`.

- [ ] **Step 1: Написать падающие тесты view**

Обновить существующий тест «renders the title, description...» и добавить:

```ts
it("renders the edit content row when onEditClick is provided", () => {
  expect(render({ onEditClick: () => undefined })).toContain(
    "Изменить название и описание задачи",
  );
  expect(render()).not.toContain("Изменить название и описание задачи");
});

it("replaces the title and description with a header slot", () => {
  const html = render({
    header: createElement("div", null, "HEADER_SLOT"),
  });

  expect(html).toContain("HEADER_SLOT");
  expect(html).not.toContain(
    "Записаться к доктору наук по теоретическому занятию",
  );
  expect(html).not.toContain("Собрать результаты за октябрь.");
});

it("renders a footer action after the detail actions", () => {
  const html = render({
    footerAction: createElement("button", { type: "submit" }, "FOOTER_ACTION"),
  });

  expect(html).toContain("FOOTER_ACTION");
  expect(html.indexOf("FOOTER_ACTION")).toBeGreaterThan(
    html.indexOf("Удалить задачу"),
  );
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/detail/task-detail-view.test.ts`
Expected: FAIL — новых пропов нет, edit row не прокидывается.

- [ ] **Step 3: Реализовать слоты**

В `task-detail-view.tsx`:
- импортировать `type ReactNode`;
- добавить пропы `header?: ReactNode`, `footerAction?: ReactNode`, `onEditClick?: () => void`;
- если `header !== undefined`, рендерить его вместо блока `<h1>...</h1>` + описания; иначе сохранить текущую разметку;
- передать `onEditClick` в `TaskDetailCard`;
- после `<div className="flex flex-col gap-[10px] pt-[15px]">` с двумя кнопками рендерить:

```tsx
{footerAction ? <div className="pt-[10px]">{footerAction}</div> : null}
```

- [ ] **Step 4: Запустить тесты view**

Run: `npx vitest run app/components/tasks/detail/task-detail-view.test.ts`
Expected: PASS.

- [ ] **Step 5: Зафиксировать**

```bash
git add app/components/tasks/detail/task-detail-view.tsx app/components/tasks/detail/task-detail-view.test.ts
git commit -m "feat: add task detail view slots for editing"
```

---

### Task 3: Чистая модель редактирования задачи

**Files:**
- Create: `app/lib/tasks/task-edit.ts`
- Create: `app/lib/tasks/task-edit.test.ts`
- Modify: `app/lib/tasks/types.ts`

**Interfaces:**
- Produces:
  - `TASK_TITLE_MAX_LENGTH = 120`
  - `TASK_DESCRIPTION_MAX_LENGTH = 5000`
  - `TaskEditFormValues { title: string; description: string }`
  - `taskEditSchema: z.ZodType<TaskEditFormValues>`
  - `taskEditResolver: Resolver<TaskEditFormValues>`
  - `buildTaskEditInput(values: TaskEditFormValues): TaskUpdateInput`
  - `isTaskEditSubmittable(input: { title: string; isPending: boolean }): boolean`
  - `describeTaskEditError(error: unknown): string`
  - `TaskUpdateInput.title?: string`, `TaskUpdateInput.description?: string | null`
- Consumes: `zod`, `react-hook-form` `Resolver`/`FieldErrors`, `ApiError`/`ApiNetworkError`.

- [ ] **Step 1: Написать падающие тесты модели**

`app/lib/tasks/task-edit.test.ts`:

```ts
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
    expect(describeTaskEditError(new ApiNetworkError("network"))).toBe(
      "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    );
    expect(describeTaskEditError(new Error("boom"))).toBe(
      "Не удалось сохранить изменения. Попробуйте ещё раз.",
    );
  });
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/tasks/task-edit.test.ts`
Expected: FAIL — модуль не существует.

- [ ] **Step 3: Реализовать модель и расширить тип**

`app/lib/tasks/types.ts`:

```ts
export interface TaskUpdateInput {
  title?: string;
  description?: string | null;
  priority?: Priority;
  due_at?: string;
  recurrence?: TaskRecurrence;
  reminders_enabled?: boolean;
  reminders?: ReminderInput[];
  project_id?: number | null;
  label_ids?: number[];
}
```

`app/lib/tasks/task-edit.ts` — по образцу `app/lib/projects/project-create.ts`:
- zod-схема с сообщениями «Введите название задачи», «Название не должно превышать 120 символов», «Описание не должно превышать 5000 символов»;
- резолвер выбирает первое issue и кладёт его в `title` или `description`;
- `buildTaskEditInput` возвращает `TaskUpdateInput`;
- `describeTaskEditError` — строки из шага 1.

- [ ] **Step 4: Запустить тест**

Run: `npx vitest run app/lib/tasks/task-edit.test.ts`
Expected: PASS.

- [ ] **Step 5: Зафиксировать**

```bash
git add app/lib/tasks/task-edit.ts app/lib/tasks/task-edit.test.ts app/lib/tasks/types.ts
git commit -m "feat: add task edit form model"
```

---

### Task 4: Хук `useUpdateTaskContent`

**Files:**
- Create: `app/hooks/use-update-task-content.ts`
- Create: `app/hooks/use-update-task-content.test.ts`

**Interfaces:**
- Produces:
  - `UpdateTaskContentMutationOptions { mutationFn; onSuccess; onError }`
  - `createUpdateTaskContentMutationOptions({ queryClient, haptics, taskId, onUpdated }): UpdateTaskContentMutationOptions`
  - `useUpdateTaskContent(taskId: number, onUpdated: (task: TaskResponse) => void): UseMutationResult<TaskResponse, Error, TaskUpdateInput>`
- Consumes: `updateTask`, `taskDetailQueryKey`, `ApiError`, `TelegramHaptics`.

- [ ] **Step 1: Написать падающие тесты хука**

`app/hooks/use-update-task-content.test.ts` — по образцу `use-update-task-priority.test.ts`:

```ts
it("calls PATCH with only title and description", async () => {
  updateTaskMock.mockResolvedValue(task({ title: "Новое" }));
  const options = createUpdateTaskContentMutationOptions({
    queryClient,
    haptics,
    taskId: TASK_ID,
    onUpdated: () => undefined,
  });

  await options.mutationFn({ title: "Новое", description: null });

  expect(updateTaskMock).toHaveBeenCalledWith(TASK_ID, {
    title: "Новое",
    description: null,
  });
});

it("updates the detail cache and invalidates task queries", async () => {
  const updated = task({ title: "Новое" });
  queryClient.setQueryData(queryKey, task());
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  const onUpdated = vi.fn();
  const options = createUpdateTaskContentMutationOptions({
    queryClient,
    haptics,
    taskId: TASK_ID,
    onUpdated,
  });

  options.onSuccess(updated);

  expect(queryClient.getQueryData(queryKey)).toEqual(updated);
  expect(invalidate).toHaveBeenCalledWith({ queryKey });
  expect(invalidate).toHaveBeenCalledWith({ queryKey: ["tasks"] });
  expect(invalidate).toHaveBeenCalledWith({ queryKey: ["task-series"] });
  expect(haptics.notification).toHaveBeenCalledWith("success");
  expect(onUpdated).toHaveBeenCalledWith(updated);
});

it("invalidates details on a 404 and emits an error haptic", () => {
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  const options = createUpdateTaskContentMutationOptions({
    queryClient,
    haptics,
    taskId: TASK_ID,
    onUpdated: () => undefined,
  });

  options.onError(
    new ApiError("Not found", {
      status: 404,
      code: "not_found",
      requestId: "test",
    }),
  );

  expect(invalidate).toHaveBeenCalledWith({ queryKey });
  expect(haptics.notification).toHaveBeenCalledWith("error");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/hooks/use-update-task-content.test.ts`
Expected: FAIL — модуль не существует.

- [ ] **Step 3: Реализовать хук**

`app/hooks/use-update-task-content.ts`:
- `mutationFn: (input) => updateTask(taskId, input)`;
- `onSuccess`: `if (updated.id === taskId) queryClient.setQueryData(queryKey, updated)`; `invalidateQueries` для detail, `["tasks"]`, `["task-series"]`; success haptic; `onUpdated(updated)`;
- `onError`: error haptic; при `ApiError` 404 инвалидировать detail;
- `useUpdateTaskContent` получает `queryClient` и `haptics` через хуки.

- [ ] **Step 4: Запустить тест**

Run: `npx vitest run app/hooks/use-update-task-content.test.ts`
Expected: PASS.

- [ ] **Step 5: Зафиксировать**

```bash
git add app/hooks/use-update-task-content.ts app/hooks/use-update-task-content.test.ts
git commit -m "feat: add update task content mutation"
```

---

### Task 5: Поля и экран редактирования задачи

**Files:**
- Create: `app/components/tasks/detail/task-edit-fields.tsx`
- Create: `app/components/tasks/detail/task-edit-fields.test.ts`
- Create: `app/components/tasks/detail/task-edit-screen.tsx`
- Create: `app/components/tasks/detail/task-edit-screen.test.ts`

**Interfaces:**
- Produces:
  - `TaskEditFieldsProps { form: UseFormReturn<TaskEditFormValues>; isPending: boolean; onTitleChange: () => void; onDescriptionChange: () => void }`
  - `TaskEditScreenProps { task; project?; labels; timeZone; now; isCompletionPending; completionError; isPastDueWarning; onToggleCompleted; onDelete; onDueClick?; onLabelsClick?; onPriorityClick?; onProjectClick?; onReminderClick?; onSaved: (updated: TaskResponse) => void }`
- Consumes: `TaskDetailView`, `TaskEditFields`, `useUpdateTaskContent`, `buildTaskEditInput`, `describeTaskEditError`, `isTaskEditSubmittable`, `BottomSheetPrimaryAction`.

- [ ] **Step 1: Написать падающие тесты полей**

`task-edit-fields.test.ts` с harness на `useForm`:

```ts
function Harness(props: Partial<TaskEditFieldsProps>) {
  const form = useForm<TaskEditFormValues>({
    defaultValues: { title: "Отчёт", description: "Текст" },
    resolver: taskEditResolver,
  });

  return createElement(TaskEditFields, {
    form,
    isPending: false,
    onTitleChange: () => undefined,
    onDescriptionChange: () => undefined,
    ...props,
  });
}

it("renders prefilled title and description inputs", () => {
  const html = renderToStaticMarkup(createElement(Harness, {}));

  expect(html).toContain('placeholder="Название"');
  expect(html).toContain('placeholder="Описание"');
  expect(html).toContain('value="Отчёт"');
  expect(html).toContain("Текст");
  expect(html).toContain('maxLength="120"');
  expect(html).toContain('maxLength="5000"');
  expect(html).toContain("bg-app-track");
  expect(html).toContain("rounded-[25px]");
});

it("disables both fields while pending", () => {
  const html = renderToStaticMarkup(
    createElement(Harness, { isPending: true }),
  );

  expect(html.match(/disabled=""/g)?.length).toBe(2);
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/detail/task-edit-fields.test.ts`
Expected: FAIL — компонент не существует.

- [ ] **Step 3: Реализовать `TaskEditFields`**

- контейнер `flex flex-col gap-[10px] px-[15px] py-[15px]`;
- `useId` для скрытых label/error id;
- `Controller` для `title` и `description`;
- классы полей и ошибок взять из `project-create-form.tsx`:
  - input `h-[50px] w-full rounded-[25px] bg-app-track px-[15px] text-[15px] leading-[1.3] text-app-text outline-none placeholder:text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent disabled:opacity-50`;
  - textarea `h-[100px] w-full resize-none ...`;
- `aria-invalid`, `aria-describedby`, `aria-required` для title;
- при изменении вызывать `onTitleChange`/`onDescriptionChange`.

- [ ] **Step 4: Запустить тест полей**

Run: `npx vitest run app/components/tasks/detail/task-edit-fields.test.ts`
Expected: PASS.

- [ ] **Step 5: Написать падающий тест экрана**

`task-edit-screen.test.ts`:

```ts
vi.mock("~/hooks/use-update-task-content", () => ({
  useUpdateTaskContent: () => routeState.mutation,
}));

it("renders prefilled fields, detail content and the save action", () => {
  const html = renderToStaticMarkup(
    createElement(TaskEditScreen, {
      task: task(),
      labels: [],
      timeZone: TIME_ZONE,
      now: NOW,
      isCompletionPending: false,
      completionError: null,
      isPastDueWarning: false,
      onToggleCompleted: () => undefined,
      onDelete: () => undefined,
      onSaved: () => undefined,
    }),
  );

  expect(html).toContain('aria-label="Редактирование задачи"');
  expect(html).toContain('value="Записаться к доктору"');
  expect(html).toContain("Сохранить");
  expect(html).toContain("Отметить выполненной");
  expect(html).toContain("Удалить задачу");
  expect(html).not.toContain("Изменить название и описание задачи");
});

it("disables the save action for an empty title", () => {
  const html = renderToStaticMarkup(
    createElement(TaskEditScreen, {
      ...props,
      task: task({ title: "   " }),
    }),
  );

  expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Сохранить<\/button>/);
});
```

- [ ] **Step 6: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/detail/task-edit-screen.test.ts`
Expected: FAIL — компонент не существует.

- [ ] **Step 7: Реализовать `TaskEditScreen`**

- `useForm<TaskEditFormValues>({ defaultValues: { title: task.title, description: task.description ?? "" }, mode: "onChange", resolver: taskEditResolver })`;
- `const mutation = useUpdateTaskContent(task.id, onSaved)`;
- `const formError = mutation.isError ? describeTaskEditError(mutation.error) : null`;
- на изменение полей вызывать `mutation.reset()`;
- сабмит:

```ts
function handleSubmit(values: TaskEditFormValues) {
  if (mutation.isPending) return;
  mutation.mutate(buildTaskEditInput(values));
}
```

- рендер:

```tsx
<form
  aria-label="Редактирование задачи"
  className="flex flex-1 flex-col"
  noValidate
  onSubmit={form.handleSubmit(handleSubmit)}
>
  <TaskDetailView
    header={
      <TaskEditFields
        form={form}
        isPending={mutation.isPending}
        onDescriptionChange={() => mutation.reset()}
        onTitleChange={() => mutation.reset()}
      />
    }
    footerAction={
      <div className="flex flex-col gap-[10px]">
        {formError ? (
          <p
            className="px-[15px] text-[13px] leading-[1.4] text-app-destructive"
            role="alert"
          >
            {formError}
          </p>
        ) : null}
        <BottomSheetPrimaryAction
          aria-busy={mutation.isPending || undefined}
          disabled={
            !isTaskEditSubmittable({
              title: form.watch("title"),
              isPending: mutation.isPending,
            })
          }
          type="submit"
        >
          {mutation.isPending ? "Сохраняем…" : "Сохранить"}
        </BottomSheetPrimaryAction>
      </div>
    }
    labels={labels}
    now={now}
    onDelete={onDelete}
    onDueClick={onDueClick}
    onLabelsClick={onLabelsClick}
    onPriorityClick={onPriorityClick}
    onProjectClick={onProjectClick}
    onReminderClick={onReminderClick}
    onToggleCompleted={onToggleCompleted}
    project={project}
    task={task}
    timeZone={timeZone}
    isCompletionPending={isCompletionPending}
    completionError={completionError}
    isPastDueWarning={isPastDueWarning}
  />
</form>
```

- `onEditClick` не передаётся, поэтому строка редактирования скрыта.

- [ ] **Step 8: Запустить тесты экрана и полей**

Run: `npx vitest run app/components/tasks/detail/task-edit-fields.test.ts app/components/tasks/detail/task-edit-screen.test.ts`
Expected: PASS.

- [ ] **Step 9: Зафиксировать**

```bash
git add app/components/tasks/detail/task-edit-fields.tsx app/components/tasks/detail/task-edit-fields.test.ts app/components/tasks/detail/task-edit-screen.tsx app/components/tasks/detail/task-edit-screen.test.ts
git commit -m "feat: add task edit screen"
```

---

### Task 6: Общий `TaskDetailScreen`, маршрут `/tasks/:id/edit` и RouteSkeleton

**Files:**
- Create: `app/components/tasks/detail/task-detail-screen.tsx`
- Modify: `app/routes/task-detail.tsx`
- Create: `app/routes/task-edit.tsx`
- Modify: `app/routes.ts`
- Modify: `app/components/layout/route-skeleton.tsx`
- Modify: `app/components/layout/route-skeleton.test.ts`
- Modify: `app/routes/task-detail.test.ts`
- Create: `app/routes/task-edit.test.ts`

**Interfaces:**
- Produces:
  - `TaskDetailScreenProps { taskId: number; isValidId: boolean; mode: "view" | "edit" }`
  - route `tasks/:id/edit` → `routes/task-edit.tsx`
- Consumes: `TaskDetailView`, `TaskEditScreen`, существующие хуки деталей.

- [ ] **Step 1: Вынести контейнер и проверить, что детали не сломаны**

Создать `TaskDetailScreen`, перенеся в него из `app/routes/task-detail.tsx`:
- `useAuth`, `useTelegram`, `useNavigate`, `useBottomNavigation`;
- `useTaskDetail`, `projectsQueryOptions`, `labelsQueryOptions`;
- `toggleMutation`, `deleteMutation`, `dueMutation`, `isDeleteOpen`, `isDueOpen`, `isPastDueWarning`, `isMountedRef`;
- `useTelegramBackButton`, обработчики, расчёт `project`/`showSeriesWarning`/ошибок;
- разметку `<main>`, `BottomNavigationDock`, `DeleteTaskModal`, `TaskDueSheet`.

`app/routes/task-detail.tsx` становится тонким:

```tsx
import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import type { Route } from "./+types/task-detail";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Задача — Milly" },
    { name: "description", content: "Детали задачи в Milly" },
  ];
}

export default function TaskDetail() {
  const { id } = useParams<{ id: string }>();
  const parsedId = Number(id);
  const isValidId = Number.isSafeInteger(parsedId) && parsedId > 0;

  return (
    <TaskDetailScreen
      isValidId={isValidId}
      mode="view"
      taskId={isValidId ? parsedId : 0}
    />
  );
}
```

В `TaskDetailScreen`:
- `mode === "view"` рендерит `TaskDetailView` с `onEditClick={handleEditClick}`;
- `mode === "edit"` рендерит `TaskEditScreen` с `onSaved={handleSaved}`;
- `handleEditClick` — selection haptic + `navigate(`/tasks/${task.id}/edit`)`;
- `handleSaved` — `navigate(-1)` при `shouldGoBack`, иначе `navigate(`/tasks/${taskId}`, { replace: true })`;
- `handleBack` — при `mode === "edit"` и валидном `id` fallback `/tasks/${taskId}`, иначе `/tasks`;
- `handleDeleted` — при `mode === "edit"` `navigate("/tasks", { replace: true })`, иначе текущий `handleBack`;
- скелетон — `<TaskDetailSkeleton variant={mode === "edit" ? "edit" : "view"} />`.

- [ ] **Step 2: Запустить тесты деталей**

В `task-detail.test.ts` добавить mock `~/components/tasks/detail/task-edit-screen`, чтобы тест деталей не загружал `use-update-task-content` и не требовал `useMutation`/`useQueryClient` в mock `@tanstack/react-query`:

```ts
vi.mock("~/components/tasks/detail/task-edit-screen", () => ({
  TaskEditScreen: () => null,
}));
```

Run: `npx vitest run app/routes/task-detail.test.ts`
Expected: PASS (или только падения из-за нового `onEditClick` в mock-типе — обновить `TaskDetailViewState`).

Добавить в `task-detail.test.ts`:

```ts
it("opens task editing from the edit content row", () => {
  renderRoute();
  routeState.viewProps?.onEditClick?.();

  expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42/edit");
});
```

- [ ] **Step 3: Добавить маршрут и route-модуль**

`app/routes.ts` — до `tasks/:id`:

```ts
route("tasks/:id/edit", "routes/task-edit.tsx"),
```

`app/routes/task-edit.tsx`:

```tsx
import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import type { Route } from "./+types/task-edit";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Редактирование задачи — Milly" },
    { name: "description", content: "Редактирование задачи в Milly" },
  ];
}

export default function TaskEdit() {
  const { id } = useParams<{ id: string }>();
  const parsedId = Number(id);
  const isValidId = Number.isSafeInteger(parsedId) && parsedId > 0;

  return (
    <TaskDetailScreen
      isValidId={isValidId}
      mode="edit"
      taskId={isValidId ? parsedId : 0}
    />
  );
}
```

- [ ] **Step 4: Добавить ветку RouteSkeleton**

В `route-skeleton.tsx`:
- `const isTaskEdit = /^\/tasks\/[^/]+\/edit\/?$/.test(pathname);`
- в цепочке до `isTaskDetail`:

```tsx
) : isTaskEdit ? (
  <TaskDetailSkeleton variant="edit" />
) : isTaskDetail ? (
  <TaskDetailSkeleton />
```

Обновить `route-skeleton.test.ts`: путь `/tasks/42/edit` рендерит скелетон редактирования, `/tasks/42` — обычный.

- [ ] **Step 5: Написать тесты route `/tasks/:id/edit`**

Скопировать harness из `task-detail.test.ts` в `task-edit.test.ts`, заменив импорт route и добавив mock:

```ts
vi.mock("~/components/tasks/detail/task-edit-screen", () => ({
  TaskEditScreen: (props: TaskEditScreenState) => {
    routeState.editProps = props;
    return createElement("div", null, "EDIT_VIEW");
  },
}));
```

Проверить:
- pending → `SKELETON` и `skeletonVariant === "edit"`;
- 404 → `ERROR:not-found`;
- non-404 → `ERROR:load-error`;
- ready → `EDIT_VIEW`, `editProps.task.id === 42`;
- `editProps.onSaved(updated)` при `window.history.state = { idx: 1 }` вызывает `navigate(-1)`, без истории — `navigate("/tasks/42", { replace: true })`.

- [ ] **Step 6: Запустить тесты маршрутов и skeleton**

Run: `npx vitest run app/routes/task-detail.test.ts app/routes/task-edit.test.ts app/components/layout/route-skeleton.test.ts`
Expected: PASS.

- [ ] **Step 7: Проверить типы и зафиксировать**

Run: `npm run typecheck`
Expected: PASS.

```bash
git add app/components/tasks/detail/task-detail-screen.tsx app/routes/task-detail.tsx app/routes/task-edit.tsx app/routes.ts app/components/layout/route-skeleton.tsx app/components/layout/route-skeleton.test.ts app/routes/task-detail.test.ts app/routes/task-edit.test.ts
git commit -m "feat: add task edit route"
```

---

### Task 7: Общий FAB, `CreateProjectFab` и удаление полноширинной кнопки

**Files:**
- Create: `app/components/ui/floating-action-button.tsx`
- Create: `app/components/ui/floating-action-button.test.ts`
- Modify: `app/components/tasks/today/add-task-button.tsx`
- Modify: `app/components/tasks/today/add-task-button.test.ts`
- Create: `app/components/tasks/projects/create-project-fab.tsx`
- Create: `app/components/tasks/projects/create-project-fab.test.ts`
- Modify: `app/components/tasks/projects/projects-view.tsx`
- Modify: `app/components/tasks/projects/projects-view.test.ts`
- Modify: `app/components/tasks/projects/project-copy.ts`
- Modify: `app/routes/task-projects.tsx`
- Modify: `app/routes/task-projects.test.ts`
- Delete: `app/components/tasks/projects/create-project-button.tsx`
- Delete: `app/components/tasks/projects/create-project-button.test.ts`

**Interfaces:**
- Produces:
  - `FloatingActionButtonProps { ariaLabel: string; iconSrc: string; onClick: () => void; hidden?: boolean }`
  - `CreateProjectFabProps { onClick: () => void }`
- Consumes: `edit.svg`, `AssetIcon`, `cn`.

- [ ] **Step 1: Написать падающий тест общего FAB**

`floating-action-button.test.ts`:

```ts
it("renders the circular fixed action with safe-area positioning", () => {
  const html = renderToStaticMarkup(
    createElement(FloatingActionButton, {
      ariaLabel: "Создать проект",
      iconSrc: "/edit.svg",
      onClick: () => undefined,
    }),
  );

  expect(html).toContain('aria-label="Создать проект"');
  expect(html).toContain("fixed inset-x-0");
  expect(html).toContain("size-[50px]");
  expect(html).toContain("rounded-full");
  expect(html).toContain("calc(max(30px, var(--app-inset-bottom)) + 80px)");
  expect(html).toContain("max-w-md");
  expect(html).toContain("justify-end px-4");
});

it("is inert when hidden", () => {
  const html = renderToStaticMarkup(
    createElement(FloatingActionButton, {
      ariaLabel: "Создать проект",
      hidden: true,
      iconSrc: "/edit.svg",
      onClick: () => undefined,
    }),
  );

  expect(html).toContain('aria-hidden="true"');
  expect(html).toContain("inert");
  expect(html).toContain("opacity-0");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/ui/floating-action-button.test.ts`
Expected: FAIL — компонент не существует.

- [ ] **Step 3: Вынести FAB**

Перенести разметку и стили из `AddTaskButton` в `FloatingActionButton` один-в-один; `aria-label`, `src` иконки и `onClick` — пропы. `AddTaskButton` оставить обёрткой с `ariaLabel="Добавить задачу"` и `editIcon`.

- [ ] **Step 4: Запустить тесты FAB и AddTaskButton**

Run: `npx vitest run app/components/ui/floating-action-button.test.ts app/components/tasks/today/add-task-button.test.ts`
Expected: PASS.

- [ ] **Step 5: Написать падающий тест `CreateProjectFab`**

```ts
it("renders the project creation FAB", () => {
  const html = renderToStaticMarkup(
    createElement(CreateProjectFab, { onClick: () => undefined }),
  );

  expect(html).toContain('aria-label="Создать проект"');
  expect(html).toContain("edit.svg");
});
```

- [ ] **Step 6: Реализовать `CreateProjectFab`**

```tsx
import editIcon from "~/assets/icons/edit.svg?no-inline";
import { FloatingActionButton } from "~/components/ui/floating-action-button";

export interface CreateProjectFabProps {
  onClick: () => void;
}

export function CreateProjectFab({
  onClick,
}: CreateProjectFabProps): ReactElement {
  return (
    <FloatingActionButton
      ariaLabel="Создать проект"
      iconSrc={editIcon}
      onClick={onClick}
    />
  );
}
```

- [ ] **Step 7: Убрать полноширинную кнопку и подсказку**

В `ProjectsView`:
- удалить `onCreate` из `ProjectsViewProps`, импорт `CreateProjectButton` и `CREATE_PROJECT_HINT`;
- удалить оба блока `<CreateProjectButton ... />` + подсказку из пустого и непустого состояний.

В `project-copy.ts` удалить `CREATE_PROJECT_HINT`.

Удалить файлы `create-project-button.tsx` и `create-project-button.test.ts`.

- [ ] **Step 8: Подключить FAB в route `/tasks/projects`**

В `task-projects.tsx`:
- импортировать `CreateProjectFab`;
- `style={{ paddingBottom: CONTENT_BOTTOM_PADDING_WITH_FAB }}`;
- убрать `onCreate` из `<ProjectsView>`;
- после контента, рядом с `BottomNavigationDock`, рендерить:

```tsx
<CreateProjectFab onClick={handleCreate} />
```

Обработчик `handleCreate` оставить прежним: selection haptic + `navigate("/tasks/projects/new")`.

- [ ] **Step 9: Обновить тесты**

- `projects-view.test.ts`: убрать `onCreate` из harness; в тестах пустого/непустого списка добавить `expect(html).not.toContain("Создать проект")` и `expect(html).not.toContain("Разделяйте большие планы на маленькие шаги.")`.
- `task-projects.test.ts`: убрать `onCreate` из `ProjectsViewState`; замокать `~/components/tasks/projects/create-project-fab` и проверить, что route передаёт `onClick`, который вызывает `navigate("/tasks/projects/new")`; проверить, что разметка контента содержит `calc(145px` (`CONTENT_BOTTOM_PADDING_WITH_FAB`).

- [ ] **Step 10: Запустить тесты**

Run: `npx vitest run app/components/ui/floating-action-button.test.ts app/components/tasks/today/add-task-button.test.ts app/components/tasks/projects/create-project-fab.test.ts app/components/tasks/projects/projects-view.test.ts app/routes/task-projects.test.ts`
Expected: PASS.

- [ ] **Step 11: Зафиксировать**

```bash
git add app/components/ui/floating-action-button.tsx app/components/ui/floating-action-button.test.ts app/components/tasks/today/add-task-button.tsx app/components/tasks/today/add-task-button.test.ts app/components/tasks/projects/create-project-fab.tsx app/components/tasks/projects/create-project-fab.test.ts app/components/tasks/projects/projects-view.tsx app/components/tasks/projects/projects-view.test.ts app/components/tasks/projects/project-copy.ts app/routes/task-projects.tsx app/routes/task-projects.test.ts
git rm app/components/tasks/projects/create-project-button.tsx app/components/tasks/projects/create-project-button.test.ts
git commit -m "feat: use floating action button for project creation"
```

---

### Task 8: Пункт «Редактировать» в меню карточки проекта

**Files:**
- Modify: `app/components/tasks/projects/project-actions-menu.tsx`
- Modify: `app/components/tasks/projects/project-actions-menu.test.ts`
- Modify: `app/components/tasks/projects/project-card.tsx`
- Modify: `app/components/tasks/projects/project-card.test.ts`
- Modify: `app/components/tasks/projects/projects-view.tsx`
- Modify: `app/components/tasks/projects/projects-view.test.ts`
- Modify: `app/components/tasks/projects/archive-projects-view.tsx`
- Modify: `app/components/tasks/projects/archive-projects-view.test.ts`
- Modify: `app/routes/task-projects.tsx`
- Modify: `app/routes/task-projects.test.ts`
- Modify: `app/routes/task-projects-archive.tsx`
- Modify: `app/routes/task-projects-archive.test.ts`

**Interfaces:**
- Produces:
  - `ProjectActionsMenuProps.onEdit: () => void`
  - `ProjectCardProps.onEdit: () => void`
  - `ProjectsViewProps.onEdit: (projectId: number) => void`
  - `ArchiveProjectsViewProps.onEdit: (projectId: number) => void`
- Consumes: `edit.svg`.

- [ ] **Step 1: Написать падающие тесты меню**

В `project-actions-menu.test.ts`:
- добавить `onEdit` во все вызовы;
- заменить проверку `aria-disabled` на отсутствие:

```ts
it("enables the edit action and calls onEdit", () => {
  const onEdit = vi.fn();
  const html = renderToStaticMarkup(
    createElement(ProjectActionsMenu, {
      mode: "active",
      open: true,
      triggerRef: { current: null },
      onClose: () => undefined,
      onEdit,
      onArchive: () => undefined,
      onUnarchive: () => undefined,
      onDelete: () => undefined,
    }),
  );

  const editItem = menuItem(html, "Редактировать");
  expect(editItem).not.toContain('aria-disabled="true"');
  expect(editItem).toContain("edit.svg");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/projects/project-actions-menu.test.ts`
Expected: FAIL — `onEdit` отсутствует, `aria-disabled` ещё стоит.

- [ ] **Step 3: Реализовать меню**

- добавить `onEdit` в пропсы;
- убрать `aria-disabled`;
- добавить `onClick={() => runAction(onEdit)}` первому пункту.

- [ ] **Step 4: Прокинуть `onEdit` через карточку и оба view**

- `ProjectCard`: добавить `onEdit` в пропсы и передать в `ProjectActionsMenu`;
- `ProjectsView`: добавить `onEdit: (projectId: number) => void`, передать `onEdit={() => onEdit(project.id)}` в каждую карточку;
- `ArchiveProjectsView`: аналогично.

Обновить тесты `project-card.test.ts`, `projects-view.test.ts`, `archive-projects-view.test.ts`, добавив обязательный `onEdit: () => undefined` и проверку, что меню получает обработчик.

- [ ] **Step 5: Подключить навигацию в route-модулях**

В `task-projects.tsx` и `task-projects-archive.tsx`:

```ts
function handleEdit(projectId: number) {
  haptics.selection();
  setOpenMenuProjectId(null);
  void navigate(`/tasks/projects/${projectId}/edit`);
}
```

Передать `onEdit={handleEdit}` в соответствующий view.

- [ ] **Step 6: Обновить route-тесты**

В `task-projects.test.ts` и `task-projects-archive.test.ts`:
- добавить `onEdit` в `ProjectsViewState`/`ArchiveProjectsViewState`;
- проверить, что вызов `viewProps.onEdit(1)` вызывает `navigate("/tasks/projects/1/edit")` и `selection`.

- [ ] **Step 7: Запустить тесты**

Run: `npx vitest run app/components/tasks/projects/project-actions-menu.test.ts app/components/tasks/projects/project-card.test.ts app/components/tasks/projects/projects-view.test.ts app/components/tasks/projects/archive-projects-view.test.ts app/routes/task-projects.test.ts app/routes/task-projects-archive.test.ts`
Expected: PASS.

- [ ] **Step 8: Зафиксировать**

```bash
git add app/components/tasks/projects/project-actions-menu.tsx app/components/tasks/projects/project-actions-menu.test.ts app/components/tasks/projects/project-card.tsx app/components/tasks/projects/project-card.test.ts app/components/tasks/projects/projects-view.tsx app/components/tasks/projects/projects-view.test.ts app/components/tasks/projects/archive-projects-view.tsx app/components/tasks/projects/archive-projects-view.test.ts app/routes/task-projects.tsx app/routes/task-projects.test.ts app/routes/task-projects-archive.tsx app/routes/task-projects-archive.test.ts
git commit -m "feat: open project edit from card menu"
```

---

### Task 9: API, кэш, ошибки и мутация редактирования проекта

**Files:**
- Modify: `app/lib/projects/types.ts`
- Modify: `app/lib/projects/projects-api.ts`
- Modify: `app/lib/projects/projects-api.test.ts`
- Modify: `app/lib/projects/projects-query.ts`
- Modify: `app/lib/projects/projects-query.test.ts`
- Create: `app/lib/projects/project-update.ts`
- Create: `app/lib/projects/project-update.test.ts`
- Modify: `app/lib/projects/project-toasts.ts`
- Modify: `app/lib/projects/project-toasts.test.ts`
- Create: `app/hooks/use-update-project.ts`
- Create: `app/hooks/use-update-project.test.ts`

**Interfaces:**
- Produces:
  - `ProjectUpdateInput = Partial<ProjectCreateInput>`
  - `fetchProject(projectId, signal?): Promise<ProjectResponse>`
  - `updateProject(projectId, input, signal?): Promise<ProjectResponse>`
  - `projectDetailQueryKey(projectId): readonly ["projects","detail",number]`
  - `projectDetailQueryOptions(projectId)`
  - `buildProjectUpdateInput(values, colorId, icon): ProjectUpdateInput`
  - `describeProjectUpdateError(error): { field: "name"; message: string } | { field: null; message: string }`
  - `PROJECT_UPDATED_TOAST_MESSAGE = "Проект изменён"`, `showProjectUpdatedToast()`
  - `createUpdateProjectMutationOptions({ queryClient, haptics, projectId, onUpdated, onError })`
  - `useUpdateProject({ projectId, onUpdated, onError })`
- Consumes: `apiRequest`, `insertProjectSorted`, `PROJECTS_QUERY_KEY`, `PROJECT_OVERVIEW_QUERY_KEY`, `ApiError`/`ApiNetworkError`.

- [ ] **Step 1: Написать падающие тесты API**

В `projects-api.test.ts`:

```ts
it("fetches a single project", async () => {
  apiRequestMock.mockResolvedValue(project());

  await fetchProject(7);

  expect(apiRequestMock).toHaveBeenCalledWith("/projects/7", {
    signal: undefined,
  });
});

it("updates a project with PATCH", async () => {
  apiRequestMock.mockResolvedValue(project());

  await updateProject(7, { name: "Работа" });

  expect(apiRequestMock).toHaveBeenCalledWith("/projects/7", {
    method: "PATCH",
    body: { name: "Работа" },
    signal: undefined,
  });
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/projects/projects-api.test.ts`
Expected: FAIL — функций нет.

- [ ] **Step 3: Реализовать API и тип**

- `ProjectUpdateInput = Partial<ProjectCreateInput>`;
- `fetchProject` / `updateProject` через `apiRequest` по спецификации.

- [ ] **Step 4: Написать падающие тесты query-ключей**

В `projects-query.test.ts`:

```ts
it("builds the project detail key under the projects prefix", () => {
  expect(projectDetailQueryKey(7)).toEqual(["projects", "detail", 7]);
  expect(projectDetailQueryOptions(7).queryKey).toEqual([
    "projects",
    "detail",
    7,
  ]);
});
```

- [ ] **Step 5: Реализовать `projectDetailQueryKey`/`projectDetailQueryOptions`**

Ключ — `["projects","detail",projectId]`, запрос — `fetchProject`.

- [ ] **Step 6: Написать падающие тесты `project-update.ts`**

```ts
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
```

- [ ] **Step 7: Реализовать `project-update.ts`**

- `buildProjectUpdateInput` вызывает `buildProjectCreateInput` и возвращает `ProjectUpdateInput`;
- `describeProjectUpdateError`: `409` → name; `404` → «Проект не найден»; `ApiNetworkError`; `400/422` → «Проверьте название, описание и цвет проекта и попробуйте ещё раз.»; `429`; `5xx`; fallback «Не удалось изменить проект. Попробуйте ещё раз.».

- [ ] **Step 8: Добавить toast**

В `project-toasts.ts`:

```ts
export const PROJECT_UPDATED_TOAST_MESSAGE = "Проект изменён";

export function showProjectUpdatedToast(): void {
  toast.success(PROJECT_UPDATED_TOAST_MESSAGE);
}
```

Обновить `project-toasts.test.ts` на новый текст.

- [ ] **Step 9: Написать падающие тесты мутации**

`use-update-project.test.ts` — по образцу `use-create-project.test.ts`:

```ts
it("calls PATCH and updates all project caches", async () => {
  const updated = project({ name: "Работа и карьера" });
  updateProjectMock.mockResolvedValue(updated);
  queryClient.setQueryData(PROJECTS_QUERY_KEY, [project()]);
  queryClient.setQueryData(PROJECT_OVERVIEW_QUERY_KEY, [project()]);
  queryClient.setQueryData(projectDetailQueryKey(7), project());
  const onUpdated = vi.fn();
  const options = createUpdateProjectMutationOptions({
    queryClient,
    haptics,
    projectId: 7,
    onUpdated,
    onError: () => undefined,
  });

  await options.mutationFn({ name: "Работа и карьера" });
  options.onSuccess(updated);

  expect(updateProjectMock).toHaveBeenCalledWith(7, {
    name: "Работа и карьера",
  });
  expect(queryClient.getQueryData(projectDetailQueryKey(7))).toEqual(updated);
  expect(queryClient.getQueryData(PROJECTS_QUERY_KEY)).toEqual([updated]);
  expect(queryClient.getQueryData(PROJECT_OVERVIEW_QUERY_KEY)).toEqual([
    updated,
  ]);
  expect(haptics.notification).toHaveBeenCalledWith("success");
  expect(showProjectUpdatedToastMock).toHaveBeenCalledTimes(1);
  expect(onUpdated).toHaveBeenCalledWith(updated);
});

it("does not invalidate tasks on success", () => {
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  const options = createUpdateProjectMutationOptions({...});

  options.onSuccess(project());

  expect(invalidate).toHaveBeenCalledWith({ queryKey: PROJECTS_QUERY_KEY });
  expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ["tasks"] });
  expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ["task-series"] });
});

it("invalidates projects and details on a 404", () => {
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  const options = createUpdateProjectMutationOptions({...});

  options.onError(
    new ApiError("Not found", {
      status: 404,
      code: "not_found",
      requestId: "test",
    }),
  );

  expect(invalidate).toHaveBeenCalledWith({ queryKey: PROJECTS_QUERY_KEY });
  expect(invalidate).toHaveBeenCalledWith({
    queryKey: projectDetailQueryKey(7),
  });
  expect(haptics.notification).toHaveBeenCalledWith("error");
});
```

- [ ] **Step 10: Реализовать `useUpdateProject`**

- `mutationFn` → `updateProject(projectId, input)`;
- `onSuccess`: set detail key; upsert в оба списка через `insertProjectSorted` (только если кэш есть); invalidate `PROJECTS_QUERY_KEY`; success haptic; toast; `onUpdated`;
- `onError`: error haptic; `404` → invalidate detail и `PROJECTS_QUERY_KEY`; `onError(error)`;
- никаких `["tasks"]`/`["task-series"]`.

- [ ] **Step 11: Запустить тесты**

Run: `npx vitest run app/lib/projects/projects-api.test.ts app/lib/projects/projects-query.test.ts app/lib/projects/project-update.test.ts app/lib/projects/project-toasts.test.ts app/hooks/use-update-project.test.ts`
Expected: PASS.

- [ ] **Step 12: Зафиксировать**

```bash
git add app/lib/projects/types.ts app/lib/projects/projects-api.ts app/lib/projects/projects-api.test.ts app/lib/projects/projects-query.ts app/lib/projects/projects-query.test.ts app/lib/projects/project-update.ts app/lib/projects/project-update.test.ts app/lib/projects/project-toasts.ts app/lib/projects/project-toasts.test.ts app/hooks/use-update-project.ts app/hooks/use-update-project.test.ts
git commit -m "feat: add project update api and mutation"
```

---

### Task 10: Режим `edit` формы проекта, скелетон и ошибка загрузки

**Files:**
- Modify: `app/lib/projects/project-create.ts`
- Modify: `app/components/tasks/projects/project-create-form.tsx`
- Modify: `app/components/tasks/projects/project-create-form.test.ts`
- Modify: `app/components/tasks/projects/project-create-view.tsx`
- Modify: `app/components/tasks/projects/project-create-view.test.ts`
- Modify: `app/components/tasks/projects/project-create-skeleton.tsx`
- Modify: `app/components/tasks/projects/project-create-skeleton.test.ts`
- Create: `app/components/tasks/projects/project-edit-error.tsx`
- Create: `app/components/tasks/projects/project-edit-error.test.ts`

**Interfaces:**
- Produces:
  - `ProjectFormMode = "create" | "edit"` в `project-create.ts`
  - `ProjectCreateFormProps.mode?: ProjectFormMode`
  - `ProjectCreateViewProps.mode?: ProjectFormMode`
  - `ProjectCreateSkeletonProps { mode?: ProjectFormMode }`
  - `ProjectEditErrorProps { kind: "not-found" | "load-error"; onBack: () => void; onRetry: () => void }`
- Consumes: существующие поля/сетки/предпросмотр.

- [ ] **Step 1: Написать падающие тесты режима формы**

В `project-create-form.test.ts` добавить:

```ts
it("uses edit copy in edit mode", () => {
  const html = render({ mode: "edit" });

  expect(html).toContain('aria-label="Редактирование проекта"');
  expect(html).toContain("Сохранить");
  expect(html).not.toContain("Создать");
});

it("keeps create copy by default", () => {
  const html = render();

  expect(html).toContain('aria-label="Создание проекта"');
  expect(html).toContain("Создать");
});
```

В `project-create-view.test.ts`:

```ts
it("renders the edit title in edit mode", () => {
  const html = render({ mode: "edit" });

  expect(html).toContain("Редактирование проекта");
  expect(html).toContain('aria-label="Редактирование проекта"');
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/projects/project-create-form.test.ts app/components/tasks/projects/project-create-view.test.ts`
Expected: FAIL — `mode` не поддерживается.

- [ ] **Step 3: Реализовать режим**

В `project-create.ts`:

```ts
export type ProjectFormMode = "create" | "edit";
```

В `ProjectCreateForm`:
- `mode = "create"`;
- `const isEdit = mode === "edit"`;
- `aria-label={isEdit ? "Редактирование проекта" : "Создание проекта"}`;
- submit: `isEdit ? (isPending ? "Сохраняем…" : "Сохранить") : (isPending ? "Создаём…" : "Создать")`.

В `ProjectCreateView`: принять `mode` и использовать для скрытого `h1`; передать в форму.

- [ ] **Step 4: Запустить тесты формы и view**

Run: `npx vitest run app/components/tasks/projects/project-create-form.test.ts app/components/tasks/projects/project-create-view.test.ts`
Expected: PASS.

- [ ] **Step 5: Написать падающий тест скелетона**

```ts
it("labels the edit skeleton", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectCreateSkeleton, { mode: "edit" }),
  );

  expect(html).toContain('aria-label="Загружаем проект"');
});
```

- [ ] **Step 6: Реализовать вариант скелетона**

`mode = "create"`; `aria-label={mode === "edit" ? "Загружаем проект" : "Загружаем создание проекта"}`.

- [ ] **Step 7: Написать падающий тест `ProjectEditError`**

```ts
it("renders the not-found state with a back action", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectEditError, {
      kind: "not-found",
      onBack: () => undefined,
      onRetry: () => undefined,
    }),
  );

  expect(html).toContain('role="alert"');
  expect(html).toContain("Проект не найден");
  expect(html).toContain("Назад");
});

it("renders the load error with retry", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectEditError, {
      kind: "load-error",
      onBack: () => undefined,
      onRetry: () => undefined,
    }),
  );

  expect(html).toContain("Не удалось загрузить проект");
  expect(html).toContain("Повторить");
});
```

- [ ] **Step 8: Реализовать `ProjectEditError`**

По образцу `TaskDetailError`: карточка `rounded-[25px] bg-app-card p-[15px]`, `role="alert"`, кнопка `text-app-accent` `15px` semibold.

- [ ] **Step 9: Запустить тесты**

Run: `npx vitest run app/components/tasks/projects/project-create-form.test.ts app/components/tasks/projects/project-create-view.test.ts app/components/tasks/projects/project-create-skeleton.test.ts app/components/tasks/projects/project-edit-error.test.ts`
Expected: PASS.

- [ ] **Step 10: Зафиксировать**

```bash
git add app/lib/projects/project-create.ts app/components/tasks/projects/project-create-form.tsx app/components/tasks/projects/project-create-form.test.ts app/components/tasks/projects/project-create-view.tsx app/components/tasks/projects/project-create-view.test.ts app/components/tasks/projects/project-create-skeleton.tsx app/components/tasks/projects/project-create-skeleton.test.ts app/components/tasks/projects/project-edit-error.tsx app/components/tasks/projects/project-edit-error.test.ts
git commit -m "feat: add project form edit mode"
```

---

### Task 11: Маршрут `/tasks/projects/:id/edit`

**Files:**
- Create: `app/routes/task-project-edit.tsx`
- Create: `app/routes/task-project-edit.test.ts`
- Modify: `app/routes.ts`
- Modify: `app/components/layout/route-skeleton.tsx`
- Modify: `app/components/layout/route-skeleton.test.ts`

**Interfaces:**
- Produces: route `tasks/projects/:id/edit` → `routes/task-project-edit.tsx`.
- Consumes: `projectDetailQueryOptions`, `fetchProject`, `updateProject`, `useUpdateProject`, `ProjectCreateView mode="edit"`, `ProjectCreateSkeleton mode="edit"`, `ProjectEditError`.

- [ ] **Step 1: Написать падающий тест route**

`task-project-edit.test.ts`:
- мокать `react-router` (`useParams`, `useNavigate`), `@tanstack/react-query` (`useQuery`, `useQueryClient`), `~/hooks/use-bottom-navigation`, `~/hooks/use-task-segment-navigation`, `~/hooks/use-telegram-back-button`, `~/providers/auth-provider` (если нужно), `~/providers/telegram-provider`, `~/components/home/bottom-navigation-dock`, `~/components/tasks/projects/project-create-view`, `~/components/tasks/projects/project-create-skeleton`, `~/components/tasks/projects/project-edit-error`, `~/hooks/use-update-project`;
- состояния: `query` (pending/data/error), `mutation`, `navigate`, `selection`, `viewProps`, `errorProps`, `skeletonProps`, `editProps`.

Тесты:
```ts
it("shows the edit skeleton while the project is loading", () => {
  routeState.query = { isPending: true, isError: false, data: undefined };
  expect(renderRoute()).toContain("SKELETON");
  expect(routeState.skeletonProps?.mode).toBe("edit");
});

it("shows not found for an invalid id or 404", () => {
  routeState.params = { id: "abc" };
  expect(renderRoute()).toContain("ERROR:not-found");
});

it("renders the prefilled edit form for a loaded project", () => {
  routeState.query = {
    isPending: false,
    isError: false,
    data: project({ name: "Работа" }),
  };
  expect(renderRoute()).toContain("EDIT_VIEW");
  expect(routeState.viewProps?.mode).toBe("edit");
  expect(routeState.viewProps?.form.getValues("name")).toBe("Работа");
  expect(routeState.viewProps?.selectedIconKey).toBe("briefcase");
});

it("works on a direct URL without cached lists", () => {
  routeState.cachedProject = undefined;
  routeState.query = {
    isPending: false,
    isError: false,
    data: project({ id: 7, name: "Работа" }),
  };

  expect(renderRoute()).toContain("EDIT_VIEW");
  expect(routeState.queryOptions.enabled).toBe(true);
  expect(routeState.queryOptions.initialData).toBeUndefined();
});

it("falls back to the first palette color when the project color is inactive", () => {
  routeState.colors = [RED, BLUE];
  routeState.query = {
    isPending: false,
    isError: false,
    data: project({
      color: { id: 99, slug: "old", name: "Старый", hex: "#000000" },
    }),
  };

  renderRoute();

  expect(routeState.viewProps?.selectedColorId).toBe(RED.id);
});

it("maps a duplicate-name PATCH error to the name field", () => {
  routeState.query = {
    isPending: false,
    isError: false,
    data: project(),
  };
  renderRoute();
  routeState.mutation.onError(
    new ApiError("Conflict", {
      status: 409,
      code: "conflict",
      requestId: "test",
    }),
  );

  expect(routeState.viewProps?.serverNameError).toBe(
    "Проект с таким названием уже есть",
  );
  expect(routeState.viewProps?.formError).toBeNull();
});
```

В harness route передать `colors`, `cachedProject` и `queryOptions` (последний — из мока `useQuery`), чтобы эти тесты были возможны.

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/routes/task-project-edit.test.ts`
Expected: FAIL — маршрутного модуля нет.

- [ ] **Step 3: Реализовать route**

Структура `app/routes/task-project-edit.tsx`:

```tsx
export function meta({}: Route.MetaArgs) {
  return [
    { title: "Редактирование проекта — Milly" },
    { name: "description", content: "Редактирование проекта в Milly" },
  ];
}

export default function TaskProjectEdit() {
  const { id } = useParams<{ id: string }>();
  const parsedId = Number(id);
  const isValidId = Number.isSafeInteger(parsedId) && parsedId > 0;
  const projectId = isValidId ? parsedId : 0;
  const queryClient = useQueryClient();
  const cachedProject = isValidId
    ? queryClient
        .getQueryData<ProjectResponse[]>(PROJECT_OVERVIEW_QUERY_KEY)
        ?.find((project) => project.id === projectId) ??
      queryClient
        .getQueryData<ProjectResponse[]>(PROJECTS_QUERY_KEY)
        ?.find((project) => project.id === projectId)
    : undefined;
  const query = useQuery({
    ...projectDetailQueryOptions(projectId),
    enabled: isValidId,
    initialData: cachedProject,
  });
  ...
}
```

- `useTelegramBackButton(handleBack)`; fallback `/tasks/projects`;
- `TaskSegments`/`BottomNavigationDock` внутри `ProjectCreateView`/оболочки route;
- `pending` → `ProjectCreateSkeleton mode="edit"`;
- `404`/invalid → `ProjectEditError kind="not-found"`; прочие ошибки —
  `kind="load-error"` с `query.refetch()`;
- данные → отдельный компонент `TaskProjectEditContent` (в том же файле), который:
  - создаёт `useForm<ProjectCreateFormValues>` с `defaultValues` из проекта;
  - хранит `selectedColorId` (начальное `project.color.id`) и `selectedIconKey` (`project.icon ?? DEFAULT_PROJECT_ICON_KEY`);
  - `effectiveColorId = pickInitialColorId(colors, selectedColorId)`;
  - `useUpdateProject` с `onUpdated` → `navigate(-1)` при истории, иначе `/tasks/projects`; mounted guard;
  - `onError` → `describeProjectUpdateError`, `409` в `serverNameError`, остальное в `formError`;
  - рендерит `<ProjectCreateView mode="edit" ... />` с `onSubmit={form.handleSubmit(handleSubmit)}`;
  - `handleSubmit` отправляет `buildProjectUpdateInput(values, effectiveColorId, selectedIconKey)`.
- Оболочка: `<main className="flex flex-1 flex-col">`, контент `px-4` с `CONTENT_BOTTOM_PADDING`, `BottomNavigationDock active="tasks"`; FAB нет.

- [ ] **Step 4: Зарегистрировать маршрут**

В `app/routes.ts` после `tasks/projects/archive`, до `tasks/:id`:

```ts
route("tasks/projects/:id/edit", "routes/task-project-edit.tsx"),
```

- [ ] **Step 5: Добавить ветку RouteSkeleton**

В `route-skeleton.tsx`:
- `const isProjectEdit = /^\/tasks\/projects\/[^/]+\/edit\/?$/.test(pathname);`
- в цепочке до `isProjectCreate`:

```tsx
) : isProjectEdit ? (
  <ProjectCreateSkeleton mode="edit" />
) : isProjectCreate ? (
  <ProjectCreateSkeleton />
```

- [ ] **Step 6: Обновить тест RouteSkeleton**

Добавить путь `/tasks/projects/7/edit` → скелетон с `aria-label="Загружаем проект"`; `/tasks/projects/new` остаётся «Загружаем создание проекта».

- [ ] **Step 7: Запустить тесты route и skeleton**

Run: `npx vitest run app/routes/task-project-edit.test.ts app/components/layout/route-skeleton.test.ts`
Expected: PASS.

- [ ] **Step 8: Проверить типы**

Run: `npm run typecheck`
Expected: PASS.

- [ ] **Step 9: Зафиксировать**

```bash
git add app/routes/task-project-edit.tsx app/routes/task-project-edit.test.ts app/routes.ts app/components/layout/route-skeleton.tsx app/components/layout/route-skeleton.test.ts
git commit -m "feat: add project edit route"
```

---

### Task 12: Документация, QA и финальная проверка

**Files:**
- Modify: `docs/agents/features/task-detail.md`
- Create: `docs/agents/features/task-edit.md`
- Modify: `docs/agents/features/projects.md`
- Create: `docs/agents/features/project-edit.md`
- Modify: `docs/agents/data-and-state.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`
- Modify: `AGENTS.md`

**Interfaces:** нет.

- [ ] **Step 1: Обновить документацию агентов**

`docs/agents/features/task-detail.md`:
- ведущая иконка «Метки» — `tag-raw.svg`;
- шестая строка карточки — «Изменить название и описание задачи» (edit, accent, без шеврона), ведёт на `/tasks/:id/edit`;
- карточка на странице редактирования — пять строк, строка редактирования скрыта.

`docs/agents/features/task-edit.md` (новый):
- маршрут, meta, оболочка, BackButton;
- поля/валидация/лимиты, payload, кэш/инвалидации, ошибки, back/delete;
- ссылка на спек.

`docs/agents/features/projects.md`:
- вместо полноширинной кнопки — FAB `CreateProjectFab` над нижней навигацией, `CONTENT_BOTTOM_PADDING_WITH_FAB`, на архиве FAB нет;
- пункт «Редактировать» активен, ведёт на `/tasks/projects/:id/edit`;
- новый раздел редактирования: данные, предзаполнение, PATCH, кэш, ошибки, возврат.

`docs/agents/features/project-edit.md` (новый): краткий роутер на раздел/спеку.

`docs/agents/ui.md`:
- обновить упоминание полноширинной кнопки создания проекта на FAB.

`docs/agents/data-and-state.md`:
- `useUpdateTaskContent` и его инвалидации;
- `projectDetailQueryOptions`, `fetchProject`, `updateProject`, `useUpdateProject`, `project-update.ts`, кэш проекта.

`AGENTS.md`:
- быстрая карта: `/tasks/:id/edit`, `/tasks/projects/:id/edit`;
- инварианты: FAB проектов, tag-raw, редактирование задачи/проекта, инвалидации.

- [ ] **Step 2: Обновить `docs/agents/qa.md`**

Добавить разделы/пункты:
- `/tasks/:id` — иконка `tag-raw`, синяя строка, переход;
- `/tasks/:id/edit` — предзаполнение, валидация, сохранение, ошибка, back, удаление, pending, тёмная тема;
- `/tasks/projects` — FAB, пустой/непустой список, safe-area, отсутствие старой кнопки;
- `/tasks/projects/:id/edit` — вход из меню активного/архивного проекта, предзаполнение, смена цвета/иконки, 409, ошибки, возврат, прямой URL;
- SSR: `/tasks/:id/edit` и `/tasks/projects/:id/edit` отдают скелетон и `meta`, без полей/данных.

- [ ] **Step 3: Прогнать полный набор проверок**

Run: `npm test`
Expected: PASS.

Run: `npm run typecheck`
Expected: PASS.

Run: `npm run build`
Expected: PASS.

- [ ] **Step 4: Проверить SSR вручную**

```bash
curl -s http://localhost:3000/tasks/42/edit | head -c 400
curl -s http://localhost:3000/tasks/projects/7/edit | head -c 400
```

Expected: в ответе есть публичный `meta` и скелетон; нет значений задачи/проекта, инпутов и палитры.

- [ ] **Step 5: Зафиксировать**

```bash
git add docs/specs/2026-11-11-task-project-editing/spec.md docs/specs/2026-11-11-task-project-editing/plan.md docs/agents/features/task-detail.md docs/agents/features/task-edit.md docs/agents/features/projects.md docs/agents/features/project-edit.md docs/agents/data-and-state.md docs/agents/ui.md docs/agents/qa.md AGENTS.md
git commit -m "docs: describe task and project editing"
```
