# Schedule Sheet Figma Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести вёрстку шторки «Дата и время задачи», меню повтора и шага «Повтор задачи» к фреймам Figma, не меняя логику и календарь.

**Architecture:** Правки только в трёх компонентах `app/components/tasks/schedule/`: `schedule-step.tsx` (строки, иконки, отступы, `TimeInput`), `repeat-menu.tsx` (радиус и типографика меню), `repeat-settings-step.tsx` (поля, радиокружок, типографика). Поведение, API, payload, календарь и общие примитивы не меняются.

**Tech Stack:** React 19, TypeScript 5.9 strict, Tailwind CSS 4, Vitest (`renderToStaticMarkup`), React Router 8.

**Spec:** `frontend/docs/specs/2026-11-17-schedule-sheet-figma-layout/spec.md`

## Global Constraints

- Логику, API, payload, `scope`, `repeat`, `deadline_at`, occurrence-маршруты и кэши не менять.
- `Calendar` (`app/components/tasks/quick-add/calendar.tsx`) не трогать.
- Цвета — только токены `app-*`; без `dark:` и хардкода hex.
- Шрифт — системный; Inter не подключать.
- Меню повтора: ширина по строке-якорю, шесть пунктов, портал, позиционирование, фокус и анимация без изменений.
- `BottomSheet`, `SheetHeader`, `BottomSheetFooter`, `Switch`, `Collapsible`, `SelectField` (кроме `size="large"` в шаге повтора) не менять.
- Новые зависимости не добавлять.
- Тесты — Vitest, `renderToStaticMarkup`; jsdom/Testing Library не использовать.
- Коммиты не создавать без отдельной просьбы.

## Review Focus

- Ширина `320px`: дата + время + шеврон в одной строке — дата усекается, время и шеврон остаются видимыми.
- Длинный summary повтора + шеврон `24×24` — текст усекается, шеврон не сжимается.
- Строка «После» на `320px`: поле `65px` + «повторов» + радиоподпись не пересекаются и не вызывают горизонтальный скролл.
- Клавиатура в `TimeInput` `51px`: футер и кнопка «Готово» не прыгают.
- iOS/WKWebView: текст в полях интервала и количества — не меньше `16px`, авто-зум не срабатывает.

---

### Task 1: Строки и отступы `ScheduleStep`

**Files:**
- Modify: `frontend/app/components/tasks/schedule/schedule-step.tsx:41-42, 211-405`
- Modify: `frontend/app/components/ui/time-input.tsx:5-8`
- Test: `frontend/app/components/tasks/schedule/schedule-step.test.ts`
- Test: `frontend/app/components/ui/time-input.test.ts`

**Interfaces:**
- Consumes: `ROW_CLASSES`, `Switch`, `Collapsible`, `AssetIcon` без изменения сигнатур.
- Produces: `TimeInput` получает `size: "default" | "compact" | "large"`; `large` — `h-[51px] rounded-[15px] text-[16px]`, `default`/`compact` не меняются. `ScheduleStepProps` не меняются.

- [ ] **Step 1: Добавить падающие проверки вёрстки**

В `time-input.test.ts` добавить:

```ts
it("renders the large schedule pill", () => {
  const html = renderToStaticMarkup(
    createElement(TimeInput, {
      value: "16:00",
      onChange: () => {},
      size: "large",
    }),
  );

  expect(html).toContain("h-[51px]");
  expect(html).toContain("text-[16px]");
});
```

В `schedule-step.test.ts` добавить после существующего теста про шеврон:

```ts
it("uses 16px row labels and white row icons", () => {
  const html = render();

  expect(html).toContain("size-5 text-app-text");
  expect(html).toContain("text-[16px] text-app-text");
  expect(html).toContain("text-[16px] text-app-text-secondary");
  expect(html).toContain("text-[16px] text-app-accent");
});

it("uses the frame spacing for the date, repeat and deadline rows", () => {
  const html = render();

  expect(html).toContain("mt-[10px]");
  expect(html).toContain("min-h-[36px] pb-[15px]");
  expect(html.match(/min-h-\[43px\]/g)).toHaveLength(2);
  expect(html.match(/flex h-7 items-center/g)).toHaveLength(2);
  expect(html).not.toContain("mt-[15px] border-t border-app-stroke pt-[15px]");
  expect(html).not.toContain("pt-[17px]");
});

it("renders the repeat chevron at 24px in the primary text color", () => {
  const html = render();

  expect(html).toContain("size-6 text-app-text");
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `cd frontend && npm test -- app/components/ui/time-input.test.ts app/components/tasks/schedule/schedule-step.test.ts`
Expected: новые тесты FAIL — нет `size: "large"`; нет `text-[16px]`, `mt-[10px]`, `min-h-[36px] pb-[15px]`, второго `min-h-[43px]`, обёрток `flex h-7 items-center`, `size-6 text-app-text`; есть старые `mt-[15px] … pt-[15px]` и `pt-[17px]`.

- [ ] **Step 3: Добавить `TimeInput size="large"`**

В `ui/time-input.tsx` добавить в `SIZE_CLASSES` вариант
`large: "h-[51px] rounded-[15px] text-[16px]"`. `default` и `compact`
не менять.

- [ ] **Step 4: Реализовать строки «Весь день» и даты**

В `schedule-step.tsx`:

- Строка «Весь день» — `min-h-[43px] items-center pt-[15px]`, зазор `gap-[15px]`, текст `text-[16px]`, иконка `size-5 text-app-text`.
- `Switch` обернуть в `<div className="flex h-7 items-center">`: кнопка остаётся `44px`, но в раскладке занимает `28px`; трек встаёт в `15..43px`.
- Обёртка блока даты — `mt-[10px]` вместо `mt-[15px]`.
- Кнопка даты — `min-h-[36px] pb-[15px]`, внутренний зазор `gap-[15px]`; дата `text-[16px] text-app-text-secondary`, время `text-[16px] text-app-accent`.
- Строка времени под календарём — `mt-[15px] flex min-h-[81px] items-center justify-between gap-[15px] py-[15px]`, без `border-t` и без `pt-[17px]`; `TimeInput` получает `size="large"`.

- [ ] **Step 5: Реализовать строки повтора и дедлайна**

- Секция повтора — только `border-t border-app-stroke` (без `mt-[15px]` и `pt-[15px]`).
- Строка повтора — `min-h-[51px]`, зазор `gap-[15px]`, иконка `size-5 shrink-0 text-app-text`, summary `text-[16px] text-app-text`, шеврон `size-6 text-app-text`.
- Секция дедлайна — только `border-t border-app-stroke` (без `mt-[15px]` и `pt-[15px]`).
- Строка дедлайна — `min-h-[43px] items-center pt-[15px]`, зазор `gap-[15px]`, иконка/текст `size-5 text-app-text` / `text-[16px] text-app-text`.
- `Switch` дедлайна — в таком же контейнере `<div className="flex h-7 items-center">`, как «Весь день».
- Кнопка даты дедлайна — `mt-[15px] min-h-[36px] pb-[15px]`, зазор `gap-[15px]`, дата `text-[16px] text-app-text-secondary`, время `text-[16px] text-app-accent`.
- Строка времени дедлайна — `mt-[15px] flex min-h-[81px] items-center justify-between gap-[15px] py-[15px]`; `TimeInput` с `size="large"`.

- [ ] **Step 6: Прогнать тесты компонентов**

Run: `cd frontend && npm test -- app/components/ui/time-input.test.ts app/components/tasks/schedule/schedule-step.test.ts`
Expected: PASS.

- [ ] **Step 7: Прогнать все тесты**

Run: `cd frontend && npm test`
Expected: PASS.

---

### Task 2: Меню повтора

**Files:**
- Modify: `frontend/app/components/tasks/schedule/repeat-menu.tsx:31-32, 189, 373`
- Test: `frontend/app/components/tasks/schedule/repeat-menu.test.ts`

**Interfaces:**
- Consumes: `RepeatMenuContent`, `RepeatMenu` без изменения пропсов.
- Produces: тот же контракт; меняются классы и текст пункта.

- [ ] **Step 1: Обновить тесты меню**

В `repeat-menu.test.ts`:

- Заменить все `"Настроить…"` на `"Настроить..."` (4 вхождения: рендер, active custom, клик, accent/no-border).
- Добавить тест:

```ts
it("uses 16px option text", () => {
  const html = render();

  expect(html).toContain("text-[16px]");
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `cd frontend && npm test -- app/components/tasks/schedule/repeat-menu.test.ts`
Expected: FAIL — текст пункта ещё «Настроить…», класс текста `text-[15px]`.

- [ ] **Step 3: Обновить `OPTION_CLASSES` и текст**

- `OPTION_CLASSES`: `text-[15px]` → `text-[16px]`.
- Текст пункта: `Настроить…` → `Настроить...`.

- [ ] **Step 4: Обновить радиус карточки меню**

В `RepeatMenu` заменить `rounded-[25px]` на `rounded-[28px]` (остальные классы карточки — `fixed z-[60] … border border-app-stroke bg-app-card p-[15px]` — не менять).

- [ ] **Step 5: Прогнать тесты**

Run: `cd frontend && npm test -- app/components/tasks/schedule/repeat-menu.test.ts`
Expected: PASS.

---

### Task 3: Шаг «Повтор задачи»

**Files:**
- Modify: `frontend/app/components/tasks/schedule/repeat-settings-step.tsx:32-33, 45-76, 179-302`
- Test: `frontend/app/components/tasks/schedule/repeat-settings-step.test.ts`

**Interfaces:**
- Consumes: `SelectField` с `size="large"`.
- Produces: локальный `NumberField` получает `variant: "interval" | "count"`; остальные пропсы `RepeatSettingsStepProps` не меняются.

- [ ] **Step 1: Обновить тесты полей, радиокружка и даты**

В тесте «renders the interval and period controls» добавить проверку
селекта периода:

```ts
expect(html).toMatch(
  /<button(?=[^>]*aria-label="Период повторения")(?=[^>]*h-\[51px\])(?=[^>]*text-\[16px\])[^>]*>/,
);
```

Заменить тест «styles the count input like the interval input» на:

```ts
it("uses the Figma sizes for the interval and count inputs", () => {
  const html = render(
    buildRepeat({ end: { type: "after_count", count: 10 } }),
  );

  expect(html).toMatch(
    /<input(?=[^>]*aria-label="Интервал")(?=[^>]*w-\[114px\])(?=[^>]*text-\[16px\])(?=[^>]*font-semibold)(?=[^>]*text-app-accent)[^>]*>/,
  );
  expect(html).toMatch(
    /<input(?=[^>]*aria-label="Количество повторов")(?=[^>]*w-\[65px\])(?=[^>]*text-\[16px\])(?=[^>]*text-app-text)[^>]*>/,
  );
  expect(html).toContain("повторов");
});

it("uses a 10px selected radio dot and solid secondary borders", () => {
  const html = render(buildRepeat());

  expect(html).toContain("size-2.5");
  expect(html).toContain("border-app-text-secondary");
  expect(html).not.toContain("border-app-text-secondary/55");
});

it("renders the selected until date in secondary text", () => {
  const html = render(
    buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
  );

  expect(html).toContain("text-[16px] text-app-text-secondary");
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `cd frontend && npm test -- app/components/tasks/schedule/repeat-settings-step.test.ts`
Expected: FAIL — селект `49px/15px`, поля `114×48`/`17px`, нет «повторов», кружок `15px`, дата `text-app-text`.

- [ ] **Step 3: Обновить `NumberField`**

```ts
type NumberFieldVariant = "interval" | "count";

const NUMBER_FIELD_VARIANT_CLASSES: Record<NumberFieldVariant, string> = {
  interval: "h-[49px] w-[114px] text-[16px] font-semibold text-app-accent",
  count: "h-[51px] w-[65px] text-[16px] text-app-text",
};
```

`NumberField` принимает `variant: NumberFieldVariant`; базовые классы —
`shrink-0 rounded-[15px] bg-app-track p-0 text-center outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent/45`, затем классы варианта. В поле интервала передать `variant="interval"`, в поле количества — `variant="count"`.

- [ ] **Step 4: Обновить радиокружок и подписи**

- `RADIO_CLASSES`: `text-[15px]` → `text-[16px]`.
- `RadioMark`: невыбранный — `border-app-text-secondary` (без `/55`); выбранная точка — `size-2.5` (вместо `size-[15px]`).

- [ ] **Step 5: Обновить отступы и типографику шага**

- Блок интервала: убрать `gap-[5px]`; «Интервал» — `text-[16px]`; подзаголовок — `mt-[10px]`; строка полей — `mt-[5px]`; подсказка — `mt-[5px]`; блок — `pb-[15px]`.
- `SelectField` периода — добавить `size="large"`.
- Блок «Окончание»: убрать `border-t border-app-stroke pt-[15px]`; заголовок — `text-[16px]`; радиогруппа без дополнительного зазора от заголовка.
- «Никогда» — `min-h-[52px]`.
- «После» — `min-h-[82px] border-b border-app-stroke py-[15px]`; справа группа `flex items-center gap-[10px]` из `NumberField variant="count"` и `<span className="text-[16px] text-app-text">повторов</span>`.
- «Дата» — `min-h-[51px]`; кнопка даты — `text-[16px] text-app-text-secondary`, шеврон `size-5` наследует вторичный цвет.
- Подсказка окончания — `pt-[15px] pb-[15px]`.

- [ ] **Step 6: Прогнать тесты**

Run: `cd frontend && npm test -- app/components/tasks/schedule/repeat-settings-step.test.ts`
Expected: PASS.

---

### Task 4: Документация и полная проверка

**Files:**
- Modify: `frontend/docs/agents/ui.md:32-36, 123-131`
- Modify: `frontend/docs/agents/features/task-scheduling.md:37-136`
- Modify: `frontend/docs/agents/features/quick-add.md:38-39`
- Modify: `frontend/docs/agents/features/task-detail.md:20`
- Modify: `frontend/docs/agents/qa.md:105-108, 446-470, 489`
- Modify: `frontend/AGENTS.md:93`

**Interfaces:**
- Consumes: финальные классы из задач 1–3.
- Produces: актуальные описания UI и ручных проверок.

- [ ] **Step 1: Обновить `ui.md`**

- Числовые поля: интервал `114×49`, количество `65×51`, текст `16px`;
  интервал — semibold `app-accent`, количество — regular `app-text` и
  подпись «повторов» `16px` `app-text`.
- Меню повтора: радиус `28px`, текст пунктов `16px`, «Настроить...»,
  шеврон строки `24×24` `app-text`.
- Убрать упоминания `15px`/`25px`/`114×48` для этих элементов.

- [ ] **Step 2: Обновить `task-scheduling.md`**

- Строки шторки: текст `16px`, иконки `20×20` `app-text`, зазор `15px`;
  дата — `app-text-secondary`, время — `app-accent`; шеврон повтора
  `24×24` `app-text`.
- Меню: радиус `28px`, текст `16px`, «Настроить...».
- Шаг повтора: поля `114×49`/`65×51`, «повторов», радиокружок `10px`,
  дата окончания `app-text-secondary`, отступы из спеки.
- Сохранить все поведенческие описания без изменений.

- [ ] **Step 3: Обновить `quick-add.md`**

Заменить «Настроить…» на «Настроить...»; проверить, что описание меню не
противоречит новым размерам.

- [ ] **Step 4: Обновить `qa.md`, `task-detail.md` и `AGENTS.md`**

- `qa.md`: заменить все живые «Настроить…» на «Настроить...» (строки
  `105`, `108`, `459`, `461`, `489`); шеврон повтора — `24×24` белый
  (вместо `15×15`).
- `qa.md`: добавить проверки строк/иконок `16px`/белых; поля
  количества `65×51` с «повторов»; радиокружка `10px`; серой даты
  окончания; меню с радиусом `28px` и текстом `16px`.
- `task-detail.md:20` — «Настроить...».
- `AGENTS.md:93` — «Настроить...» в перечислении меню повтора.
- Ширины `320/412/448px`, safe-area, клавиатура — без изменений.

- [ ] **Step 5: Полная проверка**

Run: `cd frontend && npm test && npm run typecheck && npm run build`
Expected: все команды завершаются успешно.

- [ ] **Step 6: Проверить SSR-ответ**

Run: `cd frontend && npm start & sleep 3 && curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/tasks && kill %1`
Expected: `200` (шторка клиентская, SSR страницы не ломается).

- [ ] **Step 7: Ручная проверка в Telegram**

Открыть `/tasks/:id`, шторку «Дата и время задачи» и быстрое создание:
timed/all-day, раскрытый календарь, меню повтора, «Настроить...»,
«После» с вводом количества, «Дата» с календарём, дедлайн; ширины
`320/412/448px`, safe-area, клавиатура, тёмная тема.
