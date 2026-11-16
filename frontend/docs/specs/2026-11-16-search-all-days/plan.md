# «Поиск задач»: все дни, группировка и бесконечная подгрузка — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перевести `/tasks/search` с одного дня на все доступные дни (`сегодня…+90`), сгруппировать задачи по `due_date`, показывать по 4 задачи на день с «Посмотреть все (N)»/«Свернуть» и подгружать следующие страницы при прокрутке.

**Architecture:** `useSearchTasksData` переходит на `useInfiniteQuery` с курсором backend. Страницы склеиваются, фильтруются на клиенте (метки/статус) и группируются чистым помощником по `due_date`. `SearchResults` рендерит секции дней через `SearchDayGroup`; раскрытые даты — локальный `Set` маршрута. Сентинел на `IntersectionObserver` догружает страницы, с защитой от `isPlaceholderData` и отдельных состояний первой/следующей ошибки.

**Tech Stack:** React 19, React Router 8 Framework Mode, TypeScript 5.9 strict, Tailwind CSS 4, `@tanstack/react-query` 5, Vitest (среда `node`, `renderToStaticMarkup`).

**Spec:** `docs/specs/2026-11-16-search-all-days/spec.md`

## Global Constraints

- Backend, OpenAPI, `label_ids` и параметры диапазона дат не меняются.
- «Все дни» — существующий `GET /tasks` без `date`: `[сегодня, сегодня + 90]` включительно в таймзоне пользователя.
- `date = null` означает «все дни», а не «сегодня»; конкретная дата, включая прошедшую, — активный фильтр.
- `SEARCH_PAGE_SIZE = 30`; лимит предпросмотра дня — `4`.
- API, `TaskListResponse`, `POST occurrence/complete`, occurrence-маршруты и `TaskTarget` не меняются.
- Метки и статус остаются клиентским фильтром по загруженным страницам; `filterTasksForDisplay` применяется после склейки страниц.
- Только Tailwind CSS 4 и токены `app-*`; без `dark:`, хардкода цветов и новых зависимостей.
- TypeScript strict, без `any`; типы через `import type`; файлы — `kebab-case`, компоненты — `PascalCase`.
- Не обращаться к `window`/`document` на верхнем уровне модулей.
- Тесты — Vitest (среда `node`), `app/**/*.test.ts`, `renderToStaticMarkup`; jsdom и Testing Library не использовать.
- Мутации проверять через фабрики опций с реальным `QueryClient`.
- Проверки: `npm test`, `npm run typecheck`, `npm run build`. Линтера нет; `npm run lint` не добавлять.
- Не коммитить без явной просьбы пользователя.

## Review Focus

- **Смена фильтров/текста при видимом сентинеле:** `isPlaceholderData` должен блокировать `fetchNextPage`; иначе уйдёт курсор старого запроса и backend вернёт `400 Invalid pagination cursor`.
- **День на границе страниц:** задачи одного `due_date`, пришедшие в разных `pages`, должны попасть в одну группу; только последняя загруженная группа может быть неполной.
- **Фильтр меток/статуса скрывает всё загруженное:** нельзя показывать `SearchEmptyCard`, пока есть `next_cursor`; подгрузка должна продолжаться до первой видимой задачи или конца списка.
- **Завершение задачи со второй страницы:** `findTask` обязан искать по всем страницам, иначе возврат задачи (`uncomplete`) ошибочно считается виртуальным; optimistic/success должны сохранять `pageParams`, `next_cursor` и ссылки незатронутых страниц.
- **Раскрытие дня:** остальные дни не исчезают и не переставляются; «Свернуть» стоит после последней задачи раскрытого дня; короткий список автоматически догружается, а ошибка следующей страницы не скрывает уже загруженное.

---

### Task 1: Семантика даты и query-модель

**Files:**
- Modify: `app/lib/tasks/search-filters.ts`
- Test: `app/lib/tasks/search-filters.test.ts`

**Interfaces:**
- Produces: `SEARCH_PAGE_SIZE = 30`.
- Produces: `buildSearchTaskListQuery(filters: SearchTaskFilters, query: string): TaskListQuery` — без `today`; `date` только при `filters.date !== null`, `limit: SEARCH_PAGE_SIZE`.
- Removes: `resolveFilterDate`, `normalizeFilterDate`.
- Keeps: `isDateFilterActive(filters): boolean` как `filters.date !== null`.

- [ ] **Step 1: Обновить тесты `search-filters.test.ts`**

Заменить кейсы `resolveFilterDate`/`normalizeFilterDate` и точного объекта запроса на:

```ts
it("omits date by default and uses the search page size", () => {
  expect(
    buildSearchTaskListQuery(
      { ...createDefaultSearchFilters(), projectIds: [2], priorities: ["neither"], status: "open" },
      "  ",
    ),
  ).toEqual({
    project_ids: [2],
    priorities: ["neither"],
    status: "open",
    recurrence: "all",
    limit: 30,
    q: undefined,
  });
});

it("sends a concrete date including today", () => {
  expect(
    buildSearchTaskListQuery(
      { ...createDefaultSearchFilters(), date: TODAY },
      "",
    ).date,
  ).toBe(TODAY);
});

it("treats null date as all days and a concrete date as active", () => {
  expect(isDateFilterActive(createDefaultSearchFilters())).toBe(false);
  expect(
    isDateFilterActive({ ...createDefaultSearchFilters(), date: TODAY }),
  ).toBe(true);
});
```

Импортировать `isDateFilterActive`/`SEARCH_PAGE_SIZE`; убрать импорты удалённых функций.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/lib/tasks/search-filters.test.ts`
Expected: FAIL — `buildSearchTaskListQuery` всё ещё требует `today` и возвращает `limit: 100`/`date`.

- [ ] **Step 3: Обновить `search-filters.ts`**

Добавить `SEARCH_PAGE_SIZE = 30`. Изменить сигнатуру и тело `buildSearchTaskListQuery`: включать `date` только через условный спред при `filters.date !== null` (не отправлять ключ со значением `undefined`), `limit: SEARCH_PAGE_SIZE`. Удалить `resolveFilterDate` и `normalizeFilterDate`. Оставить `isDateFilterActive` без изменений.

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/lib/tasks/search-filters.test.ts`
Expected: PASS.

---

### Task 2: Группировка по дням и заголовок дня

**Files:**
- Create: `app/lib/tasks/search-day-groups.ts`
- Create: `app/lib/tasks/search-day-groups.test.ts`
- Modify: `app/lib/tasks/date-time.ts`
- Test: `app/lib/tasks/date-time.test.ts`

**Interfaces:**
- Produces: `SEARCH_DAY_PREVIEW_LIMIT = 4`.
- Produces:
  ```ts
  export interface SearchTaskDayGroup {
    date: string;
    tasks: TaskResponse[];
  }

  export function groupSearchTasksByDate(
    tasks: readonly TaskResponse[],
  ): SearchTaskDayGroup[];
  ```
- Produces: `formatSearchDayLabel(date: string, today: string): string` в `date-time.ts`.

- [ ] **Step 1: Написать падающие тесты группировки**

В `search-day-groups.test.ts` (локальная фабрика `task()` с `due_date`):

```ts
it("groups tasks by due_date preserving input order", () => {
  const groups = groupSearchTasksByDate([
    task({ id: 1, due_date: "2026-11-16" }),
    task({ id: 2, due_date: "2026-11-16" }),
    task({ id: 3, due_date: "2026-11-17" }),
  ]);

  expect(groups).toEqual([
    { date: "2026-11-16", tasks: [expect.objectContaining({ id: 1 }), expect.objectContaining({ id: 2 })] },
    { date: "2026-11-17", tasks: [expect.objectContaining({ id: 3 })] },
  ]);
});

it("merges a date split across pages even when input repeats it later", () => {
  const groups = groupSearchTasksByDate([
    task({ id: 1, due_date: "2026-11-16" }),
    task({ id: 2, due_date: "2026-11-17" }),
    task({ id: 3, due_date: "2026-11-16" }),
  ]);

  expect(groups.map((group) => group.date)).toEqual([
    "2026-11-16",
    "2026-11-17",
  ]);
  expect(groups[0].tasks.map((item) => item.id)).toEqual([1, 3]);
});

it("returns no empty days for an empty list", () => {
  expect(groupSearchTasksByDate([])).toEqual([]);
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/lib/tasks/search-day-groups.test.ts`
Expected: FAIL — модуль/функция не существуют.

- [ ] **Step 3: Реализовать `groupSearchTasksByDate`**

Использовать `Map<string, TaskResponse[]>`, сохраняющий первое появление даты: при повторной дате добавлять задачи в существующую группу, а не создавать новую. Экспортировать `SEARCH_DAY_PREVIEW_LIMIT = 4`.

- [ ] **Step 4: Добавить падающие тесты `formatSearchDayLabel`**

В `date-time.test.ts`:

```ts
it("labels today, tomorrow and other days", () => {
  expect(formatSearchDayLabel("2026-11-16", "2026-11-16")).toBe("Сегодня");
  expect(formatSearchDayLabel("2026-11-17", "2026-11-16")).toBe("Завтра");
  expect(formatSearchDayLabel("2026-11-18", "2026-11-16")).toBe("18.11.2026");
  expect(formatSearchDayLabel("2026-11-15", "2026-11-16")).toBe("15.11.2026");
});
```

- [ ] **Step 5: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/lib/tasks/date-time.test.ts`
Expected: FAIL — `formatSearchDayLabel` не экспортирована.

- [ ] **Step 6: Реализовать `formatSearchDayLabel`**

Сравнить строки с `today` и `addDays(today, 1)`; иначе вернуть `formatNumericDate(date)`. Не парсить дату через `new Date()`.

- [ ] **Step 7: Запустить тесты**

Run: `npm test -- app/lib/tasks/search-day-groups.test.ts app/lib/tasks/date-time.test.ts`
Expected: PASS.

---

### Task 3: Infinite-кэш и оптимистичное завершение

**Files:**
- Modify: `app/lib/tasks/search-tasks-cache.ts`
- Test: `app/lib/tasks/search-tasks-cache.test.ts`

**Interfaces:**
- Produces: `type SearchTasksData = InfiniteData<TaskListResponse, string | null>`.
- Produces: `searchTasksQueryKey(timeZone: string, dateKey: string, query: string, filters: SearchTaskFilters)` — параметр `date` переименован в `dateKey`.
- Produces:
  ```ts
  export function flattenSearchTasks(data: SearchTasksData | undefined): TaskResponse[];
  export function findSearchTask(
    data: SearchTasksData | undefined,
    target: TaskTarget,
  ): TaskResponse | undefined;
  export function applySearchTaskCompletionToPages(
    data: SearchTasksData | undefined,
    target: TaskTarget,
    completedAt: string | null,
  ): SearchTasksData | undefined;
  export function replaceSearchTaskInPages(
    data: SearchTasksData | undefined,
    updatedTask: TaskResponse,
  ): SearchTasksData | undefined;
  ```
- Consumes: `findTaskByTarget`, `replaceTaskInList`, `applyCompletionFields`, `hasCompletionChanged`, `sameTaskTarget` из `completion-cache.ts`.
- Removes: плоский `applySearchTaskCompletion` (заменяется страничной версией).

- [ ] **Step 1: Переписать тесты `search-tasks-cache.test.ts` на `InfiniteData`**

Фикстура:

```ts
function data(): SearchTasksData {
  return {
    pages: [
      { items: [task({ id: 1 })], next_cursor: "p2" },
      { items: [task({ id: 2 })], next_cursor: null },
    ],
    pageParams: [null, "p2"],
  };
}
```

Добавить кейсы:

```ts
it("flattens all pages in order", () => {
  expect(flattenSearchTasks(data()).map((item) => item.id)).toEqual([1, 2]);
  expect(flattenSearchTasks(undefined)).toEqual([]);
});

it("finds a task on a later page", () => {
  expect(findSearchTask(data(), { kind: "task", taskId: 2 })?.id).toBe(2);
});

it("updates only the matching page and preserves page params and cursors", () => {
  const source = data();
  const next = applySearchTaskCompletionToPages(
    source,
    { kind: "task", taskId: 2 },
    "2026-11-16T10:00:00.000Z",
  );

  expect(next?.pages[0]).toBe(source.pages[0]);
  expect(next?.pages[1].next_cursor).toBeNull();
  expect(next?.pageParams).toEqual([null, "p2"]);
  expect(next?.pages[1].items[0].completed_at).toBe("2026-11-16T10:00:00.000Z");
});

it("returns the same data when the task is absent or unchanged", () => {
  const source = data();
  expect(
    applySearchTaskCompletionToPages(source, { kind: "task", taskId: 99 }, null),
  ).toBe(source);
});

it("replaces a virtual occurrence with its persisted version across pages", () => {
  const source = {
    pages: [{ items: [virtualTask()], next_cursor: null }],
    pageParams: [null],
  };
  const next = replaceSearchTaskInPages(source, persistedOccurrence());
  expect(next.pages[0].items[0].id).toBe(42);
  expect(next.pageParams).toEqual([null]);
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/lib/tasks/search-tasks-cache.test.ts`
Expected: FAIL — новые экспорты отсутствуют, тип не `InfiniteData`.

- [ ] **Step 3: Реализовать страничные помощники**

`flattenSearchTasks` — `data?.pages.flatMap((page) => page.items) ?? []`.
`findSearchTask` — `findTaskByTarget(flattenSearchTasks(data), target)`.
`applySearchTaskCompletionToPages` — пройти по страницам, заменить только те, где `findTaskByTarget` нашёл target и `hasCompletionChanged`; сохранить `pageParams` и `next_cursor`; при отсутствии изменений вернуть исходную ссылку.
`replaceSearchTaskInPages` — заменить во всех страницах, где `sameTaskTarget`/`sameTask` совпал, сохранив остальные страницы и `pageParams`; не создавать новые объекты страниц без изменений.

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/lib/tasks/search-tasks-cache.test.ts`
Expected: PASS.

---

### Task 4: Infinite-запрос, курсор и guard подгрузки

**Files:**
- Create: `app/lib/tasks/search-pagination.ts`
- Create: `app/lib/tasks/search-pagination.test.ts`
- Modify: `app/hooks/use-search-tasks.ts`
- Test: `app/hooks/use-search-tasks.test.ts`
- Test: `app/lib/tasks/tasks-api.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface SearchPaginationState {
    hasNextPage: boolean;
    isFetchingNextPage: boolean;
    isFetchNextPageError: boolean;
    isPlaceholderData: boolean;
  }

  export function shouldLoadNextPage(state: SearchPaginationState): boolean;
  ```
- Produces:
  ```ts
  export function useSearchTasksData(
    timeZone: string,
    query: string,
    filters: SearchTaskFilters,
  );
  export function useToggleSearchTaskCompletion(
    timeZone: string,
    query: string,
    filters: SearchTaskFilters,
  );
  ```
- Consumes: `SearchTasksData`, `findSearchTask`,
  `applySearchTaskCompletionToPages`, `replaceSearchTaskInPages` из Task 3;
  `buildSearchTaskListQuery`/`SEARCH_PAGE_SIZE` из Task 1.

- [ ] **Step 1: Написать падающие тесты `shouldLoadNextPage`**

```ts
it("loads only when a next page exists and nothing is in flight", () => {
  expect(
    shouldLoadNextPage({
      hasNextPage: true,
      isFetchingNextPage: false,
      isFetchNextPageError: false,
      isPlaceholderData: false,
    }),
  ).toBe(true);
});

it("blocks stale placeholder data and errors", () => {
  const base = {
    hasNextPage: true,
    isFetchingNextPage: false,
    isFetchNextPageError: false,
    isPlaceholderData: false,
  };
  expect(shouldLoadNextPage({ ...base, isPlaceholderData: true })).toBe(false);
  expect(shouldLoadNextPage({ ...base, isFetchingNextPage: true })).toBe(false);
  expect(shouldLoadNextPage({ ...base, isFetchNextPageError: true })).toBe(false);
  expect(shouldLoadNextPage({ ...base, hasNextPage: false })).toBe(false);
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/lib/tasks/search-pagination.test.ts`
Expected: FAIL — модуль не существует.

- [ ] **Step 3: Реализовать `shouldLoadNextPage`**

Вернуть `hasNextPage && !isFetchingNextPage && !isFetchNextPageError && !isPlaceholderData`.

- [ ] **Step 4: Обновить тесты `use-search-tasks.test.ts` под `useInfiniteQuery`**

Заменить мок `useQuery` на `useInfiniteQuery`. Проверить:

```ts
it("builds an infinite query with all-days key and cursor page params", async () => {
  useInfiniteQueryMock.mockReturnValue({ data: undefined });
  vi.mocked(fetchTasks).mockResolvedValue({ items: [], next_cursor: "next" });

  useSearchTasksData(TIME_ZONE, QUERY, createDefaultSearchFilters());

  const options = useInfiniteQueryMock.mock.calls[0][0] as {
    queryKey: unknown;
    initialPageParam: unknown;
    getNextPageParam: (lastPage: TaskListResponse) => unknown;
    queryFn: (context: { signal: AbortSignal; pageParam: string | null }) => Promise<unknown>;
    placeholderData: unknown;
  };

  expect(options.queryKey).toEqual(
    searchTasksQueryKey(TIME_ZONE, "all", QUERY, createDefaultSearchFilters()),
  );
  expect(options.initialPageParam).toBeNull();
  expect(options.getNextPageParam({ items: [], next_cursor: "next" })).toBe("next");
  expect(options.getNextPageParam({ items: [], next_cursor: null })).toBeUndefined();
  expect(options.placeholderData).toBe(keepPreviousData);

  await options.queryFn({ signal: new AbortController().signal, pageParam: "cursor-1" });
  expect(fetchTasks).toHaveBeenCalledWith(
    { ...buildSearchTaskListQuery(createDefaultSearchFilters(), QUERY), cursor: "cursor-1" },
    expect.any(AbortSignal),
  );
});
```

Обновить мутационные тесты: сидировать `SearchTasksData`, проверять optimistic на второй странице, возврат задачи со второй страницы, сохранение `pageParams`/`next_cursor`, откат, success и `onSettled`.

- [ ] **Step 5: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/hooks/use-search-tasks.test.ts`
Expected: FAIL — хук использует `useQuery`, mutation-адаптеры плоские.

- [ ] **Step 6: Перевести `use-search-tasks.ts` на `useInfiniteQuery`**

Ключ: `searchTasksQueryKey(timeZone, filters.date ?? "all", query, filters)`.
`queryFn` добавляет `cursor: pageParam ?? undefined` к `buildSearchTaskListQuery(filters, query)`.
`initialPageParam: null`, `getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined`, `placeholderData: keepPreviousData`.
Мутационные опции типизировать `SearchTasksData`; `findTask` — `findSearchTask`; `applyOptimistic` — `applySearchTaskCompletionToPages`; `applySuccess` — `replaceSearchTaskInPages`.

- [ ] **Step 7: Добавить тест cursor в `tasks-api.test.ts`**

```ts
it("serializes limit and cursor", () => {
  expect(buildTaskListPathForTest({ limit: 30, cursor: "abc" })).toBe(
    "/tasks?limit=30&cursor=abc",
  );
});
```

Если `buildTaskListPath` приватная, тестировать через `fetchTasks` и мок `apiRequest`, либо экспортировать только для теста не нужно — замокать `apiRequest` и проверить путь.

- [ ] **Step 8: Запустить тесты**

Run: `npm test -- app/lib/tasks/search-pagination.test.ts app/hooks/use-search-tasks.test.ts app/lib/tasks/tasks-api.test.ts`
Expected: PASS.

---

### Task 5: Фильтр даты «Все дни»

**Files:**
- Modify: `app/components/tasks/search/filters/date-filter-step.tsx`
- Modify: `app/components/tasks/search/filters/search-filters-sheet.tsx`
- Test: `app/components/tasks/search/filters/date-filter-step.test.ts`
- Test: `app/components/tasks/search/filters/search-filters-sheet.test.ts`

**Interfaces:**
- Produces: `DateFilterStepProps`:
  ```ts
  interface DateFilterStepProps {
    today: string;
    initialDate: string | null;
    onApply: (date: string | null) => void;
  }
  ```
- Consumes: `FilterOptionRow` из соседнего модуля.

- [ ] **Step 1: Переписать тест `DateFilterStep`**

```ts
it("renders all-days selected by default and applies null", () => {
  const onApply = vi.fn();
  const html = renderToStaticMarkup(
    createElement(DateFilterStep, {
      today: "2026-11-16",
      initialDate: null,
      onApply,
    }),
  );

  expect(html).toContain("Все дни");
  expect(html).toContain('aria-checked="true"');
  expect(html).toContain("Показать задачи за все дни");
  expect(html).toContain("Ноябрь 2026");
  expect(html).toContain("Готово");
});

it("renders a concrete date caption", () => {
  const html = renderToStaticMarkup(
    createElement(DateFilterStep, {
      today: "2026-11-16",
      initialDate: "2026-11-01",
      onApply: vi.fn(),
    }),
  );

  expect(html).toContain("Показать все задачи на 01.11.2026");
  expect(html).not.toContain('aria-checked="true"');
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/tasks/search/filters/date-filter-step.test.ts`
Expected: FAIL — компонент не принимает `null` и не рендерит «Все дни».

- [ ] **Step 3: Реализовать `DateFilterStep`**

Локальное состояние `useState<string | null>(initialDate)`.
Над календарём — `FilterOptionRow` с `label="Все дни"`, `role="radio"`, `selected={selectedDate === null}`, `showSeparator`, `onClick={() => setSelectedDate(null)}`.
Календарь: `value={selectedDate ?? today}`.
Подпись: `selectedDate === null ? "Показать задачи за все дни" : \`Показать все задачи на ${formatNumericDate(selectedDate)}\``.
`Готово` вызывает `onApply(selectedDate)`.

- [ ] **Step 4: Обновить `search-filters-sheet.tsx`**

`initialDate={state.draft.date}`, `onApply={(date) => onApplyStep({ date })}`; убрать импорт и вызов `normalizeFilterDate`.

- [ ] **Step 5: Обновить тест шторки и запустить**

Run: `npm test -- app/components/tasks/search/filters/date-filter-step.test.ts app/components/tasks/search/filters/search-filters-sheet.test.ts`
Expected: PASS; тест шторки проверяет, что выбор даты/`null` уходит в `onApplyStep` без нормализации.

---

### Task 6: Компонент дня `SearchDayGroup`

**Files:**
- Create: `app/components/tasks/search/search-day-group.tsx`
- Create: `app/components/tasks/search/search-day-group.test.ts`

**Interfaces:**
- Consumes: `SearchTaskDayGroup`, `SEARCH_DAY_PREVIEW_LIMIT` из Task 2; `formatSearchDayLabel`; `getVisibleTasks` из `app/lib/tasks/today-tasks.ts`; `TodayTaskRow`.
- Produces:
  ```ts
  export interface SearchDayGroupProps {
    group: SearchTaskDayGroup;
    today: string;
    projectsById: ReadonlyMap<number, ProjectResponse>;
    timeZone: string;
    now: Date;
    pendingTaskKey: string | null;
    expanded: boolean;
    onToggleExpanded: (date: string) => void;
    onToggleTask: (task: TaskResponse, nextCompleted: boolean) => void;
    onOpenTask: (task: TaskResponse) => void;
  }
  ```

- [ ] **Step 1: Написать падающие тесты компонента**

Локальная фабрика `task()`; helper `render(count, expanded, date)` и
`countCheckboxes(html)` по образцу `today-task-group.test.ts`.

```ts
it("shows four tasks and a show-all control when a day has more", () => {
  const html = render(5);
  expect(countCheckboxes(html)).toBe(4);
  expect(html).toContain("Посмотреть все (5)");
  expect(html).not.toContain("Свернуть");
});

it("renders every task and a collapse control when expanded", () => {
  const html = render(5, true);
  expect(countCheckboxes(html)).toBe(5);
  expect(html).toContain("Свернуть");
  expect(html).not.toContain("Посмотреть все");
});

it("renders no controls for four or fewer tasks", () => {
  expect(render(4)).not.toContain("Посмотреть все");
  expect(render(4, true)).not.toContain("Свернуть");
});

it("labels today and tomorrow", () => {
  expect(render(1, false, "2026-11-16")).toContain("Сегодня");
  expect(render(1, false, "2026-11-17")).toContain("Завтра");
  expect(render(1, false, "2026-11-18")).toContain("18.11.2026");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/tasks/search/search-day-group.test.ts`
Expected: FAIL — компонент не существует.

- [ ] **Step 3: Реализовать `SearchDayGroup`**

Повторить структуру `TodayTaskGroup`: `<section aria-labelledby>`, заголовок `<h2>` со стилями `px-[15px] text-[15px] font-semibold leading-[18px] text-app-text-secondary`, `<ul>` с карточкой, `TodayTaskRow` с `getVisibleTasks(group.tasks, SEARCH_DAY_PREVIEW_LIMIT, expanded)`.
Кнопку контроля рендерить под `<ul>`: свёрнуто и `tasks.length > 4` — `Посмотреть все (${tasks.length})`; раскрыто и `tasks.length > 4` — `Свернуть`. Стили `self-end px-[15px] text-[13px] leading-[1.4] text-app-accent`, `aria-expanded`, `aria-controls`, `type="button"`.

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/components/tasks/search/search-day-group.test.ts`
Expected: PASS.

---

### Task 7: Сентинел бесконечной прокрутки и состояние подгрузки

**Files:**
- Create: `app/hooks/use-infinite-scroll.ts`
- Create: `app/components/tasks/search/search-load-more.tsx`
- Create: `app/components/tasks/search/search-load-more.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface UseInfiniteScrollOptions {
    enabled: boolean;
    onLoadMore: () => void;
  }

  export function useInfiniteScroll(
    options: UseInfiniteScrollOptions,
  ): RefObject<HTMLDivElement | null>;
  ```
- Produces:
  ```ts
  export interface SearchLoadMoreProps {
    hasNextPage: boolean;
    isFetchingNextPage: boolean;
    isFetchNextPageError: boolean;
    onRetry: () => void;
  }
  ```

- [ ] **Step 1: Написать падающий тест `SearchLoadMore`**

```ts
it("renders a skeleton while the next page is loading", () => {
  const html = renderToStaticMarkup(
    createElement(SearchLoadMore, {
      hasNextPage: true,
      isFetchingNextPage: true,
      isFetchNextPageError: false,
      onRetry: vi.fn(),
    }),
  );
  expect(html).toContain("skeleton-shimmer");
});

it("renders a retry action for a failed next page", () => {
  const html = renderToStaticMarkup(
    createElement(SearchLoadMore, {
      hasNextPage: true,
      isFetchingNextPage: false,
      isFetchNextPageError: true,
      onRetry: vi.fn(),
    }),
  );
  expect(html).toContain("Не удалось загрузить ещё задачи");
  expect(html).toContain("Повторить");
  expect(html).toContain('role="alert"');
});

it("renders nothing at the end of the list", () => {
  expect(
    renderToStaticMarkup(
      createElement(SearchLoadMore, {
        hasNextPage: false,
        isFetchingNextPage: false,
        isFetchNextPageError: false,
        onRetry: vi.fn(),
      }),
    ),
  ).toBe("");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/tasks/search/search-load-more.test.ts`
Expected: FAIL — компонент не существует.

- [ ] **Step 3: Реализовать `SearchLoadMore`**

При `isFetchingNextPage` вернуть `TaskRowsSkeleton rows={2}` (или скелетон в тех же отступах). При `isFetchNextPageError` — компактный блок `role="alert"` с текстом «Не удалось загрузить ещё задачи» и кнопкой «Повторить» (`type="button"`, `text-app-accent`). Иначе `null`.

- [ ] **Step 4: Реализовать `useInfiniteScroll`**

Хук хранит `ref`, `isIntersecting` и callback в `useRef`. В `useEffect` создаёт `IntersectionObserver` с `rootMargin: "0px 0px 400px 0px"`, `threshold: 0`, обновляет `isIntersecting`; отключается в cleanup. Второй `useEffect` вызывает `onLoadMore()`, если `isIntersecting && enabled`; зависимость от `enabled` обеспечивает повторный вызов после завершения загрузки, пока сентинел видим. При отсутствии `IntersectionObserver` эффект ничего не делает. Не обращаться к `window` на верхнем уровне.

- [ ] **Step 5: Запустить тесты**

Run: `npm test -- app/components/tasks/search/search-load-more.test.ts`
Expected: PASS. Хук проверяется косвенно через типы и финальный `npm run typecheck`; отдельного DOM-теста нет из-за среды `node`.

---

### Task 8: `SearchResults` с группами дней

**Files:**
- Modify: `app/components/tasks/search/search-results.tsx`
- Modify: `app/components/tasks/search/search-results.test.ts`

**Interfaces:**
- Consumes: `SearchDayGroup` (Task 6), `SearchLoadMore` (Task 7), `useInfiniteScroll`, `SearchTaskDayGroup`, `SearchEmptyCard`.
- Produces:
  ```ts
  export interface SearchResultsProps {
    today: string;
    groups: SearchTaskDayGroup[];
    projects: ProjectResponse[];
    timeZone: string;
    now: Date;
    pendingTaskKey: string | null;
    completionError: string | null;
    expandedDates: ReadonlySet<string>;
    hasNextPage: boolean;
    isFetchingNextPage: boolean;
    isFetchNextPageError: boolean;
    canLoadMore: boolean;
    onLoadMore: () => void;
    onRetryNextPage: () => void;
    onToggleDay: (date: string) => void;
    onToggleTask: (task: TaskResponse, nextCompleted: boolean) => void;
    onOpenTask: (task: TaskResponse) => void;
  }
  ```

- [ ] **Step 1: Переписать тесты `SearchResults`**

Проверить:

```ts
it("renders one section per day in order", () => {
  const html = render({
    groups: [
      { date: "2026-11-16", tasks: [task({ id: 1 })] },
      { date: "2026-11-17", tasks: [task({ id: 2 })] },
      { date: "2026-11-18", tasks: [task({ id: 3 })] },
    ],
  });
  expect(html.indexOf("Сегодня")).toBeLessThan(html.indexOf("Завтра"));
  expect(html.indexOf("Завтра")).toBeLessThan(html.indexOf("18.11.2026"));
});

it("does not show the old single-day title", () => {
  expect(
    render({ groups: [{ date: "2026-11-16", tasks: [task({ id: 1 })] }] }),
  ).not.toContain("Задачи на ");
});

it("shows the empty card only after the last page", () => {
  expect(render({ groups: [], hasNextPage: true })).not.toContain(
    "К сожалению задач не найдено",
  );
  expect(render({ groups: [], hasNextPage: false })).toContain(
    "К сожалению задач не найдено",
  );
});

it("keeps loaded groups when the next page fails", () => {
  const html = render({
    groups: [{ date: "2026-11-16", tasks: [task({ id: 1 })] }],
    isFetchNextPageError: true,
  });
  expect(html).toContain("Задача");
  expect(html).toContain("Не удалось загрузить ещё задачи");
});

it("passes expanded dates to the matching day only", () => {
  const html = render({
    groups: [
      { date: "2026-11-16", tasks: tasks(5, 1) },
      { date: "2026-11-17", tasks: tasks(5, 10) },
    ],
    expandedDates: new Set(["2026-11-16"]),
  });
  expect(html).toContain("Свернуть");
  expect(html).toContain("Посмотреть все (5)");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/components/tasks/search/search-results.test.ts`
Expected: FAIL — компонент принимает `date`/плоский список и рендерит старый заголовок.

- [ ] **Step 3: Реализовать `SearchResults`**

- Построить `projectsById`.
- Секция без общего заголовка: completion alert сверху.
- Для каждой группы — `SearchDayGroup` с `expanded={expandedDates.has(group.date)}` и `onToggleExpanded={onToggleDay}`.
- После групп — `div ref={sentinelRef}` (если `hasNextPage`) и `SearchLoadMore`.
- `useInfiniteScroll({ enabled: canLoadMore, onLoadMore })`.
- Пустая карточка — только если `groups.length === 0 && !hasNextPage && !isFetchingNextPage`.
- Секции обёрнуть в `flex flex-1 flex-col gap-2 pt-4`.

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/components/tasks/search/search-results.test.ts`
Expected: PASS.

---

### Task 9: Маршрут `/tasks/search`

**Files:**
- Modify: `app/routes/task-search.tsx`
- Modify: `app/routes/task-search.test.ts`

**Interfaces:**
- Consumes: `useSearchTasksData`/`useToggleSearchTaskCompletion` (Task 4), `flattenSearchTasks`/`SearchTasksData` (Task 3), `groupSearchTasksByDate` (Task 2), `shouldLoadNextPage` (Task 4), `SearchResults` (Task 8), `searchTasksQueryKey`.
- Produces: маршрут с `expandedDates: ReadonlySet<string>`, `handleToggleDay`, `handleLoadMore`, `handleRetryNextPage`, первой/следующей ошибкой и `canLoadMore`.

- [ ] **Step 1: Обновить тесты маршрута**

Мок `useSearchTasksData` должен возвращать:
```ts
{
  data: { pages: [page1, page2], pageParams: [null, "p2"] },
  isPending: false,
  isFetchingNextPage: false,
  isFetchNextPageError: false,
  isPlaceholderData: false,
  hasNextPage: true,
  fetchNextPage: vi.fn(),
  refetch: vi.fn(),
}
```
Проверить:

```ts
it("flattens pages and groups by day", () => {
  expect(render()).toContain("Сегодня");
  expect(render()).toContain("Завтра");
});

it("toggles a day and calls selection haptic", () => {
  // нажать кнопку «Посмотреть все (5)» через мок SearchResults.onToggleDay
  expect(haptics.selection).toHaveBeenCalled();
});

it("blocks next-page loading while placeholder data is shown", () => {
  expect(SearchResultsMock.mock.calls[0][0].canLoadMore).toBe(false);
});

it("uses fetchNextPage for next-page retry", () => {
  // onRetryNextPage вызывает fetchNextPage, а не refetch
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/routes/task-search.test.ts`
Expected: FAIL — маршрут использует плоский `TaskListResponse` и старые пропсы `SearchResults`.

- [ ] **Step 3: Обновить маршрут**

- Убрать `resolveFilterDate`/`filteredDate`; оставить `today` для заголовков и фильтра.
- `useSearchTasksData(timeZone, query, appliedFilters)`.
- `displayedTasks = filterTasksForDisplay(flattenSearchTasks(searchQuery.data), appliedFilters)`.
- `groups = groupSearchTasksByDate(displayedTasks)`.
- `expandedDates` через `useState<ReadonlySet<string>>(new Set())`; `handleToggleDay(date)` делает `haptics.selection()` и создаёт новый `Set` с добавлением/удалением.
- `canLoadMore = shouldLoadNextPage({ hasNextPage, isFetchingNextPage, isFetchNextPageError, isPlaceholderData })`.
- `handleLoadMore = () => { if (canLoadMore) void searchQuery.fetchNextPage(); }` (или передать `fetchNextPage` напрямую с guard в компоненте).
- `handleRetryNextPage = () => void searchQuery.fetchNextPage()`.
- `resolveSearchResults`/`lastResultsRef` адаптировать под `SearchTasksData` или удалить, если `keepPreviousData` достаточно; при сохранении — тип `SearchTasksData`.
- Первая ошибка: `data === undefined && isError` → `SearchTasksError` с `refetch`; иначе `SearchResults`.
- `useToggleSearchTaskCompletion(timeZone, query, appliedFilters)`.
- Передать в `SearchResults` `today`, `groups`, `expandedDates`, `hasNextPage`, флаги, `canLoadMore`, колбэки.

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/routes/task-search.test.ts`
Expected: PASS.

---

### Task 10: Документация и финальная проверка

**Files:**
- Modify: `docs/agents/features/search.md`
- Modify: `docs/agents/data-and-state.md`
- Modify: `docs/agents/qa.md`
- Modify: `AGENTS.md`
- Test: ручные проверки + полный прогон

**Interfaces:**
- Consumes: реализованное поведение Tasks 1–9.

- [ ] **Step 1: Обновить `docs/agents/features/search.md`**

Зафиксировать: default `date = null` = все дни (`сегодня…+90`), запрос без `date`, `SEARCH_PAGE_SIZE = 30`, `useInfiniteQuery` + `next_cursor`, `isPlaceholderData` guard, группировка по `due_date`, лимит 4, «Посмотреть все (N)»/«Свернуть», локальный `Set` раскрытых дат, клиентские метки по загруженным страницам, пустое состояние только после `next_cursor = null`, ошибки первой/следующей страницы, ключ даты `"all"`, фильтр даты «Все дни».

- [ ] **Step 2: Обновить `docs/agents/data-and-state.md`**

Добавить локальный паттерн infinite-запроса: `useInfiniteQuery`, `initialPageParam: null`, `getNextPageParam`, страничные оптимистичные адаптеры, запрет `fetchNextPage` при `isPlaceholderData`. Не выносить в глобальный провайдер.

- [ ] **Step 3: Обновить `docs/agents/qa.md`**

В раздел `/tasks/search` добавить ручные проверки: группы всех дней, 4 задачи + «Посмотреть все (N)», раскрытие/«Свернуть», остальные дни ниже, автоподгрузка при коротком списке, прокрутка до конца горизонта, день на границе страниц, фильтр «Все дни»/прошедшая дата, фильтр меток при пустой первой странице, ошибка следующей страницы через DevTools offline, завершение со второй страницы, SSR без данных.

- [ ] **Step 4: Обновить `AGENTS.md`**

В разделе «Ключевые инварианты» обновить поиск: default все дни, `date = null` = все дни, `SEARCH_PAGE_SIZE = 30`, infinite-кэш, группировка, лимит 4, «Посмотреть все (N)»/«Свернуть», клиентские метки, `next_cursor` больше не игнорируется. В быстрой карте добавить `search-day-groups.ts`, `search-pagination.ts`, `use-infinite-scroll.ts`.

- [ ] **Step 5: Запустить полный набор проверок**

Run:
```bash
npm test
npm run typecheck
npm run build
```
Expected: нет новых падений; сборка и typecheck без ошибок. Допустимы
только известные несвязанные падения baseline: `bottom-navigation.test.ts`
(незакоммиченный `rounded-[35px]` против теста `rounded-[25px]`) и
`reminder-widget.test.ts` (отсутствует `frontend/reminder-widget.html`).
Не исправлять эти файлы в рамках плана.

- [ ] **Step 6: Проверить SSR**

```bash
npm start
curl -s http://localhost:3000/tasks/search
```
Expected: только скелетон и публичный `meta`; нет названий задач, меток, проектов и шторок. Сервер остановить.

- [ ] **Step 7: Ручная проверка**

Проверить в браузере/Telegram на 320/412/448px, safe-area, light/dark: группы дней, 4 задачи, раскрытие/сворачивание, автоподгрузка, скролл, «Все дни», прошедшая дата, фильтры, завершение, ошибки. Зафиксировать результат в отчёте.

---

## Self-Review

**Spec coverage:**
- FR-1 → Task 1.
- FR-2 → Tasks 1, 4.
- FR-3 → Task 2.
- FR-4 → Tasks 6, 9.
- FR-5 → Tasks 4, 7, 8, 9.
- FR-6 → Task 5.
- FR-7 → Tasks 8, 9; клиентская фильтрация сохраняется.
- FR-8 → Tasks 3, 4, 9.
- FR-9 → Tasks 7, 8, 9, 10.
- Документация и проверки → Task 10.

**Type consistency:**
- `SearchTasksData` = `InfiniteData<TaskListResponse, string | null>` используется в Tasks 3, 4, 8, 9.
- `SearchTaskDayGroup` из Task 2 используется в Tasks 6, 8, 9.
- `shouldLoadNextPage` из Task 4 используется в Task 9.
- `DateFilterStep` с `string | null` согласован с `SearchTaskFilters.date`.
- `searchTasksQueryKey` принимает `dateKey: string`; маршрут передаёт `filters.date ?? "all"`.

**Review Focus:**
- Placeholder guard → Task 4 (`shouldLoadNextPage`), Task 9 (`canLoadMore`).
- День на границе страниц → Task 2 (merge test), Task 8 (группы), Task 9 (flatten).
- Метки/статус и пустое состояние → Task 8 (empty only after last page), Task 9.
- Завершение со второй страницы → Task 3 (find/update across pages), Task 4 (mutation tests).
- Раскрытие/короткий список/ошибка следующей страницы → Tasks 6, 7, 8, 9.
