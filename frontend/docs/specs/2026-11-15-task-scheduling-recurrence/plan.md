# Дата, время, повтор и дедлайн задачи — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перевести создание, изменение и удаление задач на новый контракт `repeat`/`due_date`/`all_day`/`deadline_at`/`scope` и переработать шторку «Дата и время задачи» по фреймам `125:8897`, `125:9283`, `125:9641`, `125:10359`, `125:10629`, `125:11039`, `125:11311`.

**Architecture:** Одна общая шторка `ScheduleStep` используется быстрым созданием и деталями. Чистые помощники `schedule.ts`/`repeat.ts` строят драфт, валидируют его и собирают payload. `task-target.ts` вводит единый `TaskTarget` для persisted-задач и виртуальных экземпляров серии; occurrence-маршруты переиспользуют существующие экраны. Изменения серии идут через `SeriesScopeSelector`, удаление — через `DeleteTaskScopeSheet`. Старые типы/функции живут только до Task 11.

**Tech Stack:** React 19, React Router 8 Framework Mode, TypeScript 5.9 strict, Tailwind CSS 4, TanStack React Query 5, Zustand 5, react-hook-form 7, zod 4, Vitest (node).

**Spec:** `docs/specs/2026-11-15-task-scheduling-recurrence/spec.md`

## Global Constraints

- Источник истины API — `docs/api.md`; при расхождении прав `docs/api.md`.
- `repeat`: `period` — `day|week|month|year`, `interval` — `1..99`, `end` — `never|after_count(count 1..99)|until(date >= due_date)`; `after_count.count` — общее число экземпляров, включая первый.
- Создание повторяющейся задачи — только `POST /tasks` с `repeat`; `POST /task-series` не вызывается.
- `due_date` обязательна; `due_time` — `HH:mm:00` для timed и `null` для all-day; `all_day` обязателен в payload расписания.
- `deadline_at` — только для разовой задачи; при `repeat !== null` не отправляется и очищается.
- `PATCH`/`DELETE` экземпляра серии всегда передают `scope` query-параметром: `PATCH` — `this|all`, `DELETE` — `this|this_and_following|all`.
- `project_id`, `timezone`, `repeat`, `deadline_at` не отправляются со `scope=this` для серии.
- `this_and_following` в `PATCH` не используется.
- Виртуальный экземпляр: `id = null`, `series_id` и `occurrence_on` заданы; завершение/изменение/удаление — через occurrence-эндпоинты.
- По умолчанию область изменения серии — `this`; проект — всегда `all`.
- UI: только Tailwind 4 и токены `app-*`; тема всегда тёмная; без `dark:`, хардкода цветов и новых зависимостей.
- Ширины 320/412/448 px, safe-area, клавиатура; `BottomSheet expanded`, `showCloseButton`, `panelAnimateLayout`, `swipeToClose`.
- SSR не отключать; новые маршруты внутри `layout("routes/_app.tsx", [...])` и до `tasks/:id`.
- Тесты — Vitest (`node`), `app/**/*.test.ts`, `renderToStaticMarkup`; мутации — фабрики опций с реальным `QueryClient`. TDD: тест → FAIL → реализация → PASS.
- Команды проверки: `npm test`, `npm run typecheck`, `npm run build`. Линтера нет; `npm run lint` не добавлять.
- Переходные поля (`recurrence`, `due_at`, `Series*`, `createSeries`) удаляются в Task 11; до этого они не должны использоваться новым кодом.
- Секреты, `initData` и токены не логировать и не хранить в браузере.
- Копирайт ошибок и подсказок — из спецификации; не придумывать новые тексты.

## Review Focus

- All-day: `due_time = null`, время скрыто, в списках/карточке нет `16:00`; переключение all-day ↔ timed не теряет выбранное время.
- Повтор: `interval`/`count` на границах `1` и `99`, `until = due_date`, смена даты задачи позже `until`.
- Серия: любой `PATCH` уходит со `scope`; `this` не отправляет `project_id`/`timezone`/`repeat`/`deadline_at`; `all` не пересчитывает даты материализованных задач.
- Дедлайн: отрезок `deadline >= due` для timed и `deadline.date >= due_date` для all-day; включение повтора очищает дедлайн.
- Виртуальные экземпляры: `id = null` не попадает в `/tasks/:id`, pending/optimistic/complete/delete работают по occurrence-ключу.
- Удаление: `this_and_following` на off-grid (`400`) оставляет шторку открытой; `this` на перенесённой задаче использует `occurrence_on`.
- Stop repeating: `repeat: null` + `scope=all`, `recurrence_locked`, повторное включение запрещено.
- Ошибки: `404` показывает «Задача не найдена», `400/422/429/5xx` не сбрасывают форму; значения сохраняются.

---

### Task 1: Типы контракта и чистые помощники повтора

**Files:**
- Modify: `app/lib/tasks/types.ts`
- Create: `app/lib/tasks/repeat.ts`
- Test: `app/lib/tasks/repeat.test.ts`

**Interfaces:**
- Produces:
  ```ts
  type RepeatPeriod = "day" | "week" | "month" | "year";
  type RepeatEnd =
    | { type: "never" }
    | { type: "after_count"; count: number }
    | { type: "until"; date: string };
  interface TaskRepeat {
    period: RepeatPeriod;
    interval: number;
    end: RepeatEnd;
  }
  type TaskEditScope = "this" | "all";
  type TaskDeleteScope = "this" | "this_and_following" | "all";

  function createPresetRepeat(period: RepeatPeriod): TaskRepeat;
  function getRepeatPreset(repeat: TaskRepeat | null):
    "none" | "day" | "week" | "month" | "year" | "custom";
  function formatRepeatSummary(repeat: TaskRepeat | null): string;
  function formatRepeatHint(repeat: TaskRepeat, dueDate: string): string;
  function clampRepeatUntil(repeat: TaskRepeat, dueDate: string): TaskRepeat;
  function isRepeatEqual(a: TaskRepeat | null, b: TaskRepeat | null): boolean;
  ```
- Consumes: `pluralizeRu` из `app/lib/tasks/pluralize.ts`.

- [ ] **Step 1: Написать падающие тесты**

`repeat.test.ts`: пресеты (`day/week/month/year` → `interval=1`, `end=never`); `getRepeatPreset` для каждого пресета, `custom`, `null`; summary «Каждый день», «Каждую неделю», «Каждые 14 дней», «Каждые 2 недели», «Каждые 3 месяца», «Каждые 5 лет»; hint для `never`, `after_count=10`, `until` с датой; `clampRepeatUntil` поднимает дату до `dueDate`, но не опускает; `isRepeatEqual` для вложенных `end`.

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/tasks/repeat.test.ts`
Expected: FAIL — модуль `repeat.ts` не существует.

- [ ] **Step 3: Реализовать типы и помощники**

Добавить типы в `types.ts`, функции в `repeat.ts`. Строки подсказок — дословно из спецификации:
- «Задачи будут создаваться каждые N <единиц> от выбранной даты бесконечно. Вы сможете изменить это свойство в дальнейшем.»
- «Будет создано ровно N задач с шагом в M <единиц>, после чего повторение остановится»
- «Задачи будут создаваться каждые N <единиц> до <дата> включительно»

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `npx vitest run app/lib/tasks/repeat.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/types.ts app/lib/tasks/repeat.ts app/lib/tasks/repeat.test.ts
git commit -m "feat: add repeat contract and helpers"
```

---

### Task 2: Драфт расписания, валидация и payload

**Files:**
- Create: `app/lib/tasks/schedule.ts`
- Test: `app/lib/tasks/schedule.test.ts`
- Modify: `app/lib/tasks/date-time.ts`
- Test: `app/lib/tasks/date-time.test.ts`

**Interfaces:**
- Produces:
  ```ts
  interface ScheduleSource {
    due_date: string;
    due_time: string | null;
    all_day: boolean;
    deadline_at: string | null;
    repeat: TaskRepeat | null;
  }

  interface ScheduleDraft {
    dueDate: string;
    dueTime: string; // UI-only; HH:mm
    allDay: boolean;
    repeat: TaskRepeat | null;
    deadlineEnabled: boolean;
    deadlineDate: string;
    deadlineTime: string;
  }

  interface TaskScheduleUpdate {
    due_date?: string;
    due_time?: string | null;
    all_day?: boolean;
    deadline_at?: string | null;
    repeat?: TaskRepeat | null;
  }

  function getScheduleDraft(
    task: ScheduleSource,
    timeZone: string,
    now: Date,
  ): ScheduleDraft;
  function validateScheduleDraft(
    draft: ScheduleDraft,
    now: Date,
    timeZone: string,
  ): string | null;
  function buildScheduleCreateFields(
    draft: ScheduleDraft,
    timeZone: string,
  ): Pick<TaskCreateInput, "due_date" | "due_time" | "all_day" | "timezone" | "deadline_at" | "repeat">;
  function buildScheduleUpdate(
    task: ScheduleSource,
    draft: ScheduleDraft,
    timeZone: string,
  ): TaskScheduleUpdate | null;
  function scheduleUpdateRequiresAllScope(
    task: Pick<ScheduleSource, "repeat">,
    update: TaskScheduleUpdate,
  ): boolean;
  function formatScheduleDate(date: string): string;
  function formatAllDayChip(date: string, timeZone: string, now: Date): string;
  function formatDeadlineChip(iso: string, timeZone: string, now: Date): string;
  ```
- Consumes: `zonedDateTimeToIso`, `formatZonedDate`, `formatZonedTime`, `formatZonedToday`, `getDefaultDue`, `formatNumericDate`, `pluralizeRu`.

- [ ] **Step 1: Написать падающие тесты**

`schedule.test.ts`:
- `getScheduleDraft` для timed/all-day; для all-day `dueTime` — `due_time ?? getDefaultDue(now, tz).time`; `deadlineEnabled = deadline_at !== null`.
- `buildScheduleUpdate` возвращает `null` без изменений; при смене даты отправляет `due_date`, `due_time`, `all_day` вместе; all-day отправляет `due_time: null`; смена только времени отправляет тройку; смена `repeat` — только `repeat`; при `repeat` с дедлайном добавляет `deadline_at: null`; снятие дедлайна — `deadline_at: null`; `until < dueDate` после смены даты клампится.
- `validateScheduleDraft`: пустое время timed; дедлайн раньше timed-срока; all-day дедлайн в тот же день разрешён; `interval`/`count` вне `1..99`; `until < dueDate`; all-day + `due_time` не отправляется.
- `scheduleUpdateRequiresAllScope` — true при наличии `repeat` в update, false для даты.
- `date-time.test.ts`: `formatScheduleDate("2026-11-13") === "Пятница, 13 нояб. 2026 г."`; `formatAllDayChip` — «Сегодня»/«Завтра»/`На 13.11.2026`; `formatDeadlineChip` с датой/временем.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/schedule.test.ts app/lib/tasks/date-time.test.ts`
Expected: FAIL — `schedule.ts` не существует; новых форматтеров нет.

- [ ] **Step 3: Реализовать помощники**

- `formatScheduleDate` — `Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })` над `Date.UTC(y, m-1, d, 12)`; капитализировать первую букву.
- `buildScheduleCreateFields` отправляет `due_time: allDay ? null : "HH:mm:00"`, `deadline_at` только при `deadlineEnabled && repeat === null`, `repeat` как есть.
- `buildScheduleUpdate` сравнивает `due_date`, нормализованный `due_time` (`HH:mm`) и `all_day`, а не `due_at`.
- Для сравнения дедлайна использовать `new Date(task.deadline_at).getTime()`; `null` — отдельное состояние.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/lib/tasks/schedule.test.ts app/lib/tasks/date-time.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/schedule.ts app/lib/tasks/schedule.test.ts app/lib/tasks/date-time.ts app/lib/tasks/date-time.test.ts
git commit -m "feat: add schedule draft and payload builders"
```

---

### Task 3: API-клиент: create, scope, occurrence, repeat_period

**Files:**
- Modify: `app/lib/tasks/types.ts`
- Modify: `app/lib/tasks/tasks-api.ts`
- Test: `app/lib/tasks/tasks-api.test.ts`

**Interfaces:**
- Produces:
  ```ts
  interface TaskCreateInput {
    title: string;
    description?: string | null;
    priority?: Priority;
    due_at?: string; // legacy until Task 11
    due_date?: string;
    due_time?: string | null;
    all_day?: boolean;
    timezone?: string | null;
    deadline_at?: string | null;
    project_id?: number | null;
    label_ids?: number[];
    reminders_enabled?: boolean;
    reminders?: ReminderInput[];
    repeat?: TaskRepeat | null;
  }

  interface TaskUpdateInput {
    // прежние поля +
    due_date?: string;
    due_time?: string | null;
    all_day?: boolean;
    timezone?: string;
    deadline_at?: string | null;
    repeat?: TaskRepeat | null;
  }

  function updateTask(
    taskId: number,
    input: TaskUpdateInput,
    scope?: TaskEditScope,
    signal?: AbortSignal,
  ): Promise<TaskResponse>;
  function deleteTask(
    taskId: number,
    scope?: TaskDeleteScope,
    signal?: AbortSignal,
  ): Promise<void>;
  function fetchTaskOccurrence(
    seriesId: number,
    occurrenceOn: string,
    signal?: AbortSignal,
  ): Promise<TaskResponse>;
  function completeTaskOccurrence(
    seriesId: number,
    occurrenceOn: string,
    signal?: AbortSignal,
  ): Promise<TaskResponse>;
  function updateTaskOccurrence(
    seriesId: number,
    occurrenceOn: string,
    input: TaskUpdateInput,
    scope: TaskEditScope,
    signal?: AbortSignal,
  ): Promise<TaskResponse>;
  function deleteTaskOccurrence(
    seriesId: number,
    occurrenceOn: string,
    scope: TaskDeleteScope,
    signal?: AbortSignal,
  ): Promise<void>;
  ```
- `TaskListQuery.recurrence?: "all" | "one_off" | "recurring"` (старые значения временно оставить в union до Task 11); `repeat_period?: RepeatPeriod`.
- `TaskResponse`: временно добавить опциональные `due_date?`, `due_time?`, `all_day?`, `timezone?`, `deadline_at?`, `repeat?`, `occurrence_on?`, `is_virtual?`, `is_exception?`, `recurrence_locked?`.
- Consumes: `apiRequest`.

- [ ] **Step 1: Написать падающие тесты**

`tasks-api.test.ts`:
- `createTask` с `repeat`/`deadline_at`/`due_date` отправляет тело без `due_at` (для нового payload).
- `updateTask(42, {...}, "this")` → `PATCH /tasks/42?scope=this`.
- `updateTask(42, {...})` → `PATCH /tasks/42`.
- `deleteTask(42, "this_and_following")` → `DELETE /tasks/42?scope=this_and_following`.
- `fetchTaskOccurrence(7, "2026-11-06")` → `GET /task-series/7/occurrences/2026-11-06`.
- `completeTaskOccurrence`/`updateTaskOccurrence`/`deleteTaskOccurrence` — методы и scope.
- `buildTaskListPath` с `repeat_period=week` и `recurrence=recurring`.

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/tasks/tasks-api.test.ts`
Expected: FAIL — новых функций/полей нет.

- [ ] **Step 3: Реализовать API-функции**

Добавить query-параметр `scope` через `URLSearchParams`; occurrence-пути собирать с `encodeURIComponent(occurrenceOn)`. Старые `updateTask`/`deleteTask` вызовы без scope продолжают работать. `createSeries` пока оставить до Task 11.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `npx vitest run app/lib/tasks/tasks-api.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/types.ts app/lib/tasks/tasks-api.ts app/lib/tasks/tasks-api.test.ts
git commit -m "feat: add scoped and occurrence task api"
```

---

### Task 4: Общие компоненты шторки расписания

**Files:**
- Create: `app/components/tasks/schedule/schedule-step.tsx`
- Create: `app/components/tasks/schedule/repeat-menu.tsx`
- Create: `app/components/tasks/schedule/repeat-settings-step.tsx`
- Create: `app/components/tasks/schedule/schedule-step.test.ts`
- Create: `app/components/tasks/schedule/repeat-menu.test.ts`
- Create: `app/components/tasks/schedule/repeat-settings-step.test.ts`

**Interfaces:**
- Produces:
  ```ts
  interface ScheduleStepProps {
    value: ScheduleDraft;
    timeZone: string;
    now: Date;
    allowDeadline: boolean;
    repeatLocked?: boolean;
    onChange: (patch: Partial<ScheduleDraft>) => void;
    onApply: (value: ScheduleDraft) => void;
    onToggleHaptic?: () => void;
    isPending?: boolean;
    error?: string | null;
  }

  interface RepeatMenuProps {
    repeat: TaskRepeat | null;
    onSelectPreset: (period: RepeatPeriod | null) => void;
    onCustom: () => void;
    onClose: () => void;
  }

  interface RepeatSettingsStepProps {
    repeat: TaskRepeat;
    dueDate: string;
    onChange: (repeat: TaskRepeat) => void;
    onApply: (repeat: TaskRepeat) => void;
    onBack: () => void;
  }
  ```
- Consumes: `Calendar`, `TimeInput`, `Switch`, `SelectField`, `BottomSheetFooter`, `BottomSheetPrimaryAction`, `ScheduleDraft`, `TaskRepeat`, `formatScheduleDate`, `formatRepeatSummary`, `formatRepeatHint`, `validateScheduleDraft`.

- [ ] **Step 1: Написать падающие тесты**

- `schedule-step.test.ts`: all-day скрывает время и показывает «Весь день»; timed показывает время; сворачиваемая строка даты; раскрытие календаря; строка повтора с summary; дедлайн скрыт при `allowDeadline=false`; ошибка `role="alert"`; «Готово» disabled при невалидном времени/дедлайне.
- `repeat-menu.test.ts`: шесть пунктов, включая «Не повторяется»; галочка на активном пресете; «Настроить…» accent; выбор «Не повторяется» → `onSelectPreset(null)`.
- `repeat-settings-step.test.ts`: интервал 14 дней; `never`; `after_count` 10; `until` с календарём; кламп даты; «Готово» disabled при `interval=0`, `count=0`, `until < dueDate`.
- Использовать `renderToStaticMarkup`; для интерактивных колбэков — мок `BottomSheet` по существующему паттерну.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/schedule`
Expected: FAIL — компонентов нет.

- [ ] **Step 3: Реализовать компоненты**

- `ScheduleStep` хранит внутренний `step: "date"|"repeat"` и `isCalendarOpen`/`isDeadlineCalendarOpen`.
- При all-day календарь раскрыт; при timed — свёрнут.
- Repeat menu — карточка внутри тела, без второго портала.
- Repeat settings — тот же `BottomSheet`-контент, заголовок «Повтор задачи» и back; «Готово» вызывает `onApply` и возвращает на шаг даты.
- Использовать только `app-*` классы и существующие примитивы.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/components/tasks/schedule`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/components/tasks/schedule
git commit -m "feat: add schedule sheet components"
```

---

### Task 5: Быстрое создание: all-day, repeat, deadline, POST /tasks

**Files:**
- Modify: `app/lib/tasks/quick-task-schema.ts`
- Modify: `app/lib/tasks/quick-task-schema.test.ts`
- Modify: `app/lib/tasks/quick-task-payload.ts`
- Modify: `app/lib/tasks/quick-task-payload.test.ts`
- Modify: `app/components/tasks/quick-add/quick-add-store.ts`
- Modify: `app/components/tasks/quick-add/quick-add-store.test.ts`
- Modify: `app/components/tasks/quick-add/quick-add-detail-sheet.tsx`
- Modify: `app/components/tasks/quick-add/quick-add-detail-sheet-mapping.test.ts`
- Modify: `app/components/tasks/quick-add/quick-add-chips.tsx`
- Modify: `app/components/tasks/quick-add/quick-add-chips.test.ts`
- Modify: `app/components/tasks/quick-add/use-create-quick-task.ts`
- Modify: `app/components/tasks/quick-add/quick-add-composer.tsx`
- Modify: `app/components/tasks/quick-add/quick-add-composer.test.ts` (если есть)

**Interfaces:**
- `QuickTaskDraft`:
  ```ts
  interface QuickTaskDraft {
    title: string;
    dueDate: string;
    dueTime: string;
    allDay: boolean;
    repeat: TaskRepeat | null;
    deadlineEnabled: boolean;
    deadlineDate: string;
    deadlineTime: string;
    priority: Priority;
    projectId: number | null;
    labelIds: number[];
    remindersEnabled: boolean;
    beforeDueEnabled: boolean;
    beforeDueAmount: number;
    beforeDueUnit: DueUnit;
    scheduledEnabled: boolean;
    scheduledIntervalDays: number;
    scheduledTime: string;
  }
  ```
- `toTaskCreateInput(draft, timeZone): TaskCreateInput` использует `buildScheduleCreateFields`, `repeat`, `deadline_at`; `createSeries` больше не вызывается.
- `QuickAddChips` получает `allDay` и `repeat`; label — `formatAllDayChip` или `formatDueChip`.
- Consumes: Task 2–4.

- [ ] **Step 1: Написать падающие тесты**

- schema: defaults `allDay=false`, `repeat=null`, `deadlineEnabled=false`; валидация `deadlineDate`/`deadlineTime`; all-day не требует времени; repeat interval/count.
- payload: all-day → `due_time: null`, `all_day: true`; timed → `HH:mm:00`; `deadline_at` при off/on; repeat object; repeat + deadline → `deadline_at` отсутствует; `createSeries` не вызывается.
- store: `openStep("due")` клонирует новые поля; `applyStep` сохраняет; reset сбрасывает.
- chips: all-day label без времени; repeat icon при `repeat !== null`.
- mapping: `ScheduleStep` получает `ScheduleDraft` и возвращает patch.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/quick-task-schema.test.ts app/lib/tasks/quick-task-payload.test.ts app/components/tasks/quick-add`
Expected: FAIL — старый `isRecurring`, `DueStep`, `createSeries`.

- [ ] **Step 3: Реализовать интеграцию**

- Заменить `isRecurring` на `allDay`/`repeat`/дедлайн во всех quick-add файлах.
- Заменить `DueStep` на `ScheduleStep`; patch маппить на поля драфта.
- `useCreateQuickTask` всегда вызывает `createTask`; инвалидировать `["tasks"]`, `["projects"]`.
- `formatDueChip`/`formatAllDayChip` в чипе; `deadline` в чипе не показывать.
- Старый `due-step.tsx` не удалять до Task 6 (его использует detail).

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/lib/tasks/quick-task-schema.test.ts app/lib/tasks/quick-task-payload.test.ts app/components/tasks/quick-add`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/quick-task-schema.ts app/lib/tasks/quick-task-schema.test.ts app/lib/tasks/quick-task-payload.ts app/lib/tasks/quick-task-payload.test.ts app/components/tasks/quick-add
git commit -m "feat: create tasks with all-day repeat and deadline"
```

---

### Task 6: Детали задачи: шторка расписания, all-day и строки повтора/дедлайна

**Files:**
- Modify: `app/lib/tasks/task-due.ts` → заменить содержимое на schedule-хелперы
- Modify: `app/lib/tasks/task-due.test.ts`
- Modify: `app/components/tasks/detail/task-due-sheet.tsx`
- Modify: `app/components/tasks/detail/task-due-sheet.test.ts`
- Modify: `app/components/tasks/detail/task-detail-card.tsx`
- Modify: `app/components/tasks/detail/task-detail-card.test.ts`
- Modify: `app/lib/tasks/task-detail.ts`
- Modify: `app/lib/tasks/task-detail.test.ts`
- Modify: `app/hooks/use-update-task-due.ts`
- Modify: `app/hooks/use-update-task-due.test.ts`
- Delete: `app/components/tasks/quick-add/due-step.tsx`, `due-step.test.ts` (после переключения detail)

**Interfaces:**
- `TaskDueSheet` использует `ScheduleStep` и `getScheduleDraft`/`buildScheduleUpdate`.
- `formatTaskDueValue(task, timeZone, now)`:
  - all-day → `formatAllDayChip(task.due_date, ...)`;
  - timed → `formatDueChip(task.due_date, normalized due_time, ...)`.
- `formatTaskRepeatSummary(repeat)` и `formatTaskDeadlineValue(iso, tz, now)`.
- `TaskDetailCard` props получают `onDueClick` как раньше; строки:
  - «Срок»;
  - «Повтор» при `repeat !== null`;
  - «Дедлайн» при `deadline_at !== null`;
  - прежние.
- `useUpdateTaskDue`:
  - `buildScheduleUpdate` → `updateTask` (scope добавится в Task 7);
  - успех: `setQueryData` если `updated.id === taskId`, инвалидация detail/`["tasks"]`/`["projects"]`, success haptic, закрытие;
  - ошибка: error haptic; `404` инвалидирует detail; текст «Не удалось изменить срок. Попробуйте ещё раз.».
- Consumes: Task 2, 3, 4.

- [ ] **Step 1: Написать падающие тесты**

- `task-due.test.ts`: драфт из all-day/timed; `buildTaskDueUpdate` → `TaskScheduleUpdate`; no-op null; all-day triple; deadline; repeat; until clamp.
- `task-due-sheet.test.ts`: «Дата и время задачи», `expanded`, `ScheduleStep`, pending/error; no switch «Регулярная задача».
- `task-detail-card.test.ts`: all-day value без времени; строка «Повтор» с summary; строка «Дедлайн» с датой/временем; порядок строк; разделители.
- `task-detail.test.ts`: `formatTaskDueValue` all-day/timed; `formatTaskRepeatSummary`; `formatTaskDeadlineValue`.
- `use-update-task-due.test.ts`: новый payload; invalidation без `["task-series"]`; `404`.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/task-due.test.ts app/lib/tasks/task-detail.test.ts app/components/tasks/detail app/hooks/use-update-task-due.test.ts`
Expected: FAIL — старый `due_at`/`recurrence` и нет строк.

- [ ] **Step 3: Реализовать детали**

- `TaskDueSheet` хранит `ScheduleDraft`, синхронизирует по сигнатуре `open|due_date|due_time|all_day|deadline_at|repeat|timeZone`.
- `TaskDetailCard` добавляет условные строки `repeat.svg`/`deadline.svg`, пересчитывает `isLast`.
- `TaskDetailScreen` передаёт новые props без изменения навигации.
- Удалить `DueStep` и `isRecurring` из detail; quick-add уже на `ScheduleStep`.
- Убрать `["task-series"]` из инвалидаций в `useUpdateTaskDue`.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/lib/tasks/task-due.test.ts app/lib/tasks/task-detail.test.ts app/components/tasks/detail app/hooks/use-update-task-due.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/task-due.ts app/lib/tasks/task-due.test.ts app/lib/tasks/task-detail.ts app/lib/tasks/task-detail.test.ts app/components/tasks/detail app/hooks/use-update-task-due.ts app/hooks/use-update-task-due.test.ts
git rm app/components/tasks/quick-add/due-step.tsx app/components/tasks/quick-add/due-step.test.ts
git commit -m "feat: use schedule sheet in task details"
```

---

### Task 7: Область изменения серии и остановка повтора

**Files:**
- Create: `app/components/tasks/schedule/series-scope-selector.tsx`
- Create: `app/components/tasks/schedule/series-scope-selector.test.ts`
- Create: `app/components/tasks/detail/stop-repeating-modal.tsx`
- Create: `app/components/tasks/detail/stop-repeating-modal.test.ts`
- Modify: `app/hooks/use-update-task-content.ts`
- Modify: `app/hooks/use-update-task-content.test.ts`
- Modify: `app/hooks/use-update-task-priority.ts`
- Modify: `app/hooks/use-update-task-priority.test.ts`
- Modify: `app/hooks/use-update-task-labels.ts`
- Modify: `app/hooks/use-update-task-labels.test.ts`
- Modify: `app/hooks/use-update-task-reminders.ts`
- Modify: `app/hooks/use-update-task-reminders.test.ts`
- Modify: `app/hooks/use-update-task-project.ts`
- Modify: `app/hooks/use-update-task-project.test.ts`
- Modify: `app/components/tasks/detail/task-edit-screen.tsx`
- Modify: `app/components/tasks/detail/task-edit-screen.test.ts`
- Modify: `app/routes/task-priority.tsx`
- Modify: `app/routes/task-priority.test.ts`
- Modify: `app/routes/task-labels.tsx`
- Modify: `app/routes/task-labels.test.ts`
- Modify: `app/routes/task-project.tsx`
- Modify: `app/routes/task-project.test.ts`
- Modify: `app/routes/task-reminders.tsx`
- Modify: `app/routes/task-reminders.test.ts`
- Modify: `app/components/tasks/detail/task-due-sheet.tsx`
- Modify: `app/components/tasks/detail/task-due-sheet.test.ts`
- Modify: `app/components/tasks/detail/task-detail-screen.tsx`
- Modify: `app/hooks/use-update-task-due.ts`
- Test: `app/hooks/use-update-task-due.test.ts`

**Interfaces:**
- `SeriesScopeSelector({ value, onChange })` — `TaskEditScope`, `role="radiogroup"`, подписи.
- Мутации получают `scope`:
  ```ts
  useUpdateTaskContent(taskId, onSaved, scope)
  useUpdateTaskPriority(taskId, scope)
  useUpdateTaskLabels(taskId, scope)
  useUpdateTaskReminders(taskId, scope)
  useUpdateTaskProject(taskId, scope)
  useUpdateTaskDue(taskId, onUpdated, scope)
  ```
  Для разовой задачи `scope` игнорируется; для серии передаётся в API.
- `StopRepeatingModal({ open, isPending, error, onConfirm, onOpenChange })`.
- `TaskDueSheet` получает `scope`/`onScopeChange`/`requiresAllScope`; при изменении repeat селектор скрыт.
- `TaskDetailScreen` state `editScope` (`this` по умолчанию), сбрасывается при смене task/series.
- Project route: `scope="all"` всегда, подпись «Проект меняется у всех задач серии».
- Consumes: Task 6.

- [ ] **Step 1: Написать падающие тесты**

- selector: две опции, active, `aria-checked`, callbacks.
- stop modal: заголовок/текст/кнопки, pending/error.
- хуки: `PATCH` с `?scope=this|all`; `project` — `all`; `updateTaskContent` при `this` не отправляет project/timezone/repeat; ошибки/инвалидации без `["task-series"]`.
- routes: selector виден для `series_id != null`, скрыт для разовой; project не показывает selector и отправляет all.
- date sheet: смена даты при серии показывает selector; смена repeat скрывает selector и отправляет all; «Не повторяется» открывает stop modal; one-off → repeat не отправляет scope и очищает deadline.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/schedule/series-scope-selector.test.ts app/components/tasks/detail/stop-repeating-modal.test.ts app/hooks app/routes/task-priority.test.ts app/routes/task-labels.test.ts app/routes/task-project.test.ts app/routes/task-reminders.test.ts`
Expected: FAIL — scope не передаётся, селектора нет.

- [ ] **Step 3: Реализовать область изменения**

- Добавить scope в сигнатуры хуков и вызовы `updateTask(taskId, input, scope)`.
- Для `repeat` в update всегда использовать `all`; правило `scheduleUpdateRequiresAllScope`.
- В `TaskDueSheet` при `repeat` изменении не показывать selector; при stop repeating вызывать `StopRepeatingModal` до `onSave`.
- Для `recurrence_locked` строка повтора disabled с текстом «Повторение отключено».
- Убрать `["task-series"]` из всех затронутых инвалидаций.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/components/tasks/schedule/series-scope-selector.test.ts app/components/tasks/detail/stop-repeating-modal.test.ts app/hooks app/routes/task-priority.test.ts app/routes/task-labels.test.ts app/routes/task-project.test.ts app/routes/task-reminders.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/components/tasks/schedule/series-scope-selector.tsx app/components/tasks/schedule/series-scope-selector.test.ts app/components/tasks/detail/stop-repeating-modal.tsx app/components/tasks/detail/stop-repeating-modal.test.ts app/hooks app/components/tasks/detail/task-edit-screen.tsx app/components/tasks/detail/task-edit-screen.test.ts app/components/tasks/detail/task-due-sheet.tsx app/components/tasks/detail/task-detail-screen.tsx app/routes
git commit -m "feat: scope changes for recurring tasks"
```

---

### Task 8: Удаление повторяющейся задачи по области

**Files:**
- Create: `app/components/tasks/detail/delete-task-scope-sheet.tsx`
- Create: `app/components/tasks/detail/delete-task-scope-sheet.test.ts`
- Modify: `app/components/tasks/detail/delete-task-modal.tsx`
- Modify: `app/components/tasks/detail/delete-task-modal.test.ts`
- Modify: `app/hooks/use-task-detail.ts`
- Modify: `app/hooks/use-task-detail.test.ts`
- Modify: `app/components/tasks/detail/task-detail-screen.tsx`
- Test: `app/routes/task-detail.test.ts`
- Modify: `app/lib/tasks/task-toasts.ts`
- Test: `app/lib/tasks/task-toasts.test.ts`

**Interfaces:**
- `DeleteTaskScopeSheet({ open, onOpenChange, isPending, error, onConfirm(scope: TaskDeleteScope) })`.
- `useDeleteTask(taskId, onDeleted, options?: { isSeries: boolean })`:
  - разовая → `deleteTask(taskId)`;
  - серия → scope обязателен;
  - успех/404: remove detail, invalidate `["tasks"]`, `["projects"]`, haptic, toast, callback.
- `showTaskDeletedToast()` / `showTasksDeletedToast()`.
- `TaskDetailScreen`: для `task.series_id !== null` открывает scope sheet; для разовой — прежнюю модалку.
- Consumes: Task 3, 7.

- [ ] **Step 1: Написать падающие тесты**

- scope sheet: три варианта + «Отмена», тексты, destructive, pending/error, callback scope.
- delete hook: `DELETE /tasks/42?scope=this|this_and_following|all`; one-off без scope; 404 finish; toasts.
- route: series → scope sheet, one-off → modal; `this_and_following` error остаётся в шторке; edit mode → `/tasks` replace.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/detail/delete-task-scope-sheet.test.ts app/hooks/use-task-detail.test.ts app/routes/task-detail.test.ts app/lib/tasks/task-toasts.test.ts`
Expected: FAIL — scope sheet/новых сигнатур нет.

- [ ] **Step 3: Реализовать удаление**

- `Modal variant="sheet"`, три destructive-кнопки в одной панели и «Отмена» отдельной панелью, как существующая модалка.
- Ошибка `400` off-grid показывается в шторке; шторка не закрывается.
- `this` показывает «Задача удалена», остальные scopes — «Задачи удалены».

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/components/tasks/detail/delete-task-scope-sheet.test.ts app/hooks/use-task-detail.test.ts app/routes/task-detail.test.ts app/lib/tasks/task-toasts.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/components/tasks/detail/delete-task-scope-sheet.tsx app/components/tasks/detail/delete-task-scope-sheet.test.ts app/components/tasks/detail/delete-task-modal.tsx app/components/tasks/detail/delete-task-modal.test.ts app/hooks/use-task-detail.ts app/hooks/use-task-detail.test.ts app/components/tasks/detail/task-detail-screen.tsx app/lib/tasks/task-toasts.ts app/lib/tasks/task-toasts.test.ts
git commit -m "feat: delete recurring tasks by scope"
```

---

### Task 9: TaskTarget, occurrence-маршруты и детали виртуального экземпляра

**Files:**
- Create: `app/lib/tasks/task-target.ts`
- Create: `app/lib/tasks/task-target.test.ts`
- Modify: `app/lib/tasks/types.ts` (`TaskResponse.id: number | null`)
- Modify: `app/lib/tasks/task-detail-cache.ts`
- Modify: `app/lib/tasks/task-detail-cache.test.ts`
- Modify: `app/hooks/use-task-detail.ts`
- Modify: `app/hooks/use-task-detail.test.ts`
- Modify: `app/components/tasks/detail/task-detail-screen.tsx`
- Modify: `app/routes/task-detail.tsx`
- Modify: `app/routes/task-edit.tsx`
- Modify: `app/routes/task-priority.tsx`
- Modify: `app/routes/task-project.tsx`
- Modify: `app/routes/task-labels.tsx`
- Modify: `app/routes/task-reminders.tsx`
- Create: `app/routes/task-occurrence-detail.tsx`
- Create: `app/routes/task-occurrence-edit.tsx`
- Create: `app/routes/task-occurrence-priority.tsx`
- Create: `app/routes/task-occurrence-project.tsx`
- Create: `app/routes/task-occurrence-labels.tsx`
- Create: `app/routes/task-occurrence-reminders.tsx`
- Modify: `app/routes.ts`
- Test: `app/routes/task-detail.test.ts`, `app/routes/task-edit.test.ts`, новые route tests

**Interfaces:**
- Produces:
  ```ts
  type TaskTarget =
    | { kind: "task"; taskId: number }
    | { kind: "occurrence"; seriesId: number; occurrenceOn: string };

  function getTaskTarget(task: Pick<TaskResponse, "id" | "series_id" | "occurrence_on">): TaskTarget;
  function taskKey(task: Pick<TaskResponse, "id" | "series_id" | "occurrence_on">): string;
  function taskPath(task: Pick<TaskResponse, "id" | "series_id" | "occurrence_on">): string;
  function taskTargetPath(target: TaskTarget): string;
  function taskDetailQueryKey(target: TaskTarget | number): readonly unknown[];
  function parseOccurrenceTarget(
    seriesId: string | undefined,
    occurrenceOn: string | undefined,
  ): TaskTarget | null;
  ```
- `useTaskDetail(target: TaskTarget | number, enabled: boolean)`:
  - task → `fetchTask`;
  - occurrence → `fetchTaskOccurrence`;
  - ключ `["tasks","detail","task",id]` или `["tasks","detail","occurrence",seriesId,date]`.
- `TaskDetailScreen` props: `target: TaskTarget | null`, `mode`.
- Завершение occurrence — `completeTaskOccurrence`; снятие — `uncompleteTask(updated.id)` только при `id !== null`.
- Occurrence routes mirror `/tasks/:id` and `/tasks/:id/edit|reminders|priority|project|labels`.
- `routes.ts`: occurrence routes до `tasks/:id`.
- Удаление переводится на target: `useDeleteTask(target, onDeleted, options)`; для виртуального — `DELETE occurrence?scope=...`, для persisted/разового — `DELETE /tasks/{id}?scope=...`.
- Consumes: Task 3, 7, 8.

- [ ] **Step 1: Написать падающие тесты**

- `task-target.test.ts`: `getTaskTarget` для id/null; `taskKey`; `taskPath`; `parseOccurrenceTarget` валидный/невалидный `seriesId`/дата; `taskDetailQueryKey`.
- `use-task-detail.test.ts`: occurrence fetch; complete occurrence; uncomplete persisted; 404.
- routes: occurrence detail/edit/priority/project/labels/reminders рендерят те же компоненты с target; невалидные params → «Задача не найдена»; `routes.ts` порядок.
- `task-detail-cache.test.ts`: ключи старого и occurrence формата.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/task-target.test.ts app/hooks/use-task-detail.test.ts app/routes/task-detail.test.ts app/routes/task-edit.test.ts`
Expected: FAIL — target/routes нет, `id` ещё `number`.

- [ ] **Step 3: Реализовать target и маршруты**

- `getTaskTarget` возвращает `null` для некорректных данных; `taskPath` для occurrence — `/tasks/series/${seriesId}/occurrences/${occurrenceOn}`; subroutes — `taskTargetPath(target) + "/edit"` и т.д.
- `TaskDetailScreen` навигация использует `taskTargetPath`; fallback назад — `/tasks`.
- Occurrence route-модули — тонкие обёртки, парсят params и рендерят общий экран.
- `TaskResponse.id` сделать `number | null`; исправить все compile-ошибки в detail-хуках/экранах, где id передавался в numeric API (guard).
- Добавить `fetchTaskOccurrence`, `completeTaskOccurrence`, `updateTaskOccurrence`, `deleteTaskOccurrence` в хуки.
- `useDeleteTask` принимает `TaskTarget`; scope sheet из Task 8 вызывает его с occurrence/task target.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/lib/tasks/task-target.test.ts app/hooks/use-task-detail.test.ts app/routes/task-detail.test.ts app/routes/task-edit.test.ts app/routes/task-priority.test.ts app/routes/task-project.test.ts app/routes/task-labels.test.ts app/routes/task-reminders.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/task-target.ts app/lib/tasks/task-target.test.ts app/lib/tasks/types.ts app/lib/tasks/task-detail-cache.ts app/lib/tasks/task-detail-cache.test.ts app/hooks/use-task-detail.ts app/hooks/use-task-detail.test.ts app/components/tasks/detail/task-detail-screen.tsx app/routes.ts app/routes
git commit -m "feat: support virtual series occurrences"
```

---

### Task 10: Списки, завершение и кэши по taskKey

**Files:**
- Modify: `app/lib/tasks/completion-cache.ts`
- Modify: `app/lib/tasks/completion-cache.test.ts`
- Modify: `app/lib/tasks/task-completion.ts`
- Modify: `app/lib/tasks/task-completion.test.ts`
- Modify: `app/lib/tasks/today-tasks-cache.ts`
- Modify: `app/lib/tasks/today-tasks-cache.test.ts`
- Modify: `app/lib/tasks/search-tasks-cache.ts`
- Modify: `app/lib/tasks/search-tasks-cache.test.ts`
- Modify: `app/hooks/use-today-tasks.ts`
- Modify: `app/hooks/use-today-tasks.test.ts`
- Modify: `app/hooks/use-search-tasks.ts`
- Modify: `app/hooks/use-search-tasks.test.ts`
- Modify: `app/components/tasks/today/today-task-row.tsx`
- Modify: `app/components/tasks/today/today-task-row.test.ts`
- Modify: `app/components/tasks/today/today-task-group.tsx`
- Modify: `app/components/tasks/today/today-task-group.test.ts`
- Modify: `app/components/tasks/today/today-tasks-view.tsx`
- Modify: `app/components/tasks/today/today-tasks-view.test.ts`
- Modify: `app/components/tasks/search/search-results.tsx`
- Modify: `app/components/tasks/search/search-results.test.ts`
- Modify: `app/routes/tasks.tsx`
- Test: `app/routes/tasks.test.ts`
- Modify: `app/routes/task-search.tsx`
- Test: `app/routes/task-search.test.ts`

**Interfaces:**
- `TaskCompletionVariables`:
  ```ts
  interface TaskCompletionVariables {
    target: TaskTarget;
    nextCompleted: boolean;
  }
  ```
- `completeTaskTarget(target)`:
  - task → `completeTask(taskId)`;
  - occurrence → `completeTaskOccurrence(seriesId, occurrenceOn)`.
- `uncompleteTaskTarget(target, task)`:
  - только persisted (`task.id !== null`) → `uncompleteTask(task.id)`.
- `pendingTaskKey` из mutation variables (string); списки принимают `string | null`.
- `sameTask(a, b)`:
  - оба id !== null → id равны;
  - иначе `series_id` + `occurrence_on` равны.
- `replaceTaskInList(tasks, updatedTask)` — по `taskKey`/fallback.
- `applyTaskCompletion` принимает `taskKey`/target.
- `TodayTaskRow`: `isPending`, `key` — по ключу; время:
  - `task.all_day === true` → «Весь день»;
  - иначе `formatZonedTime`.
- `onOpenTask` использует `taskPath(task)`.
- Consumes: Task 9.

- [ ] **Step 1: Написать падающие тесты**

- completion cache: replace persisted by id, virtual by occurrence, virtual→persisted after complete.
- today/search cache: `pendingTaskKey`, optimistic virtual, progress unchanged/updated.
- rows: all-day «Весь день»; ключи; repeat icon; open path for virtual.
- routes: click virtual row → occurrence path; complete virtual → occurrence endpoint; persisted → task endpoint.
- `key` списков не `null`.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/completion-cache.test.ts app/lib/tasks/today-tasks-cache.test.ts app/lib/tasks/search-tasks-cache.test.ts app/components/tasks/today app/components/tasks/search/search-results.test.ts app/hooks/use-today-tasks.test.ts app/hooks/use-search-tasks.test.ts`
Expected: FAIL — pending numeric/id, all-day time.

- [ ] **Step 3: Реализовать ключи и завершение**

- Обновить сигнатуры компонентов/хуков на `pendingTaskKey: string | null`.
- `getPendingTaskKey(mutation)` вычислять из `variables.target`.
- `applyTaskCompletion`/`replaceTaskInList` использовать `taskKey` с fallback.
- Для виртуального `complete` ответ persisted: заменить по occurrence-ключу.
- `uncomplete` для виртуального не вызывать (кнопка доступна только completed persisted).
- All-day label в строке; цвет как у времени.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/lib/tasks/completion-cache.test.ts app/lib/tasks/today-tasks-cache.test.ts app/lib/tasks/search-tasks-cache.test.ts app/components/tasks/today app/components/tasks/search/search-results.test.ts app/hooks/use-today-tasks.test.ts app/hooks/use-search-tasks.test.ts app/routes/tasks.test.ts app/routes/task-search.test.ts`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app/lib/tasks/completion-cache.ts app/lib/tasks/completion-cache.test.ts app/lib/tasks/task-completion.ts app/lib/tasks/task-completion.test.ts app/lib/tasks/today-tasks-cache.ts app/lib/tasks/today-tasks-cache.test.ts app/lib/tasks/search-tasks-cache.ts app/lib/tasks/search-tasks-cache.test.ts app/hooks/use-today-tasks.ts app/hooks/use-today-tasks.test.ts app/hooks/use-search-tasks.ts app/hooks/use-search-tasks.test.ts app/components/tasks/today app/components/tasks/search/search-results.tsx app/components/tasks/search/search-results.test.ts app/routes/tasks.tsx app/routes/tasks.test.ts app/routes/task-search.tsx app/routes/task-search.test.ts
git commit -m "feat: handle virtual occurrences in lists and completion"
```

---

### Task 11: Поиск и удаление переходного слоя

**Files:**
- Modify: `app/lib/tasks/search-filters.ts`
- Modify: `app/lib/tasks/search-filters.test.ts`
- Modify: `app/lib/tasks/search-filters-reducer.ts`
- Modify: `app/lib/tasks/search-filters-reducer.test.ts`
- Modify: `app/components/tasks/search/filters/*`
- Modify: `app/lib/tasks/types.ts` — финальный контракт
- Modify: `app/lib/tasks/tasks-api.ts` — удалить `createSeries`, старые overloads
- Delete: `app/lib/tasks/task-due.ts` (если остался), `Series*`, `TaskRecurrence`
- Modify: все `*.test.ts` с `recurrence`, `series_id` fixtures — механически
- Modify: invalidation `["task-series"]` во всех хуках/`projects-query.ts`
- Test: полный `npm test` (на этом шаге впервые обязателен)

**Interfaces:**
- `SearchRecurrenceFilter = "all" | "recurring" | "one_off"`.
- `RECURRENCE_FILTER_OPTIONS`: «Повторяющиеся» (`recurring`), «Разовые» (`one_off`).
- `TaskListQuery.recurrence` final union; `repeat_period` optional.
- `TaskResponse`: new fields required; `id: number | null`; remove `recurrence`.
- `TaskCreateInput`: `due_date` required; remove `due_at`; `all_day`, `timezone`, `repeat`.
- `TaskUpdateInput`: remove `recurrence`; add new fields.
- Remove `TaskRecurrence`, `SeriesFrequency`, `SeriesCreateInput`, `SeriesResponse`, `createSeries`.
- Consumes: Task 10.

- [ ] **Step 1: Написать падающие тесты**

- search filters: build query `recurrence=recurring|one_off`; fingerprint; options; reducer.
- contract tests: `TaskResponse` fixture with new fields; no `recurrence`; `TaskCreateInput` requires `due_date`.
- `rg -n "task-series|createSeries|recurrence|isRecurring|SeriesCreateInput|SeriesResponse" app` → только тесты, которые будут обновлены; после реализации — 0 production occurrences.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/search-filters.test.ts app/lib/tasks/search-filters-reducer.test.ts`
Expected: FAIL — `regular`/`one_off` mapping старый.

- [ ] **Step 3: Обновить поиск и удалить переходный слой**

- Заменить значения recurrence и подписи.
- Удалить `createSeries`/`Series*`/`TaskRecurrence`/`due_at` из create input, `recurrence` из update/response, `isRecurring` из quick-add (если остался).
- Удалить `["task-series"]` invalidation.
- Обновить fixtures: добавить `due_date`, `due_time`, `all_day`, `timezone`, `deadline_at`, `repeat`, `occurrence_on`, `is_virtual`, `is_exception`, `recurrence_locked`; убрать `recurrence`.
- `TaskResponse.id` nullable: исправить `Number.isSafeInteger`/ключа маршрутов, где остались.
- `npm run typecheck` использовать как список оставшихся мест.

- [ ] **Step 4: Запустить полный тест и typecheck**

Run: `npm test && npm run typecheck`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add app
git commit -m "refactor: remove legacy recurrence model"
```

---

### Task 12: Документация, SSR и финальная проверка

**Files:**
- Modify: `AGENTS.md`
- Modify: `docs/agents/features/quick-add.md`
- Modify: `docs/agents/features/task-detail.md`
- Modify: `docs/agents/features/task-edit.md`
- Modify: `docs/agents/features/reminders.md`
- Modify: `docs/agents/features/search.md`
- Create: `docs/agents/features/task-scheduling.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/agents/data-and-state.md` (ключи/инвалидации)
- Modify: `docs/agents/structure.md` (новые маршруты)

**Interfaces:**
- Документы фиксируют: новую шторку, `repeat`, `deadline`, `all_day`, scope, occurrence-маршруты, виртуальные экземпляры, ошибки, кэши, ручные проверки.
- Consumes: Task 1–11.

- [ ] **Step 1: Обновить документацию**

- `task-scheduling.md`: поля, payload, шторка, пресеты, валидации, scope, stop repeat, удаление, occurrence.
- `quick-add.md`: `POST /tasks` с repeat; чипы; all-day.
- `task-detail.md`/`task-edit.md`: дата, срок, repeat, deadline, scope, occurrence.
- `reminders.md`: scope.
- `search.md`: новые recurrence values.
- `qa.md`: сценарии из раздела 2 спецификации, включая virtual, all-day, repeat 14/10/until, delete scopes, stop repeat.
- `AGENTS.md`: быстрая карта и инварианты.

- [ ] **Step 2: Проверить SSR**

Run: `npm run build && npm start`
Then:
```bash
curl -s http://localhost:3000/tasks/series/7/occurrences/2026-11-06 | rg "TaskDetailSkeleton|Задача"
curl -s http://localhost:3000/tasks/series/7/occurrences/2026-11-06/edit | rg "Skeleton"
```
Expected: только скелетон/публичный `meta`, без данных задачи, полей и повтор/дедлайн значений.

- [ ] **Step 3: Финальная проверка**

Run: `npm test && npm run typecheck && npm run build`
Expected: PASS. Затем ручные проверки в Telegram по `docs/agents/qa.md`.

- [ ] **Step 4: Коммит**

```bash
git add AGENTS.md docs
git commit -m "docs: document scheduling and recurrence model"
```

---

## Self-Review

**Spec coverage:**

| Spec | Tasks |
| --- | --- |
| FR-1 API/типы | 1, 3, 9, 11 |
| FR-2 шторка даты | 4, 5, 6 |
| FR-3 повтор | 1, 2, 4, 5, 6, 7 |
| FR-4 создание | 2, 5 |
| FR-5 детали/редактирование | 2, 6 |
| FR-6 scope серии | 7 |
| FR-7 удаление | 8 |
| FR-8 виртуальные экземпляры/списки | 9, 10 |
| FR-9 поиск | 11 |
| FR-10 кэши/ошибки/тесты/доки | 6, 7, 10, 11, 12 |
| Визуальная спецификация | 4, 6, 7, 8 |
| НФТ | Global Constraints, 12 |

**Type consistency:** `TaskRepeat`, `TaskEditScope`, `TaskDeleteScope`, `ScheduleDraft`, `ScheduleSource`, `TaskScheduleUpdate`, `TaskTarget`, `taskKey`, `taskPath`, `SeriesScopeSelector`, `DeleteTaskScopeSheet` определены один раз и используются в последующих задачах под теми же именами.

**Review Focus tests:** all-day — Task 2/6/10; repeat boundaries — Task 1/2/4; scope — Task 7; deadline — Task 2/6; virtual `id=null` — Task 9/10; delete off-grid — Task 8; stop repeat — Task 7; errors — Task 6/7/8.

**Proportion:** план фиксирует интерфейсы, файлы и проверяемые тесты; тела алгоритмов оставлены исполнителю, кроме точных строк копирайта и payload-правил из спецификации.
