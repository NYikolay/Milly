# Today Tasks Figma Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести вёрстку `/tasks` к четырём тёмным Figma-фреймам без изменения данных, маршрутов и поведения.

**Architecture:** Обновляем общие компоненты (`SegmentedControl`, `TaskListSection`, `TodayTaskRow`, `TaskRowsSkeleton`, `TodayProgressCard`) на месте, потому что те же Figma-инстансы используются поиском и проектами. Пустое состояние собирается в `TodayTasksView` через слот `emptyContent`, маршрут передаёт туда `QuickAddComposer` и `VoiceRecorderSheet`.

**Tech Stack:** React 19, TypeScript strict, Tailwind CSS 4, React Router 8, Vitest (`renderToStaticMarkup`).

**Spec:** `docs/specs/2026-11-18-today-tasks-figma-layout/spec.md`

## Global Constraints

- Не менять API, React Query-ключи, Zustand, маршруты, завершение задач, FAB и нижнее меню.
- Только Tailwind CSS 4 и токены `app-*`; без `dark:` и хардкода цветов; тема принудительно тёмная, но light-токены остаются валидными.
- Флаг P1 у завершённых задач не показывать; «Доступ» и вкладка «Задачи» не меняются.
- `QuickAddComposer` переиспользуется без изменений; голос — существующая `VoiceRecorderSheet`.
- Новых зависимостей нет. Тесты — Vitest, компоненты через `renderToStaticMarkup`.
- Не коммитить: пользователь не просил.
- Финальная проверка: `npm test`, `npm run typecheck`, `npm run build`.

## Review Focus

- Длинное название завершённой задачи: две строки с многоточием, зачёркивание, цвет `app-input-hint`, без горизонтального выхода.
- Пустое состояние на 320px с композером и клавиатурой: композер под заголовком, без переполнения; FAB на месте.
- Виртуальный экземпляр (`id = null`): `key`/`pendingTaskKey` и occurrence-переход не ломаются после рестайла строки.
- Длинное имя проекта + время + повтор на 320px: имя усекается, время/иконка повтора/chevron остаются видимыми.
- `prefers-reduced-motion`: шкала прогресса не анимируется, `Collapsible` без анимации.

---

### Task 1: Геометрия сегмент-контрола

**Files:**
- Modify: `app/components/ui/segmented-control.tsx`
- Test: `app/components/ui/segmented-control.test.ts`

**Interfaces:**
- Consumes: существующий `SegmentedControlProps`.
- Produces: тот же интерфейс; меняются только классы.

- [ ] **Step 1: Обновить тест под новые классы**

В `segmented-control.test.ts` заменить проверку `gap-[2px]` на:

```ts
expect(html).toContain("gap-0");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("rounded-[24px]");
expect(html).toContain("gap-[5px]");
expect(html).toContain("leading-[20px]");
expect(html).toContain("tracking-[0.1px]");
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/ui/segmented-control.test.ts`
Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить классы `SegmentedControl`**

Контейнер: `gap-0 rounded-[28px]` вместо `gap-[2px] rounded-[20px]`.
Кнопка-сегмент: `gap-[5px] rounded-[24px] text-[13px] leading-[20px] tracking-[0.1px]`.
Остальные классы не трогать.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `npx vitest run app/components/ui/segmented-control.test.ts`
Expected: PASS.

---

### Task 2: Карточка группы, заголовок и «Свернуть»

**Files:**
- Modify: `app/components/tasks/task-list-section.tsx`
- Modify: `app/components/tasks/today/today-task-group.tsx`
- Modify: `app/components/tasks/today/today-tasks-view.tsx`
- Test: `app/components/tasks/today/today-task-group.test.ts`
- Test: `app/components/tasks/search/search-day-group.test.ts`
- Test: `app/components/tasks/search/search-results.test.ts`
- Test: `app/components/tasks/today/today-tasks-view.test.ts`

**Interfaces:**
- Consumes: `TaskListSection` уже принимает `className`.
- Produces: `TodayTaskGroupProps.className?: string`, пробрасывается в `TaskListSection`; `TodayTasksView` передаёт `className="pt-[15px]"` каждой группе и использует обёртку `flex flex-col gap-2` вместо `gap-[15px] pt-4`.

- [ ] **Step 1: Обновить тесты групп и поиска**

`today-task-group.test.ts`:
- заменить `rounded-[20px] bg-app-card` на `rounded-[28px] bg-app-card`;
- заменить `px-[15px] py-[15px]` на `px-[15px] py-[5px]`;
- заменить `mt-[15px]` на `flex justify-center pb-[15px]`;
- добавить проверку `text-[16px] font-semibold leading-[19px]`.

`search-day-group.test.ts`: те же замены `rounded-[28px]`, `py-[5px]`, `pb-[15px]` вместо `mt-[15px]`.
`search-results.test.ts`: `rounded-[28px] bg-app-card px-[15px] py-[5px]`.

`today-tasks-view.test.ts`:
- тест «separates task groups…» переписать на проверку `flex flex-col gap-2` и двух `pt-[15px]`.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/today/today-task-group.test.ts app/components/tasks/search/search-day-group.test.ts app/components/tasks/search/search-results.test.ts app/components/tasks/today/today-tasks-view.test.ts`
Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить `TaskListSection`**

Заголовок: `text-[16px] font-semibold leading-[19px]`.
Карточка: `rounded-[28px] bg-app-card px-[15px] py-[5px]`.
Обёртка «Свернуть»: `flex justify-center pb-[15px]` (без `mt-[15px]`).

- [ ] **Step 4: Пробросить `className` в `TodayTaskGroup`**

Добавить `className?: string` в пропсы, передать в `TaskListSection`, не дублируя в вызове.

- [ ] **Step 5: Обновить отступы групп в `TodayTasksView`**

Обёртку групп сделать `flex flex-col gap-2`; каждой `TodayTaskGroup` передать `className="pt-[15px]"`.

- [ ] **Step 6: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 3: Строка задачи

**Files:**
- Modify: `app/components/tasks/today/today-task-row.tsx`
- Test: `app/components/tasks/today/today-task-row.test.ts`

**Interfaces:**
- Consumes: без изменений.
- Produces: без изменений.

- [ ] **Step 1: Обновить тест строки**

Добавить/заменить проверки:

```ts
expect(html).toContain("min-h-[86px]");
expect(html).toContain("text-[16px] leading-[1.3]");
expect(html).toContain("line-clamp-2");
expect(html).toContain("break-words");
expect(html).toContain("text-[12px] leading-[1.4]");
```

В тесте завершённой задачи заменить ожидание цвета:

```ts
expect(html).toContain('text-app-input-hint line-through">Обсудить макет');
```

Добавить проверку меты с длинным проектом: имя проекта по-прежнему `truncate`, а `· 11:00` и `repeat.svg` остаются в разметке.

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/today/today-task-row.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить строку**

- `li`: `min-h-[86px]`.
- Название: `line-clamp-2 break-words text-[16px] leading-[1.3]` вместо `truncate text-[15px]`.
- Завершённое название: `text-app-input-hint line-through`.
- Мета: `text-[12px] leading-[1.4]`.
- Chevron: обёртка и `AssetIcon` — `size-[18px]`.
- Флаг, чекбокс, разделитель, `self-stretch`, `taskKey` — без изменений.

- [ ] **Step 4: Запустить тест**

Run: `npx vitest run app/components/tasks/today/today-task-row.test.ts`
Expected: PASS.

---

### Task 4: Карточка прогресса, трек и копирайт

**Files:**
- Modify: `app/components/tasks/today/today-progress-card.tsx`
- Modify: `app/lib/tasks/today-tasks.ts`
- Modify: `app/app.css`
- Test: `app/components/tasks/today/today-progress-card.test.ts`
- Test: `app/lib/tasks/today-tasks.test.ts`
- Test: `app/app-css.test.ts`

**Interfaces:**
- Consumes: `getTodayProgressCopy`, `normalizeCompleted`.
- Produces: без изменений сигнатур; копирайт завершения — `✌️`.

- [ ] **Step 1: Обновить тесты**

`today-progress-card.test.ts`:

```ts
expect(html).toContain("category_my_routines.svg");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("size-[35px]");
expect(html).toContain("bg-app-progress-track");
expect(html).toContain("rounded-[4px]");
expect(html).toContain("transition-[width]");
expect(html).toContain("motion-reduce:transition-none");
expect(html).not.toContain("check-check.svg");
```

`today-tasks.test.ts`: заменить `✌` на `✌️` в ожиданиях all-completed.
`app-css.test.ts`: добавить проверку, что в блоке `:root[data-app-theme="dark"]`
`--app-progress-track` равен `#2E2E30`.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/today/today-progress-card.test.ts app/lib/tasks/today-tasks.test.ts app/app-css.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить карточку**

- Карточка: `rounded-[28px]`, padding `15px`, внутренний gap `10px`.
- Строка итогов: убрать gap `10px`, справа `<img alt="" className="size-[35px] shrink-0" src={categoryIcon} />` с импортом `category_my_routines.svg`.
- Шкала: `rounded-[4px]`, трек `bg-app-progress-track`, заполнение `rounded-[4px] bg-app-accent transition-[width] duration-300 ease-out motion-reduce:transition-none`.
- Тексты/размеры не менять.

- [ ] **Step 4: Обновить токен и копирайт**

`app.css`: в тёмной теме `--app-progress-track: #2E2E30;`.
`today-tasks.ts`: `✌` → `✌️` в описании завершения.

- [ ] **Step 5: Запустить тесты**

Run: набор из Step 2.
Expected: PASS.

---

### Task 5: Пустое состояние и голосовая шторка

**Files:**
- Modify: `app/components/tasks/today/today-tasks-view.tsx`
- Modify: `app/routes/tasks.tsx`
- Test: `app/components/tasks/today/today-tasks-view.test.ts`

**Interfaces:**
- Consumes: `QuickAddComposer` (`onVoice: () => void`), `VoiceRecorderSheet` (`open`, `onOpenChange`).
- Produces: `TodayTasksViewProps.emptyContent?: ReactNode`.

- [ ] **Step 1: Добавить падающий тест слота**

```ts
it("renders emptyContent only in the empty state", () => {
  const empty = renderView({
    emptyContent: createElement("div", null, "COMPOSER"),
  });
  const filled = renderView({
    tasks: plannedTasks(1),
    progress: progress(1, 0),
    emptyContent: createElement("div", null, "COMPOSER"),
  });

  expect(empty).toContain("COMPOSER");
  expect(filled).not.toContain("COMPOSER");
});
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `npx vitest run app/components/tasks/today/today-tasks-view.test.ts`
Expected: FAIL (prop отсутствует).

- [ ] **Step 3: Реализовать слот**

Добавить `emptyContent?: ReactNode`; в колонке заголовка рендерить
`emptyContent` вместо карточки прогресса при `state === "empty"`.

- [ ] **Step 4: Подключить маршрут**

В `app/routes/tasks.tsx`:
- добавить состояние `const [activeModal, setActiveModal] = useState<"voice" | null>(null);`
- передать `emptyContent={<QuickAddComposer onVoice={() => { haptics.impact("light"); setActiveModal("voice"); }} />}`;
- отрендерить `<VoiceRecorderSheet open={activeModal === "voice"} onOpenChange={(open) => setActiveModal(open ? "voice" : null)} />`.

- [ ] **Step 5: Запустить тест**

Run: `npx vitest run app/components/tasks/today/today-tasks-view.test.ts app/routes/tasks.test.ts`
Expected: PASS.

---

### Task 6: Скелетоны и карточка ошибки

**Files:**
- Modify: `app/components/tasks/task-rows-skeleton.tsx`
- Modify: `app/components/tasks/today/today-tasks-skeleton.tsx`
- Modify: `app/components/tasks/today/today-tasks-error.tsx`
- Test: `app/components/tasks/task-rows-skeleton.test.ts`
- Test: `app/components/tasks/search/search-tasks-skeleton.test.ts`
- Test: `app/components/tasks/today/today-tasks-view.test.ts`

**Interfaces:**
- Consumes: `TaskRowsSkeletonProps.rows`.
- Produces: без изменений.

- [ ] **Step 1: Обновить тесты скелетонов**

`task-rows-skeleton.test.ts`:

```ts
expect(html.match(/min-h-\[86px\]/g)?.length).toBe(3);
expect(html).toContain("rounded-[28px] bg-app-card px-[15px] py-[5px]");
```

`search-tasks-skeleton.test.ts`: те же классы, `min-h-[86px]` ×3.

`today-tasks-view.test.ts` (skeleton):
- `h-[50px] rounded-[28px]`;
- `h-[19px]`;
- `min-h-[86px]`;
- `rounded-[28px] bg-app-card p-[15px]`;
- error: `rounded-[28px] bg-app-card p-[15px]`.

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `npx vitest run app/components/tasks/task-rows-skeleton.test.ts app/components/tasks/search/search-tasks-skeleton.test.ts app/components/tasks/today/today-tasks-view.test.ts`
Expected: FAIL.

- [ ] **Step 3: Обновить скелетоны**

`TaskRowsSkeleton`: карточка `rounded-[28px] ... py-[5px]`, строка `min-h-[86px]`,
заголовок `h-[21px]`, бейдж проекта `size-[28px]`, мета `h-[12px]`, chevron `size-[18px]`.
`TodayTasksSkeleton`: сегмент `rounded-[28px]`, секция `pt-[15px]`,
заголовок `h-[19px]`, прогресс-карточка `rounded-[28px]`, иконка `size-[35px]`,
шкала `h-1 rounded-[4px]`.
`TodayTasksError`: карточка `rounded-[28px]`.

- [ ] **Step 4: Запустить тесты**

Run: набор из Step 2.
Expected: PASS.

---

### Task 7: Обновить документацию

**Files:**
- Modify: `docs/agents/features/today-tasks.md`
- Modify: `docs/agents/features/search.md`
- Modify: `docs/agents/qa.md`

- [ ] **Step 1: Описать новые размеры и состояния**

`today-tasks.md`: карточки `radius 28`/`py 5`, заголовок `16px/19px`,
строка `min-h 86` с `line-clamp-2` и мета `12px`, chevron `18px`,
иконка прогресса `35px`, трек `#2E2E30`, «Свернуть» по центру с `pb 15px`,
секции с `pt 15px`, композер в пустом состоянии, флаг у завершённых не
показывается.
`search.md`: общие строки/карточка `radius 28`/`py 5`, «Свернуть» по центру
с отступом снизу.
`qa.md` (раздел `/tasks`): проверить новые размеры, две строки названия,
пустое состояние с композером и микрофоном, центрированную «Свернуть»,
ширины 320/412/448, reduced-motion.

- [ ] **Step 2: Проверить, что описание не противоречит коду**

Run: `npx prettier --check docs/agents/features/today-tasks.md docs/agents/features/search.md docs/agents/qa.md` (если prettier доступен; иначе пропустить).

---

### Task 8: Полная проверка

- [ ] **Step 1: Тесты**

Run: `npm test`
Expected: все тесты PASS.

- [ ] **Step 2: Типы**

Run: `npm run typecheck`
Expected: без ошибок.

- [ ] **Step 3: Сборка**

Run: `npm run build`
Expected: успешная production-сборка.

- [ ] **Step 4: Просмотреть diff**

Run: `git diff --stat && git diff`
Expected: только перечисленные файлы, без случайных изменений и секретов.
