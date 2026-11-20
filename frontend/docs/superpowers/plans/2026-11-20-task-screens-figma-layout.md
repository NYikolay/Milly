# Task Screens Figma Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести вёрстку девяти экранов задачи к фреймам Figma без изменения API, маршрутов и поведения.

**Architecture:** Обновляем существующие компоненты на месте: общая карточка деталей/строки/скелетон, `SeriesScopeSelector`, экранные вью и скелетоны, шторки создания метки и модалки удаления. Поиск проекта переиспользует уже загруженные `GET /projects?limit=100` и общий helper фильтрации из быстрого создания. Выбор области серии остаётся в маршрутах после вью, чтобы не ломать мок-тесты и не прижимать его к навигации.

**Tech Stack:** React 19, TypeScript strict, Tailwind CSS 4, React Router 8, Vitest (`renderToStaticMarkup`, среда `node`).

**Spec:** `docs/specs/2026-11-20-task-screens-figma-layout/spec.md`

## Global Constraints

- Не менять API, React Query-ключи, Zustand, маршруты, `scope`, occurrence, завершение/удаление, валидации и тексты ошибок.
- Поиск проекта — только клиентская фильтрация существующего `projectsQueryOptions`; новых запросов и эндпоинтов нет.
- Только Tailwind CSS 4 и токены `app-*`; без `dark:` и хардкода цветов (исключения — `label.color.hex`/`project.color.hex`).
- Не менять `BottomSheetPrimaryAction` «Сохранить» и общие шторки расписания.
- Коммиты — по одному на задачу в ветке `feat/task-screens-figma-layout` (требование SDD).
- Тесты — Vitest, `*.test.ts` рядом с модулем, без jsdom/Testing Library.
- Финальная проверка: `npm test`, `npm run typecheck`, `npm run build`.

## Review Focus

- `SeriesScopeSelector` внизу не прижимается к навигации из-за `flex-1` у вью и не получает двойной `px-[15px]` в шторке срока.
- Поиск проекта: «Без проекта» остаётся первой строкой, фильтруются только реальные проекты, выбор и `PATCH` не меняются, при пустой выдаче видно «Ничего не найдено».
- Длинные названия задач/меток/проектов на 320px с текстом `16px`, бейджем `28px` и шевроном не выходят за карточку.
- Варианты удаления серии: описания переносятся на 2–3 строки, `py-[15px]` и `gap-[5px]` сохраняются на 320/412/448px.
- Счётчик метки показывает реальный `0/60`, поле остаётся `16px` (иначе iOS zoom), `maxLength=60` не меняется.

---

### Task 1: `SeriesScopeSelector` — геометрия и нижнее положение

**Files:**

- Modify: `app/components/tasks/schedule/series-scope-selector.tsx`
- Modify: `app/components/tasks/detail/task-due-sheet.tsx`
- Test: `app/components/tasks/schedule/series-scope-selector.test.ts`
- Test: `app/components/tasks/detail/task-due-sheet.test.ts`

**Interfaces:**

- Consumes: `TaskEditScope`, `selectSeriesScope`.
- Produces: `SeriesScopeSelectorProps.hintClassName?: string` (default `"px-[15px]"`); `SERIES_SCOPE_ALL_HINT` = `"Изменения применяются ко всем повторяющимся задачам серии."`; warning остаётся прежним.

- [ ] **Step 1: Обновить тест селектора**

В `series-scope-selector.test.ts` добавить в существующие тесты:

```ts
expect(html).toContain("rounded-[28px]");
expect(html).toContain("rounded-[25px]");
expect(html).toContain("gap-0");
expect(html).toContain("px-[15px]");
```

Заменить ожидание подсказки `all`:

```ts
expect(html).toContain(
  "Изменения применяются ко всем повторяющимся задачам серии.",
);
expect(html).toContain("Даты уже созданных задач не изменятся.");
```

Добавить тест на отключение бокового отступа подсказки:

```ts
it("allows removing the hint inset inside padded sheets", () => {
  const html = render({ value: "all", hintClassName: "px-0" });

  expect(html).toContain("px-0");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/schedule/series-scope-selector.test.ts`
Expected: FAIL на новых классах/тексте.

- [ ] **Step 3: Обновить `SeriesScopeSelector`**

- Контейнер: `flex h-[50px] items-stretch gap-0 rounded-[28px] bg-app-card p-[5px]`.
- Сегмент: `rounded-[25px]`, текст `text-[13px] leading-[1.4]`.
- Подсказки: общий контейнер `flex flex-col gap-0`; текст одной строкой
  с переносом для `all`:
  `SERIES_SCOPE_ALL_HINT` + `"\n"` + `SERIES_SCOPE_ALL_WARNING`,
  класс `whitespace-pre-line text-[13px] leading-[1.4] text-app-text-secondary`.
- Для `this` — только `SERIES_SCOPE_THIS_HINT`.
- Проп `hintClassName` применять к контейнеру подсказок через `cn`.
- `role`, `aria-checked`, `onClick`, `selectSeriesScope` не менять.

- [ ] **Step 4: Убрать двойной отступ в шторке срока**

В `task-due-sheet.tsx` передать `hintClassName="px-0"` в
`SeriesScopeSelector` внутри `footerSlot`.

- [ ] **Step 5: Запустить тесты**

Run: `npx vitest run app/components/tasks/schedule/series-scope-selector.test.ts app/components/tasks/detail/task-due-sheet.test.ts`
Expected: PASS.

---

### Task 2: Детали задачи — карточка, строки, кнопки, скелетон

**Files:**

- Modify: `app/components/tasks/detail/task-detail-card.tsx`
- Modify: `app/components/tasks/detail/task-detail-view.tsx`
- Modify: `app/components/tasks/detail/task-detail-skeleton.tsx`
- Test: `app/components/tasks/detail/task-detail-card.test.ts`
- Test: `app/components/tasks/detail/task-detail-view.test.ts`
- Test: `app/components/tasks/detail/task-detail-skeleton.test.ts`

**Interfaces:**

- Consumes: текущие пропсы `TaskDetailCard`/`TaskDetailView`.
- Produces: без изменения публичных сигнатур.

- [ ] **Step 1: Обновить тесты**

`task-detail-skeleton.test.ts`: заменить `h-[47px]` на `h-[51px]` (6 раз)
и добавить:

```ts
expect(html).toContain("rounded-[28px]");
```

`task-detail-card.test.ts`: в тест «renders all five property rows…»
добавить:

```ts
expect(html).toContain("rounded-[28px]");
expect(html).toContain("h-[51px]");
expect(html).toContain("size-[20px]");
expect(html).toContain("size-[18px]");
expect(html).toContain("text-[16px] leading-[1.3]");
```

`task-detail-view.test.ts`: в первый тест добавить:

```ts
expect(html).toContain("text-[16px] font-semibold");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("text-[16px] font-normal");
expect(html).toContain("gap-[8px]");
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/detail/task-detail-card.test.ts app/components/tasks/detail/task-detail-view.test.ts app/components/tasks/detail/task-detail-skeleton.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить `TaskDetailCard`**

- Карточка: `rounded-[28px] bg-app-card px-[15px] py-[15px]`.
- `DetailRow`: `h-[51px]`, `gap-[10px]` (для «Метки»/«Проект» —
  `gap-[11px]` через новый `gapClassName`); ведущая группа
  `gap-[10px]`; иконка `size-[20px]` (приоритет `size-[18px]`),
  подпись `text-[16px] leading-[1.3]`.
- Значение: без изменения `text-[13px] leading-[1.4]`, gap `5px`.
- Шеврон: `size-[18px]`.
- Строка редактирования: `h-[51px]`, `edit.svg` `size-[20px]`,
  gap `5px`, текст `text-[16px] leading-[1.3]`.
- Логику `isLast`, разделителей, `truncate`, fallback-цветов не менять.

- [ ] **Step 4: Обновить `TaskDetailView`**

- Заголовок «Описание»: `text-[16px] font-semibold leading-[1.4]`.
- Блок действий: `gap-[8px]`.
- Обе кнопки: `rounded-[28px] text-[16px] font-normal`.
- `footerAction`, `aria-busy`, `disabled`, `opacity-50` не менять.

- [ ] **Step 5: Обновить `TaskDetailSkeleton`**

- `DetailRowSkeleton`: `h-[51px]`, gap `10px`, иконка `20px`,
  подпись `16px`, значение `13px`, шеврон `18px`.
- `DetailRows`: `rounded-[28px]`.
- View-кнопки: `rounded-[28px]`.
- Edit-вариант: строки `51px`, карточка `28px`; кнопки можно оставить
  `rounded-[25px]`.

- [ ] **Step 6: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 3: Приоритет — карточка, строки, скелетон, селектор внизу

**Files:**

- Modify: `app/components/tasks/priority/task-priority-view.tsx`
- Modify: `app/components/tasks/priority/task-priority-skeleton.tsx`
- Modify: `app/routes/task-priority.tsx`
- Test: `app/components/tasks/priority/task-priority-view.test.ts`
- Test: `app/components/tasks/priority/task-priority-skeleton.test.ts`
- Test: `app/routes/task-priority.test.ts`

**Interfaces:**

- Consumes: `PRIORITY_OPTIONS`, `TaskPriorityViewProps`.
- Produces: без изменения пропсов; `TaskPriorityView` остаётся отдельным
  компонентом, селектор остаётся в маршруте.

- [ ] **Step 1: Обновить тесты**

`task-priority-view.test.ts`:

```ts
expect(html).toContain("rounded-[25px]");
expect(html).toContain("h-[52px]");
expect(html).toContain("gap-[15px]");
expect(html).toContain("text-[16px]");
```

`task-priority-skeleton.test.ts`: `h-[218px]` → `h-[237px]`,
`rounded-[20px]` → `rounded-[25px]`.

`task-priority.test.ts` в тесте серии добавить проверку порядка:

```ts
expect(html.indexOf("VIEW")).toBeLessThan(html.indexOf("Эта задача"));
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/priority/task-priority-view.test.ts app/components/tasks/priority/task-priority-skeleton.test.ts app/routes/task-priority.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить вью и скелетон**

- Карточка: `rounded-[25px]`.
- Строка: `h-[52px]` (последняя `h-[51px]`), gap `15px`, текст
  `text-[16px]`, внутренняя часть с `border-b`.
- Скелетон: карточка `h-[237px] rounded-[25px]`; остальные блоки без
  изменений.

- [ ] **Step 4: Перенести селектор вниз**

В `task-priority.tsx` content для загруженной задачи:

```tsx
content = (
  <div className="flex flex-col gap-2">
    <TaskPriorityView ... />
    {taskQuery.data.series_id !== null ? (
      <SeriesScopeSelector value={editScope} onChange={setEditScope} />
    ) : null}
  </div>
);
```

Убрать верхний `<div className="px-[15px] pt-[15px]">`. Внутренняя
обёртка без `flex-1` не даёт `flex-1` вью растянуться и прижать селектор
к нижней навигации; внешний контейнер маршрута не меняется.

- [ ] **Step 5: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 4: Общий helper поиска проектов

**Files:**

- Create: `app/lib/projects/project-search.ts`
- Create: `app/lib/projects/project-search.test.ts`
- Modify: `app/components/tasks/quick-add/project-step.tsx`
- Test: `app/components/tasks/quick-add/project-step.test.ts`

**Interfaces:**

- Consumes: `ProjectResponse`, `matchesSearchQuery`.
- Produces: `filterProjectsByName(projects: readonly ProjectResponse[], query: string): ProjectResponse[]`.
  `ProjectStep` продолжает экспортировать `filterProjectList` как
  алиас/реэкспорт, чтобы не ломать существующие импорты.

- [ ] **Step 1: Написать падающий тест helper**

```ts
import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "./types";

import { filterProjectsByName } from "./project-search";

const project: ProjectResponse = {
  id: 10,
  name: "Личное",
  description: null,
  icon: "book",
  color: { id: 4, slug: "green", name: "Зелёный", hex: "#16A34A" },
  progress: { total: 0, completed: 0, remaining: 0 },
  archived_at: null,
  created_at: "2026-11-06T09:00:00Z",
  updated_at: "2026-11-06T09:00:00Z",
};

describe("filterProjectsByName", () => {
  it("filters case-insensitively and trims spaces", () => {
    expect(filterProjectsByName([project], "лич")).toHaveLength(1);
    expect(filterProjectsByName([project], "ЛИЧ")).toHaveLength(1);
    expect(filterProjectsByName([project], "дом")).toHaveLength(0);
    expect(filterProjectsByName([project], "  ")).toHaveLength(1);
  });
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/projects/project-search.test.ts`
Expected: FAIL (модуль не найден).

- [ ] **Step 3: Реализовать helper и переиспользовать его**

`project-search.ts`:

```ts
import { matchesSearchQuery } from "~/lib/text-search";
import type { ProjectResponse } from "./types";

export function filterProjectsByName(
  projects: readonly ProjectResponse[],
  query: string,
): ProjectResponse[] {
  return projects.filter((project) => matchesSearchQuery(project.name, query));
}
```

В `project-step.tsx` заменить локальный `filterProjectList` на
реэкспорт:

```ts
export { filterProjectsByName as filterProjectList } from "~/lib/projects/project-search";
```

и использовать `filterProjectsByName` внутри компонента.

- [ ] **Step 4: Запустить тесты**

Run: `npx vitest run app/lib/projects/project-search.test.ts app/components/tasks/quick-add/project-step.test.ts`
Expected: PASS.

---

### Task 5: Выбор проекта — поиск, порядок, строки, скелетон, подпись серии

**Files:**

- Modify: `app/components/tasks/project/task-project-view.tsx`
- Modify: `app/components/tasks/project/task-project-skeleton.tsx`
- Modify: `app/routes/task-project.tsx`
- Test: `app/components/tasks/project/task-project-view.test.ts`
- Test: `app/components/tasks/project/task-project-skeleton.test.ts`
- Test: `app/routes/task-project.test.ts`

**Interfaces:**

- Consumes: `filterProjectsByName`.
- Produces: `TaskProjectView` получает внутренний `query`; публичные
  пропсы не меняются. Подпись серии остаётся в маршруте после вью.

- [ ] **Step 1: Обновить тесты**

`task-project-view.test.ts`:

```ts
expect(html).toContain('aria-label="Поиск проектов"');
expect(html).toContain('placeholder="Поиск"');
expect(html).toContain("rounded-[28px]");
expect(html).toContain("h-[59px]");
expect(html).toContain("text-[16px]");
expect(html.indexOf("Это позволит")).toBeLessThan(
  html.indexOf('aria-label="Поиск проектов"'),
);
expect(html.indexOf('aria-label="Поиск проектов"')).toBeLessThan(
  html.indexOf("Выберите к какому проекту"),
);
```

`task-project-skeleton.test.ts`: `rounded-[20px]` → `rounded-[28px]`,
добавить `h-[45px]` для поиска; `h-[265px]` остаётся.

`task-project.test.ts` в тесте серии добавить:

```ts
expect(html.indexOf("VIEW")).toBeLessThan(
  html.indexOf("Проект будет изменён для всех регулярных задач серии."),
);
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/project/task-project-view.test.ts app/components/tasks/project/task-project-skeleton.test.ts app/routes/task-project.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить `TaskProjectView`**

- Порядок: заголовок (`pt-[15px]`, без нижнего padding) →
  «Это позволит вам группировать и фильтровать свои задачи.» →
  `<div className="py-[15px]"><SearchField variant="stroke" ... /></div>` →
  «Выберите к какому проекту привязать задачу» → карточка.
- Локальный `useState("")` для запроса; `const filteredProjects =
filterProjectsByName(projects, query)`.
- Rows: «Без проекта» + `filteredProjects`; высота `59px`
  (последняя `58px`), gap `15px`, внутренний gap `10px`, текст `16px`.
- Карточка: `rounded-[28px]`.
- При непустом запросе без совпадений — «Ничего не найдено»
  (`text-[15px] leading-[1.3] text-app-text-secondary`) под карточкой.
- Убрать нижний «Это позволит…» (переехал наверх).
- Loading/error внутри карточки не менять.

- [ ] **Step 4: Обновить скелетон**

Повторить порядок: заголовок (`pt-[15px]`, без нижнего padding),
подзаголовок, поиск `h-[45px]` (`rounded-[28px]`), подсказка, карточка
`h-[265px] rounded-[28px]`, нижняя подпись.

- [ ] **Step 5: Обновить маршрут**

В `task-project.tsx` переставить подпись серии после `TaskProjectView`:

```tsx
content = (
  <div className="flex flex-col gap-2">
    <TaskProjectView ... />
    {isSeries ? (
      <p className="px-[15px] text-[13px] leading-[1.4] text-app-text-secondary">
        Проект будет изменён для всех регулярных задач серии.
      </p>
    ) : null}
  </div>
);
```

Внутренняя обёртка без `flex-1` нужна, чтобы `flex-1` у вью не прижимал
подпись к нижней навигации.

- [ ] **Step 6: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 6: Метки — поиск перед созданием, строки, скелетон, селектор внизу

**Files:**

- Modify: `app/components/tasks/labels/task-labels-view.tsx`
- Modify: `app/components/tasks/labels/task-labels-skeleton.tsx`
- Modify: `app/routes/task-labels.tsx`
- Test: `app/components/tasks/labels/task-labels-view.test.ts`
- Test: `app/components/tasks/labels/task-labels-skeleton.test.ts`
- Test: `app/routes/task-labels.test.ts`

**Interfaces:**

- Consumes: `filterLabels`, `SearchField`, `SeriesScopeSelector`.
- Produces: без изменения публичных пропсов; порядок блоков меняется.

- [ ] **Step 1: Обновить тесты**

`task-labels-view.test.ts`:

```ts
expect(html.indexOf('aria-label="Поиск меток"')).toBeLessThan(
  html.indexOf("Создать метку"),
);
expect(html).toContain("rounded-[25px]");
expect(html).toContain("h-[52px]");
expect(html).toContain("gap-[10px]");
expect(html).toContain("text-[16px]");
expect(html).toContain("text-[16px] font-semibold");
```

`task-labels-skeleton.test.ts`: `rounded-[20px]` → `rounded-[25px]`,
`h-[134px]` → `h-[133px]`; порядок поиска до кнопки проверить через
`indexOf`.

`task-labels.test.ts` в тесте серии:

```ts
expect(html.indexOf("VIEW")).toBeLessThan(html.indexOf("Эта задача"));
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/labels/task-labels-view.test.ts app/components/tasks/labels/task-labels-skeleton.test.ts app/routes/task-labels.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить `TaskLabelsView`**

- Заголовок: `px-[15px] pt-[15px]`, без нижнего padding; подзаголовок
  с gap `8px`.
- Поиск: `variant="stroke"`, обёртка `py-[15px]`, до кнопки создания.
- Кнопка создания: `rounded-[25px]`, иконка `20px`, gap `5px`,
  текст `text-[16px] font-semibold`.
- Карточка: `rounded-[25px]`.
- Строка: `h-[52px]` (последняя `51px`), gap `15px`, внутренний
  `gap-[10px]`, текст `text-[16px]`.
- Пустые/загрузочные/ошибочные состояния и скрытие поиска не менять.

- [ ] **Step 4: Обновить скелетон**

Заголовок (`pt-[15px]`, без нижнего padding) и подзаголовок; поиск
`h-[45px] rounded-[28px]` перед кнопкой, кнопка `50px`, карточка
`h-[133px] rounded-[25px]`.

- [ ] **Step 5: Перенести селектор вниз**

В `task-labels.tsx` обернуть `TaskLabelsView` и селектор в
`div className="flex flex-col gap-2"` (без `flex-1`); для серии
`SeriesScopeSelector` идёт после вью, без верхнего
`px-[15px] pt-[15px]`.

- [ ] **Step 6: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 7: Напоминания — карточки, поля, скелетон, селектор внизу

**Files:**

- Modify: `app/components/tasks/reminders/task-reminders-view.tsx`
- Modify: `app/components/tasks/reminders/task-reminders-skeleton.tsx`
- Modify: `app/routes/task-reminders.tsx`
- Test: `app/components/tasks/reminders/task-reminders-view.test.ts`
- Test: `app/components/tasks/reminders/task-reminders-skeleton.test.ts`
- Test: `app/routes/task-reminders.test.ts`

**Interfaces:**

- Consumes: `SelectField`, `TimeInput`, `Switch`, `SeriesScopeSelector`.
- Produces: без изменения публичных пропсов.

- [ ] **Step 1: Обновить тесты**

`task-reminders-view.test.ts`:

```ts
expect(html).toContain("rounded-[25px]");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("gap-[10px]");
expect(html).toContain("h-[49px]");
expect(html).toContain(
  "Milly напомнит о задаче в Telegram по заданным Вами критериям.",
);
```

`task-reminders-skeleton.test.ts`: `rounded-[20px]` → `rounded-[25px]`.

`task-reminders.test.ts` в тесте серии:

```ts
expect(html.indexOf("VIEW")).toBeLessThan(html.indexOf("Эта задача"));
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/reminders/task-reminders-view.test.ts app/components/tasks/reminders/task-reminders-skeleton.test.ts app/routes/task-reminders.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить вью**

- Описание: новый текст из теста.
- Мастер: `rounded-[25px]`, подпись `text-[16px]`.
- Карточки правил: `rounded-[28px]`, `gap-[10px]`, шапки
  `text-[16px]`.
- Поле количества: `h-[49px]`.
- `SelectField` единицы и периода: `size="large"`.
- `TimeInput`: `size="compact"`.
- Подсказки/ошибки не менять.

- [ ] **Step 4: Обновить скелетон и маршрут**

Скелетон: мастер `rounded-[25px]`, `h-[58px]`.
В `task-reminders.tsx` обернуть `TaskRemindersView` и селектор в
`div className="flex flex-col gap-2"` (без `flex-1`); для серии
`SeriesScopeSelector` идёт после вью, без верхнего
`px-[15px] pt-[15px]`.

- [ ] **Step 5: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 8: Шторка создания метки — форма и цвет

**Files:**

- Modify: `app/components/tasks/labels/create-label-form.tsx`
- Modify: `app/components/tasks/labels/label-color-step.tsx`
- Test: `app/components/tasks/labels/create-label-form.test.ts`
- Test: `app/components/tasks/labels/label-color-step.test.ts`
- Test: `app/components/tasks/labels/create-label-sheet.test.ts`

**Interfaces:**

- Consumes: `LABEL_NAME_MAX_LENGTH`.
- Produces: без изменения пропсов; счётчик использует текущий лимит.

- [ ] **Step 1: Обновить тесты**

`create-label-form.test.ts`:

```ts
expect(html).toContain("pt-[15px]");
expect(html).toContain("6/60");
expect(html).toContain("h-[50px]");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("bg-app-stroke");
expect(html).toContain("text-[16px]");
expect(html).toContain("size-[18px]");
```

Тест счётчика использовать с `initialName: "Срочно"` (6 символов).

`label-color-step.test.ts`:

```ts
expect(html).toContain("text-[16px]");
```

`create-label-sheet.test.ts`: `bodyClassName` остаётся
`"px-[15px] pt-[15px]"`.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/labels/create-label-form.test.ts app/components/tasks/labels/label-color-step.test.ts app/components/tasks/labels/create-label-sheet.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить `CreateLabelForm`**

- Корень формы: `pt-[15px]`.
- Подпись «Название *»: `text-[16px]`; справа счётчик
  `{name.length}/{LABEL_NAME_MAX_LENGTH}` — `text-[13px] leading-[1.4]
text-app-input-hint`.
- Input: `h-[50px] rounded-[28px] bg-app-stroke border-app-stroke`,
  текст `16px`; `maxLength` не менять.
- Блок названия: отступ `15px` до подписи «Цвет».
- «Цвет»: `text-[16px]`.
- Строка цвета: текст `text-[16px]`, шеврон `size-[18px]`.

- [ ] **Step 4: Обновить `LabelColorStep`**

Название цвета: `text-[16px] leading-[1.3]`; остальное (52px,
gap5, check24, circle18, dividers) не менять.

- [ ] **Step 5: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 9: Модалки удаления

**Files:**

- Modify: `app/components/tasks/detail/delete-task-modal.tsx`
- Modify: `app/components/tasks/detail/delete-task-scope-sheet.tsx`
- Test: `app/components/tasks/detail/delete-task-modal.test.ts`
- Test: `app/components/tasks/detail/delete-task-scope-sheet.test.ts`

**Interfaces:**

- Consumes: `DELETE_TASK_SCOPE_OPTIONS`, `TaskDeleteScope`.
- Produces: без изменения сигнатур; обновляются тексты описаний.

- [ ] **Step 1: Обновить тесты**

`delete-task-modal.test.ts`:

```ts
expect(html).toContain("text-[16px] font-normal");
expect(html).toContain("text-[16px] font-semibold");
```

`delete-task-scope-sheet.test.ts` заменить описания:

```ts
expect(html).toContain("Будет удалён только выбранный экземпляр");
expect(html).toContain("Будут удалены эта и все последующие записи серии");
expect(html).toContain("Будут удалены все задачи серии, включая выполненные");
expect(html).toContain("py-[15px]");
expect(html).toContain("gap-[5px]");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("text-[16px] font-semibold");
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/detail/delete-task-modal.test.ts app/components/tasks/detail/delete-task-scope-sheet.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить модалку подтверждения**

Заголовок: `text-[16px] font-normal leading-[1.3]`.
Действие и «Отмена»: `text-[16px] font-semibold`.
Геометрию панелей, `disabled`, `aria-busy`, ошибку не менять.

- [ ] **Step 4: Обновить шторку области**

- Панель: `rounded-[28px] bg-app-card p-[15px] gap-[15px]`.
- Заголовок: `text-[16px] font-normal`.
- Варианты: первый без верхнего padding, остальные `pt-[15px]`,
  все `pb-[15px]`, gap `5px`.
- Названия: `text-[16px] font-semibold`; описания —
  `text-[13px] leading-[1.4]`.
- «Отмена»: `text-[16px] font-semibold`.
- Описания заменить на тексты из Step 1.

- [ ] **Step 5: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 10: Документация и полная проверка

**Files:**

- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/features/task-detail.md`
- Modify: `docs/agents/features/task-priority.md`
- Modify: `docs/agents/features/task-project.md`
- Modify: `docs/agents/features/task-labels.md`
- Modify: `docs/agents/features/reminders.md`
- Modify: `docs/agents/features/task-scheduling.md`
- Modify: `docs/agents/features/search.md`
- Modify: `docs/agents/features/today-tasks.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/specs/2026-11-18-today-tasks-figma-layout/spec.md`
- Modify: `AGENTS.md`

- [ ] **Step 1: Обновить UI-документацию**

- `ui.md`: карточки деталей `28`, приоритет/метки `25`, проект `28`,
  строки `51/52/59`, detail-иконки `20`, шеврон `18`, кнопки деталей
  `28/16`, мастер напоминаний `25/16`, карточки правил `28`, поля
  `49/51`, `SeriesScopeSelector` `28/25`, поиск на экранах проекта и
  меток `stroke`.
- `task-detail.md`: новые размеры карточки/строк/кнопок.
- `task-priority.md`: карточка `25`, строки `52`, селектор внизу.
- `task-project.md`: поиск, порядок блоков, строки `59`, подпись серии
  внизу, `radius 28`.
- `task-labels.md`: поиск перед созданием, кнопка `16 SemiBold`,
  строки `52`, счётчик метки `0/60`, поле `50/28`.
- `reminders.md`: мастер/карточки/поля и селектор внизу.
- `task-scheduling.md`: `hintClassName` и положение селектора.
- `qa.md`: чеклисты для девяти фреймов.
- `AGENTS.md`: добавить `app/lib/projects/project-search.ts` в карту.
- Baseline docs sync из review Task 0: в `search.md` и `qa.md` поднять
  оставшиеся ссылки OptionChip/TodayTaskRow с `12px` до `13px`; в
  `docs/specs/2026-11-18-today-tasks-figma-layout/spec.md` вернуть высоту
  плейсхолдера меты скелетона `12px` (строка 147) и синхронизировать
  прогресс `4px → 5px`; в `today-tasks.md` синхронизировать прогресс
  `4px → 5px`.

- [ ] **Step 2: Проверить, что документация не противоречит коду**

Run: `npx prettier --check docs/agents/ui.md docs/agents/features/task-detail.md docs/agents/features/task-priority.md docs/agents/features/task-project.md docs/agents/features/task-labels.md docs/agents/features/reminders.md docs/agents/features/task-scheduling.md docs/agents/qa.md AGENTS.md`
Expected: без ошибок (если prettier доступен; иначе пропустить).

- [ ] **Step 3: Полный прогон тестов**

Run: `npm test`
Expected: все тесты PASS.

- [ ] **Step 4: Типы**

Run: `npm run typecheck`
Expected: без ошибок.

- [ ] **Step 5: Сборка**

Run: `npm run build`
Expected: успешная production-сборка.

- [ ] **Step 6: Просмотреть diff**

Run: `git diff --stat && git diff`
Expected: только перечисленные файлы, без случайных изменений и
секретов.
