# Полировка шторки расписания, календаря и меню повтора — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Исправить вёрстку строки повтора и меню, открывать меню поверх контента, заменить селект количества на числовой инпут и добавить плавные анимации раскрытия календарей и смены месяца.

**Architecture:** `RepeatMenu` превращается в якорный портал с общей чистой функцией позиционирования; `RepeatMenuContent` остаётся презентационным. `ScheduleStep` передаёт `open` и `anchorRef`, а раскрытие календарей/секций переводится на существующий `Collapsible`. `Calendar` получает `AnimatePresence` для смены месяца. `RepeatSettingsStep` использует локальное числовое поле для интервала и количества. API, payload и бизнес-правила не меняются.

**Tech Stack:** React 19, React Router 8 Framework Mode, TypeScript 5.9 strict, Tailwind CSS 4, `motion/react`, Vitest (node, `renderToStaticMarkup`).

**Spec:** `docs/specs/2026-11-15-schedule-ui-polish/spec.md`

## Global Constraints

- API, payload, `repeat`, `scope`, `deadline_at`, occurrence-маршруты и кэши не меняются.
- Тексты подсказок, ошибок, summary и названия пунктов не меняются.
- Только Tailwind CSS 4 и токены `app-*`; тема всегда тёмная; без `dark:`, хардкода цветов и новых зависимостей.
- `cn()` не выполняет merge: не передавать одновременно конфликтующие классы (`text-app-text` + `text-app-accent`).
- Не обращаться к `window`/`document` на верхнем уровне модулей; портал меню — только после монтирования.
- TypeScript strict, без `any`; типы через `import type`; файлы — `kebab-case`, компоненты — `PascalCase`.
- Тесты — Vitest (среда `node`), `app/**/*.test.ts`, `renderToStaticMarkup`; jsdom и Testing Library не использовать.
- Анимации — на уже установленном `motion/react`; `prefers-reduced-motion` уважается.
- Ширины `320/412/448px`, safe-area и клавиатура; футер шторки остаётся `sticky`.
- Проверки: `npm test`, `npm run typecheck`, `npm run build`. Линтера нет; `npm run lint` не добавлять.
- Не коммитить без явной просьбы пользователя.

## Review Focus

- Меню повтора не сдвигает подсказку дедлайна, `SeriesScopeSelector` и футер; не обрезается телом шторки.
- Позиционирование меню: flip вверх при нехватке места, clamp по левому/правому краю, `maxHeight` и скролл.
- Внешний клик не должен закрывать и тут же переоткрывать меню при нажатии на строку повтора.
- Фокус: активный пункт получает фокус, стрелки работают, Escape и закрытие возвращают фокус на строку.
- «Настроить…» действительно синий; под «Каждый год» есть разделитель; под «Настроить…» — нет.
- Количество: пусто/`0`/`100` блокируют «Готово», `99` валидно, ввод только цифр, значение по умолчанию `10`.
- Раскрытие календарей не ломает `all-day`: время скрывается, календарь остаётся открытым.
- Смена месяца не добавляет второй grid в SSR и не меняет высоту сетки.
- `RepeatMenu` в SSR не рендерит портал; гидратация без ошибок.

---

### Task 1: Чистая функция позиционирования поповера

**Files:**
- Create: `app/lib/ui/popover-position.ts`
- Test: `app/lib/ui/popover-position.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface PopoverAnchorRect {
    top: number;
    bottom: number;
    left: number;
    width: number;
  }

  export interface PopoverViewport {
    width: number;
    height: number;
  }

  export interface PopoverPositionOptions {
    width: number;
    estimatedHeight: number;
    minHeight?: number;
    gutter?: number;
    gap?: number;
  }

  export interface PopoverPosition {
    top: number;
    left: number;
    width: number;
    maxHeight: number;
    placement: "above" | "below";
  }

  export function getPopoverPosition(
    anchor: PopoverAnchorRect,
    viewport: PopoverViewport,
    options: PopoverPositionOptions,
  ): PopoverPosition;
  ```
- Consumes: ничего; функция не обращается к DOM.

- [ ] **Step 1: Написать падающие тесты**

Создать `popover-position.test.ts` с кейсами:

1. Открытие вниз:
   ```ts
   const position = getPopoverPosition(
     { top: 100, bottom: 140, left: 20, width: 300 },
     { width: 400, height: 800 },
     { width: 300, estimatedHeight: 348, minHeight: 53 },
   );

   expect(position).toEqual({
     top: 148,
     left: 20,
     width: 300,
     maxHeight: 637,
     placement: "below",
   });
   ```
2. Flip вверх:
   ```ts
   const position = getPopoverPosition(
     { top: 600, bottom: 640, left: 20, width: 300 },
     { width: 400, height: 800 },
     { width: 300, estimatedHeight: 348, minHeight: 53 },
   );

   expect(position.placement).toBe("above");
   expect(position.top).toBe(244);
   expect(position.maxHeight).toBe(577);
   ```
3. Clamp по левому краю:
   ```ts
   const position = getPopoverPosition(
     { top: 100, bottom: 140, left: 380, width: 300 },
     { width: 400, height: 800 },
     { width: 300, estimatedHeight: 348, minHeight: 53 },
   );

   expect(position.left).toBe(85);
   ```
4. Узкий вьюпорт:
   ```ts
   const position = getPopoverPosition(
     { top: 100, bottom: 140, left: 0, width: 336 },
     { width: 320, height: 800 },
     { width: 336, estimatedHeight: 348, minHeight: 53 },
   );

   expect(position.width).toBe(290);
   expect(position.left).toBe(15);
   ```
5. `maxHeight` не меньше `minHeight`, даже если места мало:
   ```ts
   const position = getPopoverPosition(
     { top: 700, bottom: 740, left: 20, width: 300 },
     { width: 400, height: 760 },
     { width: 300, estimatedHeight: 348, minHeight: 53 },
   );

   expect(position.maxHeight).toBeGreaterThanOrEqual(53);
   ```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/ui/popover-position.test.ts`
Expected: FAIL — модуль не существует.

- [ ] **Step 3: Реализовать функцию**

Логика:

```ts
const gutter = options.gutter ?? 15;
const gap = options.gap ?? 8;
const width = Math.max(
  0,
  Math.min(options.width, viewport.width - gutter * 2),
);
const left = Math.max(
  gutter,
  Math.min(anchor.left, viewport.width - width - gutter),
);
const spaceBelow = viewport.height - anchor.bottom - gutter;
const spaceAbove = anchor.top - gutter;
const placeAbove =
  spaceBelow < options.estimatedHeight && spaceAbove > spaceBelow;
const top = placeAbove
  ? Math.max(gutter, anchor.top - options.estimatedHeight - gap)
  : anchor.bottom + gap;
const available = placeAbove
  ? spaceAbove - gap
  : viewport.height - top - gutter;

return {
  top,
  left,
  width,
  maxHeight: Math.max(options.minHeight ?? 0, available),
  placement: placeAbove ? "above" : "below",
};
```

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `npx vitest run app/lib/ui/popover-position.test.ts`
Expected: PASS.

---

### Task 2: Шевроны строки повтора и визуальные классы меню

**Files:**
- Create: `app/assets/icons/chevron-up-down.svg`
- Modify: `app/components/tasks/schedule/schedule-step.tsx`
- Modify: `app/components/tasks/schedule/repeat-menu.tsx`
- Test: `app/components/tasks/schedule/schedule-step.test.ts`
- Test: `app/components/tasks/schedule/repeat-menu.test.ts`

**Interfaces:**
- Produces: иконка `chevron-up-down.svg` с двумя шевронами.
- Produces: `OPTION_CLASSES` без цвета текста; пресеты получают `text-app-text`, «Настроить…» — `text-app-accent`.
- Consumes: `AssetIcon`.

- [ ] **Step 1: Написать падающие тесты**

В `schedule-step.test.ts` добавить:

```ts
it("renders a single stacked up-down chevron in the repeat row", () => {
  const html = render();

  expect(html).toContain("chevron-up-down.svg");
  expect(html).not.toContain("-ml-[9px]");
});
```

В `repeat-menu.test.ts` расширить `findButton`, чтобы возвращать `className`, и добавить:

```ts
it("separates every preset including the last one", () => {
  const element = RepeatMenuContent({
    repeat: null,
    onSelectPreset: () => {},
    onCustom: () => {},
    onClose: () => {},
  });

  for (const label of [
    "Не повторяется",
    "Каждый день",
    "Каждую неделю",
    "Каждый месяц",
    "Каждый год",
  ]) {
    const button = findButton(element, label);

    expect(button?.props.className).toContain("border-b");
    expect(button?.props.className).toContain("border-app-stroke");
  }
});

it("keeps the custom option accent-colored and without a bottom border", () => {
  const element = RepeatMenuContent({
    repeat: null,
    onSelectPreset: () => {},
    onCustom: () => {},
    onClose: () => {},
  });
  const button = findButton(element, "Настроить…");

  expect(button?.props.className).toContain("text-app-accent");
  expect(button?.props.className).not.toContain("text-app-text");
  expect(button?.props.className).not.toContain("border-b");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/schedule/schedule-step.test.ts app/components/tasks/schedule/repeat-menu.test.ts`
Expected: FAIL — иконки `chevron-up-down.svg` нет, классы ещё конфликтуют, у «Каждый год» нет `border-b`.

- [ ] **Step 3: Добавить иконку и исправить классы**

Создать `chevron-up-down.svg`:

```svg
<svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
<path d="M7 9L12 4L17 9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M7 15L12 20L17 15" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
```

В `schedule-step.tsx` заменить блок пары шевронов:

```tsx
<span aria-hidden="true" className="flex shrink-0 items-center">
  <AssetIcon
    className="size-[15px] text-app-text-secondary"
    src={chevronUpDownIcon}
  />
</span>
```

Импортировать `chevronUpDownIcon` из
`~/assets/icons/chevron-up-down.svg`; импорт `chevronDownIcon` оставить
для строк дат.

В `repeat-menu.tsx`:

- убрать `text-app-text` из `OPTION_CLASSES`;
- для пресетов добавить `text-app-text`;
- для «Настроить…» оставить `text-app-accent`;
- заменить условие границы на безусловный `border-b border-app-stroke`
  для всех пяти пресетов;
- у «Настроить…» границы нет.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npx vitest run app/components/tasks/schedule/schedule-step.test.ts app/components/tasks/schedule/repeat-menu.test.ts`
Expected: PASS.

---

### Task 3: Меню повтора как якорный портал

**Files:**
- Modify: `app/components/tasks/schedule/repeat-menu.tsx`
- Modify: `app/components/tasks/schedule/schedule-step.tsx`
- Test: `app/components/tasks/schedule/repeat-menu.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface RepeatMenuContentProps {
    repeat: TaskRepeat | null;
    onSelectPreset: (period: RepeatPeriod | null) => void;
    onCustom: () => void;
    onClose: () => void;
    optionRefs?: RefObject<Array<HTMLButtonElement | null>>;
    tabbableIndex?: number;
    onOptionFocus?: (index: number) => void;
  }

  export interface RepeatMenuProps extends RepeatMenuContentProps {
    open: boolean;
    anchorRef: RefObject<HTMLButtonElement | null>;
  }
  ```
- Consumes: `getPopoverPosition` из Task 1, `createPortal`,
  `AnimatePresence`, `motion`, `useReducedMotion`.

- [ ] **Step 1: Обновить тесты**

- Перевести хелпер `render()` в `repeat-menu.test.ts` на
  `RepeatMenuContent`, потому что `RepeatMenu` на сервере портал не
  рендерит.
- Добавить тест SSR:

```ts
it("does not render the portal during SSR", () => {
  const anchorRef = createRef<HTMLButtonElement | null>();
  const html = renderToStaticMarkup(
    createElement(RepeatMenu, {
      open: true,
      anchorRef,
      repeat: null,
      onSelectPreset: () => {},
      onCustom: () => {},
      onClose: () => {},
    }),
  );

  expect(html).toBe("");
});
```

- Убедиться, что тесты `RepeatMenuContent` (listbox, Escape, стрелки,
  выбор пресета, «Настроить…») остаются зелёными.

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/schedule/repeat-menu.test.ts`
Expected: FAIL — у `RepeatMenu` ещё нет `open`/`anchorRef`, SSR-тест
не компилируется.

- [ ] **Step 3: Реализовать портал**

В `repeat-menu.tsx`:

1. Разделить `RepeatMenuContentProps` и `RepeatMenuProps`; в
   `RepeatMenuContent` не передавать `open`/`anchorRef`.
2. Убрать из `RepeatMenuContent` карточные классы (`mt-[10px]`,
   `rounded-[25px]`, `border border-app-stroke`, `bg-app-card`,
   `p-[15px]`, `shadow-lg`): карточкой и скроллом теперь владеет
   motion-обёртка портала; внутри остаётся только `w-full` и
   `role="listbox"`.
3. В `RepeatMenu` добавить:
   - `mounted` (через `useEffect`);
   - `position` (`PopoverPosition | null`);
   - `listRef` на контейнер меню;
   - `previouslyFocusedRef`;
   - `shouldReduceMotion = useReducedMotion()`.
4. При `open`:
   - вычислить позицию через `anchorRef.current.getBoundingClientRect()` и
     `getPopoverPosition` с `width: rect.width`,
     `estimatedHeight: 348`, `minHeight: 53`;
   - закрывать меню по `resize`, внешнему `pointerdown` и скроллу вне
     меню; клики по `anchorRef.current` и `listRef.current` игнорировать;
   - сбросить `focusedIndex` на `getActiveOptionIndex(repeat)`;
   - запомнить `document.activeElement` для восстановления фокуса;
   - после появления `position` сфокусировать активный пункт через
     `requestAnimationFrame`.
5. При закрытии:
   - восстановить фокус на запомненный элемент, если он ещё в документе.
6. Оставить документный `keydown` для стрелок/Escape, но подключать его
   только при `open`.
7. Рендер:

```tsx
if (!mounted) {
  return <></>;
}

return createPortal(
  <AnimatePresence>
    {open && position ? (
      <motion.div
        ref={listRef}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        className="fixed z-[60] overflow-y-auto overscroll-contain rounded-[25px] border border-app-stroke bg-app-card p-[15px]"
        exit={{
          opacity: 0,
          scale: shouldReduceMotion ? 1 : 0.96,
          y: shouldReduceMotion ? 0 : position.placement === "above" ? 4 : -4,
        }}
        initial={{
          opacity: 0,
          scale: shouldReduceMotion ? 1 : 0.96,
          y: shouldReduceMotion ? 0 : position.placement === "above" ? 4 : -4,
        }}
        style={{
          top: position.top,
          left: position.left,
          width: position.width,
          maxHeight: position.maxHeight,
          transformOrigin:
            position.placement === "above" ? "bottom" : "top",
          boxShadow: "0 12px 40px rgba(0, 0, 0, 0.25)",
        }}
        transition={{ duration: shouldReduceMotion ? 0 : 0.16, ease: "easeOut" }}
      >
        <RepeatMenuContent
          onClose={props.onClose}
          onCustom={props.onCustom}
          onOptionFocus={setFocus}
          onSelectPreset={props.onSelectPreset}
          optionRefs={optionRefs}
          repeat={props.repeat}
          tabbableIndex={focusedIndex}
        />
      </motion.div>
    ) : null}
  </AnimatePresence>,
  document.body,
);
```

7. В `schedule-step.tsx`:
   - добавить `const repeatButtonRef = useRef<HTMLButtonElement>(null);`
   - повесить `ref={repeatButtonRef}` на кнопку строки повтора;
   - заменить условный рендер `RepeatMenu` на постоянный:

```tsx
<RepeatMenu
  anchorRef={repeatButtonRef}
  onClose={() => setIsRepeatMenuOpen(false)}
  onCustom={handleCustomRepeat}
  onSelectPreset={handleRepeatPreset}
  open={!repeatLocked && isRepeatMenuOpen}
  repeat={value.repeat}
/>
```

- [ ] **Step 4: Запустить тесты и typecheck**

Run: `npx vitest run app/components/tasks/schedule/repeat-menu.test.ts app/components/tasks/schedule/schedule-step.test.ts`
Expected: PASS.
Run: `npm run typecheck`
Expected: PASS.

---

### Task 4: Числовой инпут количества повторов

**Files:**
- Modify: `app/components/tasks/schedule/repeat-settings-step.tsx`
- Test: `app/components/tasks/schedule/repeat-settings-step.test.ts`

**Interfaces:**
- Produces: локальный `NumberField` с пропсами
  `{ label: string; value: number; onChange: (raw: string) => void }`.
- Consumes: `parseDigits` (остаётся локальной функцией).

- [ ] **Step 1: Обновить тесты**

В `repeat-settings-step.test.ts`:

1. Заменить проверку «10 Повторов»:

```ts
it("renders the after-count option as a numeric input", () => {
  const html = render(
    buildRepeat({
      interval: 14,
      end: { type: "after_count", count: 10 },
    }),
  );

  expect(html).toMatch(
    /<input(?=[^>]*aria-label="Количество повторов")(?=[^>]*inputmode="numeric")[^>]*value="10"/,
  );
  expect(html).not.toContain("10 Повторов");
  expect(html).not.toMatch(/<button[^>]*aria-label="Количество повторов"/);
});
```

2. Добавить границы:

```ts
it("keeps apply enabled for count 99", () => {
  const html = render(
    buildRepeat({ end: { type: "after_count", count: 99 } }),
  );

  expect(isApplyDisabled(html)).toBe(false);
});

it("disables apply for count 100", () => {
  const html = render(
    buildRepeat({ end: { type: "after_count", count: 100 } }),
  );

  expect(html).toContain("Укажите количество от 1 до 99");
  expect(isApplyDisabled(html)).toBe(true);
});
```

3. Проверить стиль поля:

```ts
it("styles the count input like the interval input", () => {
  const html = render(
    buildRepeat({ end: { type: "after_count", count: 10 } }),
  );

  expect(html).toContain("w-[114px]");
  expect(html).toContain("bg-app-track");
  expect(html).toContain("text-app-accent");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/schedule/repeat-settings-step.test.ts`
Expected: FAIL — количество всё ещё `SelectField`, в разметке
«10 Повторов».

- [ ] **Step 3: Реализовать `NumberField`**

В `repeat-settings-step.tsx`:

1. Добавить локальный компонент:

```tsx
interface NumberFieldProps {
  label: string;
  value: number;
  onChange: (raw: string) => void;
}

function NumberField({ label, value, onChange }: NumberFieldProps): ReactElement {
  return (
    <input
      aria-label={label}
      className="h-12 w-[114px] shrink-0 rounded-[15px] bg-app-track p-0 text-center text-[17px] font-semibold text-app-accent outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent/45"
      inputMode="numeric"
      onChange={(event) => onChange(event.target.value)}
      type="text"
      value={value > 0 ? String(value) : ""}
    />
  );
}
```

2. Заменить поле интервала и поле количества на `NumberField`.
3. `handleCountChange(raw: string)`:

```ts
function handleCountChange(raw: string) {
  onChange({
    ...repeat,
    end: { type: "after_count", count: parseDigits(raw) },
  });
}
```

4. Удалить `COUNT_OPTIONS`, `countLabel` и неиспользуемый импорт
   `pluralizeRu`. `SelectField` оставить для периода.
5. Значение количества:

```ts
const count = repeat.end.type === "after_count" ? repeat.end.count : 10;
```

- [ ] **Step 4: Запустить тесты**

Run: `npx vitest run app/components/tasks/schedule/repeat-settings-step.test.ts`
Expected: PASS.

---

### Task 5: Плавное раскрытие календарей и секций

**Files:**
- Modify: `app/components/tasks/schedule/schedule-step.tsx`
- Modify: `app/components/tasks/schedule/repeat-settings-step.tsx`
- Test: `app/components/tasks/schedule/schedule-step.test.ts`
- Test: `app/components/tasks/schedule/repeat-settings-step.test.ts`

**Interfaces:**
- Consumes: `Collapsible` из `~/components/ui/collapsible`.

- [ ] **Step 1: Добавить падающие проверки**

В `schedule-step.test.ts`:

```ts
it("wraps the due calendar in a collapsible block", () => {
  const html = render({ allDay: true });

  expect(html).toContain("Ноябрь 2026");
  expect(html).toContain("overflow-hidden");
});
```

В `repeat-settings-step.test.ts`:

```ts
it("wraps the until calendar in a collapsible block", () => {
  const html = render(
    buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
  );

  expect(html).toContain("Ноябрь 2026");
  expect(html).toContain("overflow-hidden");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/schedule/schedule-step.test.ts app/components/tasks/schedule/repeat-settings-step.test.ts`
Expected: FAIL — календарь рендерится условно, без `Collapsible`.

- [ ] **Step 3: Обернуть блоки в `Collapsible`**

В `schedule-step.tsx`:

- календарь срока:
  ```tsx
  <Collapsible open={isCalendarOpen}>
    <div className="pt-[15px]">
      <Calendar ... />
    </div>
    <Collapsible open={!value.allDay}>
      <div className="mt-[15px] flex min-h-11 items-center justify-between gap-[15px] border-t border-app-stroke pt-[17px]">
        ...
      </div>
    </Collapsible>
  </Collapsible>
  ```
- раскрытая часть дедлайна:
  ```tsx
  <Collapsible open={value.deadlineEnabled}>
    <button ... строку даты дедлайна />
    <Collapsible open={isDeadlineCalendarOpen}>
      <div className="pt-[15px]"><Calendar ... /></div>
    </Collapsible>
    <Collapsible open={!value.allDay}>
      <div className="mt-[10px] flex min-h-11 ...">...</div>
    </Collapsible>
  </Collapsible>
  ```
- `Collapsible` импортировать из `~/components/ui/collapsible`.

В `repeat-settings-step.tsx`:

```tsx
<Collapsible open={isUntilOpen}>
  <div className="pt-[10px]">
    <Calendar ... />
  </div>
</Collapsible>
```

- [ ] **Step 4: Запустить тесты**

Run: `npx vitest run app/components/tasks/schedule/schedule-step.test.ts app/components/tasks/schedule/repeat-settings-step.test.ts`
Expected: PASS.

---

### Task 6: Анимация смены месяца в календаре

**Files:**
- Modify: `app/components/tasks/quick-add/calendar.tsx`
- Test: `app/components/tasks/quick-add/calendar.test.ts`

**Interfaces:**
- Consumes: `AnimatePresence`, `motion`, `useReducedMotion` из
  `motion/react`.

- [ ] **Step 1: Добавить регрессионную проверку**

В `calendar.test.ts`:

```ts
it("renders a single month grid inside an overflow-hidden wrapper", () => {
  const html = renderToStaticMarkup(
    createElement(Calendar, {
      value: "2026-11-11",
      today: "2026-11-05",
      onSelect: () => {},
    }),
  );

  expect(html.match(/role="gridcell"/g)).toHaveLength(42);
  expect(html.match(/role="grid"/g)).toHaveLength(1);
  expect(html).toContain("overflow-hidden");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/quick-add/calendar.test.ts`
Expected: FAIL — у обёртки сетки нет `overflow-hidden`.

- [ ] **Step 3: Реализовать анимацию**

В `calendar.tsx`:

1. Добавить `direction` (`1 | -1`) и `useReducedMotion()`.
2. При изменении `value` сравнивать месяцы и обновлять `direction`,
   только если месяц действительно меняется.
3. В обработчиках навигации:

```ts
function goToMonth(delta: 1 | -1) {
  setDirection(delta);
  setView((current) => shiftMonth(current, delta));
}
```

4. При выборе дня из соседнего месяца:

```ts
const next = toMonth(cell.date);
setDirection(compareMonths(next, view) > 0 ? 1 : -1);
setView(next);
```

5. Обернуть сетку:

```tsx
<div className="relative mt-4 overflow-hidden">
  <AnimatePresence custom={direction} initial={false} mode="wait">
    <motion.div
      animate="center"
      custom={direction}
      exit="exit"
      initial="enter"
      key={`${view.year}-${view.month}`}
      transition={{
        duration: shouldReduceMotion ? 0 : 0.18,
        ease: "easeOut",
      }}
      variants={{
        enter: (dir: number) => ({
          opacity: 0,
          x: shouldReduceMotion ? 0 : dir * 24,
        }),
        center: { opacity: 1, x: 0 },
        exit: (dir: number) => ({
          opacity: 0,
          x: shouldReduceMotion ? 0 : dir * -24,
        }),
      }}
    >
      <div aria-label={title} role="grid">
        ...
      </div>
    </motion.div>
  </AnimatePresence>
</div>
```

6. Сохранить `role`, `aria-label`, `aria-selected`, `aria-current` и
   `disabled` у ячеек и кнопок навигации.

- [ ] **Step 4: Запустить тесты**

Run: `npx vitest run app/components/tasks/quick-add/calendar.test.ts`
Expected: PASS.

---

### Task 7: Документация, SSR и финальная проверка

**Files:**
- Modify: `docs/agents/features/task-scheduling.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`
- Modify: `AGENTS.md` (только если в быстрой карте нужно упомянуть
  `app/lib/ui/popover-position.ts`)

**Interfaces:**
- Документы фиксируют: портал меню, стек шевронов, синий
  «Настроить…», разделители, числовой инпут количества, анимации
  календаря и reduced motion.
- Consumes: Task 1–6.

- [ ] **Step 1: Обновить документацию**

- `docs/agents/features/task-scheduling.md`:
  - строка повтора — `chevron-up-down.svg` `15×15`, шевроны друг под
    другом;
  - меню повтора — портал поверх контента, не сдвигает секции и футер,
    закрывается по Escape/внешнему клику/скроллу, фокус возвращается;
  - «Настроить…» — `app-accent`; разделитель под каждым пресетом;
  - «После» — числовой инпут `1..99`, а не селект;
  - календари раскрываются через `Collapsible`, смена месяца — через
    `AnimatePresence`; reduced motion.
- `docs/agents/ui.md`:
  - размеры и стили числового поля количества;
  - правила анимаций меню/календаря и `prefers-reduced-motion`;
  - поповер меню: ширина строки, flip, `z-[60]`.
- `docs/agents/qa.md`:
  - проверить шевроны, синий «Настроить…», разделитель под «Каждый
    год»;
  - открыть меню и убедиться, что дедлайн/селектор/футер не сдвигаются;
  - закрыть меню кликом вне, Escape, скроллом и повторным нажатием;
  - ввести `10`, `99`, `0`, `100`, пустое значение;
  - проверить раскрытие календарей и смену месяца, reduced motion;
  - ширины `320/412/448px`, safe-area, клавиатура.

- [ ] **Step 2: Прогнать тесты**

Run: `npm test`
Expected: PASS.

- [ ] **Step 3: Прогнать typecheck**

Run: `npm run typecheck`
Expected: PASS.

- [ ] **Step 4: Собрать проект**

Run: `npm run build`
Expected: PASS.

- [ ] **Step 5: Проверить SSR**

Run: `npm run build && npm start`
Then:
```bash
curl -s http://localhost:3000/tasks | rg "role=\"listbox\"|chevron-up-down|Настроить"
```
Expected: портала меню повтора и пункта «Настроить…» в SSR-разметке
нет; страница отдаёт скелетон/оболочку без ошибок.

- [ ] **Step 6: Ручные проверки**

Пройти чеклист из `docs/agents/qa.md` в Telegram: ширины
`320/412/448px`, safe-area, клавиатура, тёмная тема, reduced motion.

---

## Self-Review

**Spec coverage:**

| Spec | Tasks |
| --- | --- |
| FR-1 шевроны строки повтора | 2 |
| FR-2 меню как оверлей | 1, 3 |
| FR-3 визуальные исправления меню | 2 |
| FR-4 числовой инпут количества | 4 |
| FR-5 раскрытие календарей | 5 |
| FR-6 анимация смены месяца | 6 |
| FR-7 доступность/SSR/ограничения | 3, 5, 6, 7 |
| Визуальная спецификация | 2, 3, 4, 5, 6 |
| НФТ | Global Constraints, 7 |

**Type consistency:** `PopoverAnchorRect`, `PopoverViewport`,
`PopoverPositionOptions`, `PopoverPosition`, `RepeatMenuContentProps`,
`RepeatMenuProps`, `NumberField` определены один раз и используются в
последующих задачах под теми же именами. `RepeatMenuContent` не получает
`open`/`anchorRef`; `RepeatMenu` не рендерит содержимое на сервере.

**Review Focus tests:**

- Позиционирование и flip/clamp — Task 1.
- Классы меню и разделители — Task 2.
- Портал, SSR, фокус и закрытие — Task 3.
- Границы `0/99/100` — Task 4.
- Раскрытие календарей — Task 5.
- Один grid и `overflow-hidden` — Task 6.
- SSR-проверка и ручные проверки — Task 7.

**Proportion:** план фиксирует файлы, интерфейсы, точные проверки и
ключевые фрагменты разметки; тела портала, фокуса и анимаций оставлены
исполнителю в рамках описанных контрактов. API и бизнес-логика не
затрагиваются.
