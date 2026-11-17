# Редизайн формы быстрого создания задачи — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести inline-композер быстрого создания задачи на главной к фреймам Figma `3425602e…` / `3607bc26…`, не меняя бизнес-логику.

**Architecture:** `QuickAddForm` становится одной карточкой (название, чипы, нижняя строка). `QuickAddChips` получает локальную компактную плашку и `flex-wrap` вместо horizontal scroll. Кнопка отправки — круглая `motion.button` со spring-нажатием и спиннером. Новый токен `app-stroke-active` (`#31373F`) подсвечивает карточку при фокусе в textarea.

**Tech Stack:** React 19, TypeScript strict, Tailwind CSS 4, `motion/react`, Vitest (`renderToStaticMarkup`).

**Spec:** `docs/superpowers/specs/2026-11-17-quick-add-form-redesign-design.md`

## Global Constraints

- Логика не меняется: `QuickAddComposer`, Zustand-стор, `QuickTaskDraft`, `POST /tasks`, шторки шагов, refs и возврат фокуса остаются.
- Только Tailwind CSS 4 и `app-*` токены; `#31373F` живёт в `app.css`, не в JSX.
- Новых зависимостей нет.
- SSR сохраняется; тесты — Vitest в среде node, без jsdom и Testing Library.
- Проверки после каждой задачи: `npm test`, в конце — `npm run typecheck` и `npm run build`.
- Не коммитить: пользователь не просил.

## Review Focus

- **Длинное имя проекта/метки на 320px** — чип не вылезает за карточку, текст обрезается, остальные чипы переносятся. Тест в Task 2.
- **Фокус в textarea** — карточка получает бордер `app-stroke-active`, но фокус на кнопках/чипах не подсвечивает карточку. Тест в Task 1.
- **Рост названия на 4 строки** — карточка растёт, дальше включается внутренний скролл, нижняя строка не перекрывается. Тест в Task 1.
- **Повторное нажатие submit** — пока идёт сохранение, кнопка disabled, `aria-busy`, виден спиннер; второй `POST` не уходит. Тест в Task 3.
- **Reduced motion** — spring-нажатие отключается `MotionConfig reducedMotion="user"`, но спиннер остаётся индикатором сохранения. Ручная проверка (SSR не покрывает motion).

---

### Task 1: Карточка формы, активный бордер и нижняя строка

**Files:**
- Modify: `app/app.css`
- Modify: `app/components/tasks/quick-add/quick-add-form.tsx`
- Modify: `app/components/tasks/quick-add/quick-add-composer.tsx` (текст заголовка)
- Test: `app/components/tasks/quick-add/quick-add-form.test.ts`

**Interfaces:**
- Consumes: существующие `QuickAddChips`, `MicIcon`, `isQuickTaskSubmittable`, `QuickTaskDraft`, `UseFormReturn`.
- Produces: карточка `div` с классами `rounded-[28px] border border-app-stroke bg-app-card p-[15px] gap-[15px]` и `has-[textarea:focus]:border-app-stroke-active`; textarea с `field-sizing-content max-h-[84px] overflow-y-auto`; нижняя строка со счётчиком, mic `35×35` и submit `35×35` с `arrow_up.svg`.

- [ ] **Step 1: Добавить токен активного бордера**

В `app/app.css`:
- в `@theme inline` после `--color-app-stroke` добавить `--color-app-stroke-active: var(--app-stroke-active);`
- в `:root` и `:root[data-app-theme="dark"]` добавить `--app-stroke-active: #31373F;`

- [ ] **Step 2: Написать падающий тест на новую карточку**

Заменить первый тест в `quick-add-form.test.ts` на проверки:

```ts
it("renders the new card layout with counter, mic and icon submit", () => {
  const html = renderToStaticMarkup(createElement(Harness));

  expect(html).toContain('class="flex flex-col gap-[10px]"');
  expect(html).toContain("0/120");
  expect(html).toContain("Запись к стоматологу завтра в 10 утра");
  expect(html).toContain('aria-label="Название задачи"');
  expect(html).toContain('aria-label="Записать голосом"');
  expect(html).toContain('aria-label="Добавить задачу"');
  expect(html).toContain("rounded-[28px]");
  expect(html).toContain("border-app-stroke");
  expect(html).toContain("p-[15px]");
  expect(html).toContain("gap-[15px]");
  expect(html).toContain("has-[textarea:focus]:border-app-stroke-active");
  expect(html).toContain("field-sizing-content");
  expect(html).toContain("max-h-[84px]");
  expect(html).toContain("overflow-y-auto");
  expect(html).toContain("size-[35px]");
  expect(html).toContain("arrow_up.svg");
  expect(html).not.toContain("h-[104px]");
  expect(html).not.toContain(">Добавить задачу<");
});
```

- [ ] **Step 3: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/tasks/quick-add/quick-add-form.test.ts`
Expected: FAIL на `has-[textarea:focus]:border-app-stroke-active` / `arrow_up.svg`.

- [ ] **Step 4: Перестроить `QuickAddForm`**

- Импортировать `arrowUpIcon` из `~/assets/icons/arrow_up.svg?no-inline` и `AssetIcon`.
- Убрать `BottomSheetPrimaryAction`.
- Заменить верхний `div` на карточку:
  `className="flex flex-col gap-[15px] rounded-[28px] border border-app-stroke bg-app-card p-[15px] transition-colors has-[textarea:focus]:border-app-stroke-active"`
- Textarea: `rows={1}`, классы `block max-h-[84px] min-h-[21px] w-full resize-none overflow-y-auto bg-transparent text-[16px] leading-[1.3] text-app-text placeholder:text-app-input-hint focus-visible:outline-none field-sizing-content`; убрать `h-[104px]`, `pl/pr/pt/pb`.
- Нижняя строка:
  `div.flex.items-center.justify-between.gap-[10px]`,
  счётчик `span.self-end.text-[13px].leading-[1.4].text-app-text-secondary`,
  группа действий `div.flex.items-center.gap-[10px]`,
  mic `button.flex.size-[35px].shrink-0.items-center.justify-center.rounded-full.border.border-app-stroke.text-app-accent` с `<MicIcon className="size-[24px]" />`,
  submit `button.flex.size-[35px].shrink-0.items-center.justify-center.rounded-full.bg-app-accent.text-white.disabled:cursor-not-allowed.disabled:opacity-40` с `aria-label="Добавить задачу"`, `type="submit"`, `disabled={!canSubmit}` и `<AssetIcon className="size-[24px]" src={arrowUpIcon} />`.
- Ошибку оставить после карточки внутри `form`.
- В `quick-add-composer.tsx` заменить текст `Быстрое создание задачи` на `Создайте задачу`.

- [ ] **Step 5: Запустить тест и убедиться, что он проходит**

Run: `npm test -- app/components/tasks/quick-add/quick-add-form.test.ts`
Expected: PASS.

---

### Task 2: Компактные чипы с переносом и порядком из Figma

**Files:**
- Modify: `app/components/tasks/quick-add/quick-add-chips.tsx`
- Modify: `app/components/tasks/quick-add/quick-add-form.tsx` (убрать неиспользуемые props)
- Test: `app/components/tasks/quick-add/quick-add-chips.test.ts`

**Interfaces:**
- Consumes: `bell.svg?no-inline`, `flag.svg?no-inline`, `calendar.svg?no-inline`, `repeat.svg?no-inline`, `tag.svg`, `tag-plus.svg`, `NO_PROJECT_ICON`, `formatDueChip`, `formatAllDayChip`, `priorityShortLabel`.
- Produces: локальный `QuickAddChip` (`button`, высота `30px`, `rounded-[25px]`, `text-[13px]`, `max-w-full`, `truncate`) и контейнер `flex flex-wrap gap-[5px]`; порядок: срок → напоминание → приоритет → проект → метки.

- [ ] **Step 1: Написать падающие тесты**

В `quick-add-chips.test.ts`:
- заменить проверки порядка на:

```ts
const due = html.indexOf("Дата и время задачи");
const reminder = html.indexOf("Автонапоминания");
const priority = html.indexOf("Приоритет задачи");
const project = html.indexOf("Выбрать проект");
const labels = html.indexOf("Выбрать метки");
expect(due).toBeLessThan(reminder);
expect(reminder).toBeLessThan(priority);
expect(priority).toBeLessThan(project);
expect(project).toBeLessThan(labels);
```

- заменить тест про horizontal scroll на:

```ts
expect(html).toContain("flex flex-wrap");
expect(html).toContain("gap-[5px]");
expect(html).not.toContain("overflow-x-auto");
expect(html).not.toContain("touch-pan-x");
```

- добавить проверки:
  `h-[30px]`, `rounded-[25px]`, `bell.svg`, `flag.svg`, `size-[15px]`, `font-semibold`,
  `max-w-full`, отсутствие `border-app-accent` и `text-app-accent`.
- тест с длинным проектом:

```ts
const html = render({
  project: { ...projectFixture, name: "Очень длинное название проекта" },
});
expect(html).toContain("max-w-full");
expect(html).toContain("truncate");
```

- удалить из `render()` props `beforeDueEnabled`, `scheduledEnabled`, `remindersEnabled`; из `QuickAddChipsProps` они тоже удаляются.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/components/tasks/quick-add/quick-add-chips.test.ts`
Expected: FAIL на порядке, `flex-wrap`, `bell.svg`, `flag.svg`.

- [ ] **Step 3: Переписать `QuickAddChips`**

- Удалить импорт `OptionChip`, добавить `bell.svg`, `flag.svg`, `AssetIcon`, `cn`.
- Добавить локальный компонент:

```tsx
interface QuickAddChipProps {
  ariaLabel: string;
  icon?: ReactNode;
  endIcon?: ReactNode;
  iconGap?: "tight" | "default";
  label: string;
  onOpen: () => void;
  buttonRef?: Ref<HTMLButtonElement>;
  className?: string;
}
```

Классы: `inline-flex h-[30px] max-w-full shrink-0 items-center gap-[5px] whitespace-nowrap rounded-[25px] border border-app-stroke bg-app-card px-[10px] text-[13px] leading-[1.4] text-app-text-secondary transition-colors active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent`, при `tight` — `gap-[2px]`, текст — `<span className="min-w-0 truncate">{label}</span>`.

- Контейнер: `<div className="flex flex-wrap gap-[5px]">`.
- Порядок и содержимое:
  1. срок — calendar `18px`, label, repeat `15px` при `repeat !== null`;
  2. напоминание — bell `18px`, label «Напоминание»;
  3. приоритет — flag `18px`, `priorityShortLabel(priority)`, `className="font-semibold"`;
  4. проект — иконка проекта/`NO_PROJECT_ICON` `18px`, имя или «Без проекта»;
  5. метки — `tag.svg` цвета первой метки или `tagPlusIcon`, текст «Без метки»/имя.
- Убрать `active`-логику и props `remindersEnabled`, `beforeDueEnabled`, `scheduledEnabled`.
- В `QuickAddForm` убрать передачу этих props.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npm test -- app/components/tasks/quick-add/quick-add-chips.test.ts app/components/tasks/quick-add/quick-add-form.test.ts`
Expected: PASS.

---

### Task 3: Spring-нажатие, спиннер и haptic у submit

**Files:**
- Modify: `app/components/tasks/quick-add/quick-add-form.tsx`
- Modify: `app/components/tasks/quick-add/quick-add-composer.tsx`
- Test: `app/components/tasks/quick-add/quick-add-form.test.ts`

**Interfaces:**
- Consumes: `motion` из `motion/react`; `haptics.impact` из `useTelegram()` в композере.
- Produces: `motion.button` с `whileTap={{ scale: 0.9 }}` и spring-переходом; `aria-busy={isPending || undefined}`; спиннер `span.size-[18px].animate-spin.rounded-full.border-2.border-white/40.border-t-white`; light haptic при валидной отправке.

- [ ] **Step 1: Расширить `Harness` и написать падающий тест**

```ts
function Harness({ title = "", isPending = false }: { title?: string; isPending?: boolean }) {
  // ...
  return createElement(QuickAddForm, {
    // ...
    isPending,
  });
}

it("shows a spinner and aria-busy while saving", () => {
  const html = renderToStaticMarkup(
    createElement(Harness, { title: "Тест", isPending: true }),
  );

  expect(html).toContain('aria-busy="true"');
  expect(html).toContain("animate-spin");
  expect(html).not.toContain("arrow_up.svg");
});

it("keeps the arrow icon when not saving", () => {
  const html = renderToStaticMarkup(createElement(Harness, { title: "Тест" }));

  expect(html).not.toContain("animate-spin");
  expect(html).toContain("arrow_up.svg");
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/tasks/quick-add/quick-add-form.test.ts`
Expected: FAIL на `aria-busy` / `animate-spin`.

- [ ] **Step 3: Реализовать**

- Заменить `button` отправки на `motion.button` с `whileTap={{ scale: 0.9 }}` и `transition={{ type: "spring", stiffness: 600, damping: 25, mass: 0.5 }}`.
- `aria-busy={isPending || undefined}`, `aria-label={isPending ? "Добавляем задачу" : "Добавить задачу"}`.
- При `isPending` рендерить спиннер вместо `AssetIcon`; иначе — `arrow_up.svg`.
- В `quick-add-composer.tsx` в валидном callback `handleSubmit` после guard добавить `haptics.impact("light")`.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run: `npm test -- app/components/tasks/quick-add/quick-add-form.test.ts`
Expected: PASS.

---

### Task 4: Skeleton под новую форму

**Files:**
- Modify: `app/components/home/home-skeleton.tsx`
- Test: `app/components/home/home-skeleton.test.ts`

**Interfaces:**
- Consumes: `Skeleton`.
- Produces: карточка `flex flex-col gap-[15px] rounded-[28px] bg-app-card p-[15px]`, строка названия `h-[21px]`, чипы `flex flex-wrap gap-[5px]` с `h-[30px]` и `rounded-[25px]`, нижняя строка со счётчиком и двумя `size-[35px]`.

- [ ] **Step 1: Обновить тест**

В `home-skeleton.test.ts` заменить ожидания формы:
- `h-[104px]` → `h-[21px]`,
- добавить `flex-wrap`, `h-[30px]`, `size-[35px]`,
- убрать `h-[45px]` и `h-[50px]` (у FAQ/шапки остаётся `size-[45px]`).

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/home/home-skeleton.test.ts`
Expected: FAIL на `flex-wrap` / `h-[30px]`.

- [ ] **Step 3: Перестроить skeleton**

- Вместо блока `h-[104px]` + отдельного ряда чипов + строки кнопок — одна карточка:
  - `Skeleton h-[21px] w-3/4`,
  - `div.flex.flex-wrap.gap-[5px]` c пятью `Skeleton h-[30px] rounded-[25px]` (ширины ~140/125/55/90/120),
  - `div.flex.items-center.justify-between.gap-[10px]`: счётчик `h-[18px] w-[35px]` и группа `gap-[10px]` c двумя `Skeleton size-[35px] rounded-full`.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run: `npm test -- app/components/home/home-skeleton.test.ts`
Expected: PASS.

---

### Task 5: Синхронизировать документацию

**Files:**
- Modify: `docs/agents/features/quick-add.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/agents/features/swipe-back.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/specs/2026-11-17-home-dashboard-refresh/spec.md`

- [ ] **Step 1: `quick-add.md`**

Заменить описание композера:
- одна карточка `radius 28`, `p 15`, `gap 15`, активный бордер `#31373F` при фокусе textarea;
- порядок «срок → напоминание → приоритет → проект → метки», чипы `30px`, gap `5px`, `flex-wrap` без горизонтального скролла, иконки `18px`, повтор `15px`;
- счётчик `13px` слева, mic и submit по `35×35`, submit со стрелкой, spring-нажатием и спиннером/haptic.

- [ ] **Step 2: `qa.md`**

- В сводке главной: счётчик `13px`, чипы `30px` с переносом, новый порядок, круглая submit.
- В разделе «Быстрое создание»: счётчик в нижней строке карточки, активный бордер, перенос чипов, спиннер и haptic; убрать «счётчик внутри поля».
- Заменить «чип „Без проекта“ сразу после „Метки“» на «после приоритета».
- В разделе про горизонтальные скроллеры убрать чипы быстрого создания, оставить панель фильтров поиска.

- [ ] **Step 3: `swipe-back.md` и `ui.md`**

- В `swipe-back.md` убрать `overflow-x-auto` быстрого создания из примеров, оставить только фильтры поиска.
- В `ui.md`: убрать «быстрый ввод на главной» из примеров focus-ring (там теперь бордер) и добавить размер чипов быстрого создания `30px` / `radius 25px`.

- [ ] **Step 4: Спека главной**

В `docs/specs/2026-11-17-home-dashboard-refresh/spec.md` переписать 2.4:
- заголовок «Создайте задачу», карточка с активным бордером `#31373F`;
- textarea авто-высотой, счётчик `13px` слева;
- чипы `30px`, `flex-wrap`, порядок;
- submit/mic `35×35`, submit-стрелка, спиннер/haptic.
В 2.7 обновить skeleton под новую карточку.

- [ ] **Step 5: Финальные проверки**

Run: `npm test && npm run typecheck && npm run build`
Expected: все команды завершаются успешно.

---

## Self-Review

- Спека покрыта задачами 1–5: карточка и бордер (1), чипы и перенос (2), submit-анимация/спиннер/haptic (3), skeleton (4), документация (5).
- Все тесты используют существующий стиль `renderToStaticMarkup`; motion-поведение проверяется вручную, SSR проверяет разметку.
- Типы: `QuickAddChipsProps` теряет три поля, `quick-add-form.tsx` перестаёт их передавать; `QuickAddChipProps` локален.
- Коммиты не запланированы — пользователь не просил.
