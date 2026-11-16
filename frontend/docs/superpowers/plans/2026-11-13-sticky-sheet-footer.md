# Sticky Bottom Sheet Footer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Нижняя кнопка подтверждения в любой `BottomSheet` всегда видна у нижнего края панели, а контент прокручивается под ней.

**Architecture:** Новый `BottomSheetFooter` — sticky-слой внутри прокручиваемого тела шторки: `mt-auto` держит кнопку у низа при коротком контенте, `sticky bottom-0` закрепляет её при длинном. `BottomSheet` выставляет `--sheet-footer-offset` (клавиатурный inset для expanded-шторок), чтобы кнопка поднималась над клавиатурой вместе с `KeyboardSpacer`.

**Tech Stack:** React 19, TypeScript 5.9 strict, Tailwind CSS 4, Vitest + `renderToStaticMarkup`.

**Spec:** `docs/superpowers/specs/2026-11-13-sticky-sheet-footer-design.md`

## Global Constraints

- Только Tailwind CSS 4 и токены `app-*`; без хардкода цветов и без `dark:`.
- TypeScript strict: без `any`, типы через `import type`.
- Без новых зависимостей.
- Тесты — Vitest, SSR через `renderToStaticMarkup`; jsdom и Testing Library не использовать.
- Не менять логику шагов, состояние, тексты и размеры кнопок.
- Не коммитить без явной просьбы пользователя.

## Review Focus

- Кнопка должна оставаться внутри `<form>` и сохранять `type="submit"` — иначе отправка формы сломается.
- Длинный список должен прокручиваться так, чтобы последний элемент был виден над закреплённой кнопкой, а не прятался под ней.
- В expanded-шторке с открытой клавиатурой кнопка должна быть над клавиатурой и не прыгать относительно `KeyboardSpacer`.
- Отрицательные поля футера должны ровно компенсировать `p-[15px]` тела: без горизонтальных щелей и обрезки на скруглённых краях.
- Sticky работает только если ближайший скроллпорт — тело шторки; не добавлять `overflow-hidden` между футером и телом.

---

### Task 1: `BottomSheetFooter` и клавиатурный offset

**Files:**
- Modify: `app/components/ui/bottom-sheet.tsx`
- Test: `app/components/ui/bottom-sheet.test.ts`

**Interfaces:**
- Produces: `BottomSheetFooter({ children, className }: BottomSheetFooterProps): ReactElement`, где `BottomSheetFooterProps = { children: ReactNode; className?: string }`.
- Produces: тело `BottomSheet` содержит inline `--sheet-footer-offset` со значением `${expanded ? keyboard.keyboardInset : 0}px`.

- [ ] **Step 1: Обновить мок `useKeyboardViewport` в тесте на `keyboardInset: 300` и написать падающие тесты**

Добавить импорт `BottomSheetFooter` и тесты:

```ts
it("renders a sticky footer layer", () => {
  const html = renderToStaticMarkup(
    createElement(BottomSheetFooter, null, "Кнопка"),
  );

  expect(html).toContain("sticky");
  expect(html).toContain("z-10");
  expect(html).toContain("mt-auto");
  expect(html).toContain("-mx-[15px]");
  expect(html).not.toContain("-mb-[15px]");
  expect(html).toContain("bg-app-card");
  expect(html).toContain("pb-[15px]");
  expect(html).toContain("pt-[15px]");
  expect(html).not.toContain("bg-linear-to-t");
  expect(html).toContain("bottom:var(--sheet-footer-offset, 0px)");
  expect(html).toContain("Кнопка");
});

it("offsets the footer by the keyboard inset only when expanded", () => {
  expect(renderSheet(true)).toContain("--sheet-footer-offset:300px");
  expect(renderSheet(false)).toContain("--sheet-footer-offset:0px");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/components/ui/bottom-sheet.test.ts`
Expected: FAIL — `BottomSheetFooter` не экспортирован, переменной нет.

- [ ] **Step 3: Реализовать `BottomSheetFooter` и переменную в `bottom-sheet.tsx`**

Добавить экспорт:

```tsx
export interface BottomSheetFooterProps {
  children: ReactNode;
  className?: string;
}

export function BottomSheetFooter({
  children,
  className,
}: BottomSheetFooterProps): ReactElement {
  return (
    <div
      className={cn(
        "sticky z-10 mt-auto -mx-[15px] bg-app-card px-[15px] pb-[15px] pt-[15px]",
        className,
      )}
      style={{ bottom: "var(--sheet-footer-offset, 0px)" }}
    >
      {children}
    </div>
  );
}
```

На теле шторки (`div ref={bodyRef}`) задать переменную:

```tsx
style={
  {
    "--sheet-footer-offset": expanded
      ? `${keyboard.keyboardInset}px`
      : "0px",
  } as CSSProperties
}
```

Импортировать `CSSProperties` через `import type`.

Тела шторок с футером переводятся с `p-[15px]` на `px-[15px] pt-[15px]`
(нижний отступ даёт футер): `create-label-sheet.tsx`,
`quick-add-detail-sheet.tsx`, `task-due-sheet.tsx`,
`search-filters-sheet.tsx`.

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/components/ui/bottom-sheet.test.ts`
Expected: PASS.

---

### Task 2: Метки — форма создания и выбор цвета

**Files:**
- Modify: `app/components/tasks/labels/label-color-step.tsx`
- Modify: `app/components/tasks/labels/create-label-form.tsx`

**Interfaces:**
- Consumes: `BottomSheetFooter` из Task 1.

- [ ] **Step 1: Заменить обёртку кнопки в обоих файлах**

Импортировать `BottomSheetFooter` рядом с `BottomSheetPrimaryAction` и заменить:

```tsx
<div className="mt-auto pt-[15px]">
  <BottomSheetPrimaryAction ...>...</BottomSheetPrimaryAction>
</div>
```

на:

```tsx
<BottomSheetFooter>
  <BottomSheetPrimaryAction ...>...</BottomSheetPrimaryAction>
</BottomSheetFooter>
```

- [ ] **Step 2: Прогнать тесты компонентов**

Run: `npm test -- app/components/tasks/labels`
Expected: PASS.

---

### Task 3: Шаги быстрого создания

**Files:**
- Modify: `app/components/tasks/quick-add/labels-step.tsx`
- Modify: `app/components/tasks/quick-add/project-step.tsx`
- Modify: `app/components/tasks/quick-add/priority-step.tsx`
- Modify: `app/components/tasks/quick-add/due-step.tsx`
- Modify: `app/components/tasks/quick-add/reminders-step.tsx`

**Interfaces:**
- Consumes: `BottomSheetFooter` из Task 1.

- [ ] **Step 1: Заменить обёртки `mt-auto pt-[15px]` на `BottomSheetFooter`**

Тот же паттерн, что в Task 2; кнопки и их пропсы не менять.

- [ ] **Step 2: Прогнать тесты**

Run: `npm test -- app/components/tasks/quick-add`
Expected: PASS.

---

### Task 4: Шаги фильтров поиска

**Files:**
- Modify: `app/components/tasks/search/filters/all-filters-step.tsx`
- Modify: `app/components/tasks/search/filters/multi-select-filter-step.tsx`
- Modify: `app/components/tasks/search/filters/single-select-filter-step.tsx`
- Modify: `app/components/tasks/search/filters/project-filter-step.tsx`
- Modify: `app/components/tasks/search/filters/labels-filter-step.tsx`
- Modify: `app/components/tasks/search/filters/date-filter-step.tsx`

**Interfaces:**
- Consumes: `BottomSheetFooter` из Task 1.

- [ ] **Step 1: Заменить обёртки `mt-auto pt-[15px]` на `BottomSheetFooter`**

Внешний `footer` панели «Сбросить фильтры» не трогать.

- [ ] **Step 2: Прогнать тесты**

Run: `npm test -- app/components/tasks/search/filters`
Expected: PASS.

---

### Task 5: Документация

**Files:**
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/features/quick-add.md`
- Modify: `docs/agents/features/search.md`
- Modify: `docs/agents/features/task-labels.md`
- Modify: `docs/agents/features/task-detail.md`
- Modify: `docs/agents/telegram.md`
- Modify: `docs/agents/qa.md`

- [ ] **Step 1: Зафиксировать правило футера**

В `ui.md` добавить: кнопки подтверждения внутри шторок рендерятся через `BottomSheetFooter` — sticky у нижнего края, отступы `15px`, фон `app-card`, переменная `--sheet-footer-offset`.

- [ ] **Step 2: Исправить устаревшие описания**

В `quick-add.md` заменить «прижата к низу панели через `mt-auto`, а при длинном контенте находится в конце прокрутки» на «закреплена через `BottomSheetFooter` и видна при любой длине контента». В `search.md`, `task-labels.md`, `task-detail.md` — где описаны кнопки шагов, указать, что они закреплены. В `telegram.md` — кнопка поднимается над клавиатурой через `--sheet-footer-offset`.

- [ ] **Step 3: Дополнить ручные проверки**

В `qa.md` добавить проверки: длинный список цветов метки, длинные списки меток/проектов, фильтры и шторка срока — кнопка всегда видна; клавиатура не прячет её.

---

### Task 6: Финальная проверка

- [ ] **Step 1: Полный прогон**

Run: `npm test && npm run typecheck && npm run build`
Expected: всё PASS, сборка без ошибок.

- [ ] **Step 2: SSR-проверка**

Run: `npm run build && (npm start &) && sleep 2 && curl -s http://localhost:3000/tasks/42/edit | head -c 500`
Expected: скелетон и публичный `meta`, без полей и значений.
