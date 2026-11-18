# Projects Figma Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести вёрстку экранов проектов к семи тёмным Figma-фреймам, не меняя данные, маршруты, тексты и нижнюю навигацию.

**Architecture:** Правим только Tailwind-классы и разметку в существующих компонентах проектов. Карточки, статистика, архивная строка, пустое состояние, меню, модалка и форма обновляются на месте; общие примитивы вне проектов не меняются. Скелетоны повторяют новую геометрию, тесты проверяют классы через `renderToStaticMarkup`.

**Tech Stack:** React 19, TypeScript strict, Tailwind CSS 4, React Router 8, Motion (`motion/react`), Vitest (`renderToStaticMarkup`).

**Spec:** `docs/superpowers/specs/2026-11-18-projects-figma-layout-design.md`

## Global Constraints

- Не менять API, React Query-ключи, Zustand, маршруты, haptics, оптимистичные мутации и логику выбора.
- Нижняя навигация (`BottomNavigationDock`) не меняется, продуктовые тексты не меняются.
- `FloatingActionButton` и `CreateProjectFab` не трогать: позиция FAB общая для других экранов.
- Только Tailwind CSS 4 и токены `app-*`; без `dark:` и хардкода цветов.
- Новых зависимостей нет. Для меню использовать уже подключённый `motion/react`.
- Тесты — Vitest, компоненты через `renderToStaticMarkup`; поведенческие тесты не переписывать.
- Не коммитить: пользователь не просил.
- Финальная проверка: `npm test`, `npm run typecheck`, `npm run build`.

## Review Focus

- Длинное название и подпись проекта на 320px: обе строки усекаются, карточка остаётся `165px`, кнопка «⋯» видима. Пин: `h-[165px]`, `truncate`, `min-w-0` в Task 1.
- 22 иконки при ширине контента 380px (viewport 412px): сетка даёт 3 ряда, карточка растёт по контенту, скелетон не фиксирует высоту. Пин: `minmax(35px,1fr)`, 22 skeleton-ячейки в Tasks 6–7.
- Сетки цветов/иконок на 320px: колонок меньше, горизонтального скролла нет. Пин: `minmax(...)` в Task 6.
- Меню у нижнего/правого края: анимация не должна менять измеренную позицию (только `opacity`/`y`, без `scale`); существующий `project-menu-position.test.ts` и ручная проверка.
- Длинное имя проекта в модалке удаления на 320px: заголовок переносится, не выходит за карточку. Пин: `break-words` в Task 4.

---

### Task 1: Карточка проекта

**Files:**
- Modify: `app/components/tasks/projects/project-card.tsx`
- Test: `app/components/tasks/projects/project-card.test.ts`

**Interfaces:**
- Consumes: существующий `ProjectCardProps`.
- Produces: тот же интерфейс и поведение; меняются только классы.

- [ ] **Step 1: Дополнить тест геометрией карточки**

В первый тест `project-card.test.ts` добавить:

```ts
expect(html).toContain("h-[165px]");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("size-[25px]");
expect(html).toContain("text-[16px]");
expect(html).toContain("leading-[19px]");
expect(html).toContain("text-[13px]");
expect(html).toContain("h-[5px]");
expect(html).toContain("gap-[7px]");
expect(html).toContain("text-[12px]");
expect(html).toContain("min-w-0 truncate");
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run:

```bash
npx vitest run app/components/tasks/projects/project-card.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить классы**

`project-card.tsx`:

- контейнер: `h-[165px]` вместо `min-h-[165px]`, `rounded-[28px]` вместо `rounded-[20px]`;
- иконка проекта: `size-[25px]` вместо `size-[26px]`;
- название: `text-[16px] leading-[19px]` вместо `text-[15px] leading-[18px]`;
- подпись: `text-[13px]` вместо `text-[12px]`;
- блок прогресса: `gap-[7px]` вместо `gap-[3px]`, трек `h-[5px]` вместо `h-1`;
- подпись прогресса: `text-[12px]` вместо `text-[10px]`.

Сетку `grid grid-cols-2 gap-x-[10px] gap-y-2` в `projects-view.tsx` и
`archive-projects-view.tsx` не трогать: она уже совпадает с макетом.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run:

```bash
npx vitest run app/components/tasks/projects/project-card.test.ts
```

Expected: PASS.

---

### Task 2: Статистика, архивная строка, заголовок и пустая карточка

**Files:**
- Modify: `app/components/tasks/projects/project-stats-card.tsx`
- Modify: `app/components/tasks/projects/archive-projects-row.tsx`
- Modify: `app/components/tasks/projects/projects-section-header.tsx`
- Modify: `app/components/tasks/projects/empty-projects-card.tsx`
- Modify: `app/components/tasks/projects/archive-projects-view.tsx`
- Test: `app/components/tasks/projects/project-stats-card.test.ts`
- Test: `app/components/tasks/projects/archive-projects-row.test.ts`
- Test: `app/components/tasks/projects/projects-section-header.test.ts`
- Test: `app/components/tasks/projects/empty-projects-card.test.ts`
- Test: `app/components/tasks/projects/archive-projects-view.test.ts`

**Interfaces:**
- Consumes: существующие пропсы без изменений.
- Produces: те же интерфейсы; меняются только классы.

- [ ] **Step 1: Дополнить тесты**

`project-stats-card.test.ts`:

```ts
expect(html).toContain("rounded-[28px]");
expect(html).toContain("text-[13px]");
```

`archive-projects-row.test.ts`:

```ts
expect(html).toContain("rounded-[25px]");
expect(html).toContain("text-[16px]");
expect(html).toContain("leading-[21px]");
expect(html).toContain("size-[18px]");
expect(html).toContain("transition-opacity active:opacity-70");
```

`projects-section-header.test.ts`:

```ts
expect(html).toContain("text-[16px]");
expect(html).toContain("leading-[19px]");
```

`empty-projects-card.test.ts`:

```ts
expect(html).toContain("h-[150px]");
expect(html).toContain("rounded-[28px]");
expect(html).toContain("text-[16px]");
expect(html).toContain("flex-1");
```

`archive-projects-view.test.ts` — в тест с архивными карточками добавить:

```ts
expect(html).toMatch(/<section[^>]*class="[^"]*pt-\[15px\][^"]*"/);
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run:

```bash
npx vitest run app/components/tasks/projects/project-stats-card.test.ts app/components/tasks/projects/archive-projects-row.test.ts app/components/tasks/projects/projects-section-header.test.ts app/components/tasks/projects/empty-projects-card.test.ts app/components/tasks/projects/archive-projects-view.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить классы**

- `ProjectStatsCard`: контейнер `rounded-[28px]`; обе подписи `text-[13px]`.
- `ArchiveProjectsRow`: `rounded-[25px]`, `transition-opacity active:opacity-70`; заголовок `text-[16px] leading-[21px]`; шеврон `size-[18px]`.
- `ProjectsSectionHeader`: заголовок `text-[16px] leading-[19px]`.
- `EmptyProjectsCard`: контейнер `flex h-[150px] rounded-[28px] bg-app-card p-[15px]`; внутренний блок `flex flex-1 flex-col ...`; текст `text-[16px]`.
- `ArchiveProjectsView`: у `<section>` заменить `pt-4` на `pt-[15px]`; сетку карточек и `gap-x-[10px] gap-y-2` не трогать.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run:

```bash
npx vitest run app/components/tasks/projects/project-stats-card.test.ts app/components/tasks/projects/archive-projects-row.test.ts app/components/tasks/projects/projects-section-header.test.ts app/components/tasks/projects/empty-projects-card.test.ts app/components/tasks/projects/archive-projects-view.test.ts
```

Expected: PASS.

---

### Task 3: Стеклянное меню с появлением

**Files:**
- Modify: `app/components/tasks/projects/project-actions-menu.tsx`
- Test: `app/components/tasks/projects/project-actions-menu.test.ts`

**Interfaces:**
- Consumes: существующий `ProjectActionsMenuProps`, `getProjectMenuPosition`.
- Produces: тот же интерфейс; контейнер становится `motion.div`, позиционирование и фокус не меняются.

- [ ] **Step 1: Дополнить тест**

В тест с `mode: "active"` добавить:

```ts
expect(html).toContain("bg-app-card/60");
expect(html).toContain("border-app-stroke/50");
expect(html).toContain("backdrop-blur-[48px]");
expect(html).toContain("rounded-[25px]");
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run:

```bash
npx vitest run app/components/tasks/projects/project-actions-menu.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Добавить motion и стеклянные классы**

В `project-actions-menu.tsx` импортировать:

```ts
import { motion, useReducedMotion } from "motion/react";
```

Внутри компонента:

```ts
const reduceMotion = useReducedMotion();
```

Заменить внешний `<div role="menu">` на:

```tsx
<motion.div
  animate={{ opacity: 1, y: 0 }}
  aria-label="Действия с проектом"
  className="fixed z-50 flex w-[177px] flex-col gap-[12px] rounded-[25px] border border-app-stroke/50 bg-app-card/60 p-[15px] backdrop-blur-[48px]"
  initial={reduceMotion ? false : { opacity: 0, y: -4 }}
  ref={menuRef}
  role="menu"
  style={position ?? { visibility: "hidden" }}
  transition={{ duration: reduceMotion ? 0 : 0.15, ease: "easeOut" }}
>
```

Анимация только `opacity`/`y`, без `scale`, чтобы `getBoundingClientRect()` не менял вычисленную позицию меню.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run:

```bash
npx vitest run app/components/tasks/projects/project-actions-menu.test.ts
```

Expected: PASS.

---

### Task 4: Модалка удаления

**Files:**
- Modify: `app/components/tasks/projects/delete-project-modal.tsx`
- Test: `app/components/tasks/projects/delete-project-modal.test.ts`

**Interfaces:**
- Consumes: существующий `DeleteProjectModalProps`, `Modal`.
- Produces: тот же интерфейс; меняются типографика и внутренние отступы.

- [ ] **Step 1: Дополнить тест**

В первый тест добавить:

```ts
expect(html).toContain("pt-[22px]");
expect(html).toContain("pb-[16px]");
expect(html).toContain("mt-[3px]");
expect(html).toContain("break-words");
expect(html).toMatch(
  /<h2(?=[^>]*text-\[16px\])(?=[^>]*break-words)[^>]*id="delete-project-title"/,
);
expect(html).toMatch(
  /<button(?=[^>]*h-\[56px\])(?=[^>]*pb-\[7px\])(?=[^>]*text-\[16px\])[^>]*>Удалить проект<\/button>/,
);
expect(html).toMatch(
  /<button(?=[^>]*text-\[16px\])[^>]*>Отмена<\/button>/,
);
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run:

```bash
npx vitest run app/components/tasks/projects/delete-project-modal.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить разметку**

- Блок заголовка: `border-b border-app-stroke px-[15px] pb-[16px] pt-[22px] text-center`.
- `h2`: `break-words text-[16px] leading-[1.3] text-app-text`.
- Описание: `mt-[3px] text-[13px] leading-[1.4] text-app-text-secondary`.
- Кнопка удаления: `flex h-[56px] w-full items-center justify-center pb-[7px] text-[16px] font-semibold leading-[19px] text-app-destructive ...` (остальные focus/active/disabled-классы сохранить).
- Кнопка «Отмена»: `text-[16px]` вместо `text-[15px]`; `h-[50px]` и `rounded-[25px]` сохранить.

Итоговая высота карточки — `80px` шапка + `56px` кнопка = `136px`, как во фрейме; текст действия на 15px ниже разделителя и 22px выше низа карточки.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run:

```bash
npx vitest run app/components/tasks/projects/delete-project-modal.test.ts
```

Expected: PASS.

---

### Task 5: Форма проекта и локальная CTA

**Files:**
- Modify: `app/components/tasks/projects/project-create-form.tsx`
- Test: `app/components/tasks/projects/project-create-form.test.ts`

**Interfaces:**
- Consumes: существующий `ProjectCreateFormProps`, `ProjectColorGrid`, `ProjectIconGrid`.
- Produces: тот же интерфейс; `BottomSheetPrimaryAction` больше не используется, CTA рендерится локально.

- [ ] **Step 1: Дополнить тест**

В первый тест добавить:

```ts
expect(html).toContain(
  "flex shrink-0 flex-col items-center gap-[15px] rounded-[28px] bg-app-card px-[15px] py-3",
);
expect(html).toContain("h-[50px] w-full rounded-[20px]");
expect(html).toContain("h-[100px] w-full resize-none rounded-[20px]");
expect(html.match(/pt-\[15px\]/g)).toHaveLength(3);
expect(html).toMatch(
  /<button(?=[^>]*type="submit")(?=[^>]*rounded-\[28px\])(?=[^>]*h-\[50px\])(?=[^>]*text-\[16px\])(?=[^>]*font-semibold)[^>]*>Создать<\/button>/,
);
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run:

```bash
npx vitest run app/components/tasks/projects/project-create-form.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить форму**

- `NAME_INPUT_CLASSES` и `DESCRIPTION_INPUT_CLASSES`: `rounded-[15px] → rounded-[20px]`.
- Карточка предпросмотра: `rounded-[20px] → rounded-[28px]`; остальные классы не трогать.
- Обернуть сетки в секции с верхним отступом:

```tsx
<div className="pt-[15px]">
  <ProjectColorGrid ... />
</div>
<div className="pt-[15px]">
  <ProjectIconGrid ... />
</div>
```

- Удалить импорт `BottomSheetPrimaryAction` из `~/components/ui/bottom-sheet`.
- Добавить константу:

```ts
const PRIMARY_ACTION_CLASSES =
  "flex h-[50px] w-full items-center justify-center rounded-[28px] bg-app-accent text-[16px] font-semibold text-white transition-opacity active:opacity-70 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";
```

- Заменить `<BottomSheetPrimaryAction>` на `<button className={PRIMARY_ACTION_CLASSES} ...>` с теми же `aria-busy`, `disabled`, `type="submit"` и текстом.

- [ ] **Step 4: Запустить тест и убедиться, что он проходит**

Run:

```bash
npx vitest run app/components/tasks/projects/project-create-form.test.ts
```

Expected: PASS.

---

### Task 6: Сетки цветов и иконок

**Files:**
- Modify: `app/components/tasks/projects/project-color-grid.tsx`
- Modify: `app/components/tasks/projects/project-icon-grid.tsx`
- Test: `app/components/tasks/projects/project-color-grid.test.ts`
- Test: `app/components/tasks/projects/project-icon-grid.test.ts`

**Interfaces:**
- Consumes: существующие пропсы без изменений.
- Produces: те же интерфейсы; контейнеры становятся `p-[15px]`/`rounded-[28px]`, сетки — адаптивные.

- [ ] **Step 1: Дополнить тесты**

`project-color-grid.test.ts` — заменить ожидание выбранного кольца и добавить геометрию:

```ts
expect(html).toContain("rounded-[28px]");
expect(html).toContain("p-[15px]");
expect(html).toContain("minmax(38px,1fr)");
expect(html).toContain("border-app-text");
expect(html).not.toContain("border-app-stroke");
```

`project-icon-grid.test.ts`:

```ts
expect(html).toContain("rounded-[28px]");
expect(html).toContain("p-[15px]");
expect(html).toContain("minmax(35px,1fr)");
expect(html).toContain("gap-[10px]");
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run:

```bash
npx vitest run app/components/tasks/projects/project-color-grid.test.ts app/components/tasks/projects/project-icon-grid.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить сетки**

`ProjectColorGrid`:

- контейнер: `rounded-[28px] bg-app-card p-[15px]`;
- список: `grid grid-cols-[repeat(auto-fit,minmax(38px,1fr))] gap-[5px]`;
- выбранная ячейка: `border-app-text` вместо `border-app-stroke`.

`ProjectIconGrid`:

- контейнер: `rounded-[28px] bg-app-card p-[15px]`;
- список: `grid grid-cols-[repeat(auto-fit,minmax(35px,1fr))] gap-[10px]`;
- ячейки `35px`, глиф `24px`, выбранная рамка `app-accent` не меняются.

Высота карточек не фиксируется: 22 иконки дают 3 ряда при ширине контента 380px (viewport 412px) и больше на узких экранах.

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run:

```bash
npx vitest run app/components/tasks/projects/project-color-grid.test.ts app/components/tasks/projects/project-icon-grid.test.ts
```

Expected: PASS.

---

### Task 7: Скелетоны

**Files:**
- Modify: `app/components/tasks/projects/projects-page-skeleton.tsx`
- Modify: `app/components/tasks/projects/archive-projects-skeleton.tsx`
- Modify: `app/components/tasks/projects/project-create-skeleton.tsx`
- Test: `app/components/tasks/projects/projects-skeleton.test.ts`
- Test: `app/components/tasks/projects/project-create-skeleton.test.ts`

**Interfaces:**
- Consumes: существующие `ProjectsPageSkeleton`, `ArchiveProjectsSkeleton`, `ProjectCreateSkeleton`.
- Produces: те же экспорты; геометрия скелетонов совпадает с новыми компонентами.

- [ ] **Step 1: Обновить тесты**

`projects-skeleton.test.ts`, блок `ProjectsPageSkeleton`:

```ts
expect(html).toContain("h-[50px] rounded-[28px]");
expect(html).toContain("h-[81px] w-full rounded-[28px]");
expect(html).toContain("h-[50px] w-full rounded-[25px]");
expect(html).toContain("h-[165px] rounded-[28px]");
expect(html).toContain("gap-x-[10px] gap-y-2");
expect(html.match(/h-\[50px\]/g)?.length).toBe(3);
expect(html.match(/h-\[165px\]/g)?.length).toBe(4);
```

`projects-skeleton.test.ts`, блок `ArchiveProjectsSkeleton`:

```ts
expect(html).toContain("h-[50px] rounded-[28px]");
expect(html).toContain("h-[81px] w-full rounded-[28px]");
expect(html).toContain("h-[165px] rounded-[28px]");
expect(html).toContain("gap-x-[10px] gap-y-2");
expect(html).toMatch(/<section[^>]*class="[^"]*pt-\[15px\][^"]*"/);
expect(html.match(/h-\[165px\]/g)?.length).toBe(4);
```

`project-create-skeleton.test.ts`:

```ts
expect(html).toContain("h-[279px] w-full rounded-[28px]");
expect(html).toContain("minmax(38px,1fr)");
expect(html).toContain("minmax(35px,1fr)");
expect(html.match(/size-10 rounded-full/g)?.length).toBe(10);
expect(html.match(/size-\[35px\] rounded-full/g)?.length).toBe(22);
expect(html).toContain("h-[50px] w-full rounded-[28px]");
expect(html.match(/pt-\[15px\]/g)?.length).toBe(4);
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run:

```bash
npx vitest run app/components/tasks/projects/projects-skeleton.test.ts app/components/tasks/projects/project-create-skeleton.test.ts
```

Expected: FAIL на новых классах.

- [ ] **Step 3: Обновить скелетоны**

Список и архив:

- сегменты: `h-[50px] rounded-[28px]`;
- статистика: `h-[81px] w-full rounded-[28px]`;
- строки `50px`: `rounded-[25px]`;
- карточки: `h-[165px] rounded-[28px]`, сетка `grid grid-cols-2 gap-x-[10px] gap-y-2`;
- секция архива: `pt-[15px]` (в списке остаётся `pt-4`).

`ProjectCreateSkeleton`:

```tsx
<div className="pb-[15px] pt-[15px]">
  <Skeleton className="h-[50px] rounded-[28px]" />
</div>
<Skeleton className="h-[279px] w-full rounded-[28px]" />
<div className="pt-[15px]">
  <div className="rounded-[28px] bg-app-card p-[15px]">
    <div className="grid grid-cols-[repeat(auto-fit,minmax(38px,1fr))] gap-[5px]">
      {Array.from({ length: 10 }, (_, index) => (
        <div className="flex justify-center" key={index}>
          <Skeleton className="size-10 rounded-full" />
        </div>
      ))}
    </div>
  </div>
</div>
<div className="pt-[15px]">
  <div className="rounded-[28px] bg-app-card p-[15px]">
    <div className="grid grid-cols-[repeat(auto-fit,minmax(35px,1fr))] gap-[10px]">
      {Array.from({ length: 22 }, (_, index) => (
        <div className="flex justify-center" key={index}>
          <Skeleton className="size-[35px] rounded-full" />
        </div>
      ))}
    </div>
  </div>
</div>
<div className="mt-auto pt-[15px]">
  <Skeleton className="h-[50px] w-full rounded-[28px]" />
</div>
```

- [ ] **Step 4: Запустить тесты и убедиться, что они проходят**

Run:

```bash
npx vitest run app/components/tasks/projects/projects-skeleton.test.ts app/components/tasks/projects/project-create-skeleton.test.ts
```

Expected: PASS.

---

### Task 8: Документация и финальная проверка

**Files:**
- Modify: `docs/agents/features/projects.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/superpowers/specs/2026-11-18-projects-figma-layout-design.md` (только если остались расхождения)

**Interfaces:**
- Consumes: результат Tasks 1–7.
- Produces: актуальное описание геометрии для следующих агентов.

- [ ] **Step 1: Обновить `docs/agents/features/projects.md`**

Заменить устаревшие размеры (и синхронизировать проектные разделы
`docs/agents/ui.md`/`docs/agents/qa.md`):

- сетка списка — `gap-x-[10px] gap-y-2`; карточка — `h-[165px] rounded-[28px]`;
- иконка проекта — `25×25`; название — `16px` SemiBold; подпись — `13px`;
- трек прогресса — `h-[5px]`, подпись — `12px`;
- статистика — `rounded-[28px]`, подписи `13px`;
- архивная строка — `rounded-[25px]`, заголовок `16px`, шеврон `18×18`;
- заголовок секции — `16px`; пустая карточка — `h-[150px] rounded-[28px]`, текст `16px`;
- меню — `bg-app-card/60`, `border-app-stroke/50`, `backdrop-blur-[48px]`, появление `opacity`/`y` 150ms с reduced-motion;
- модалка — заголовок `16px`, описание `13px`, кнопки `16px`, шапка `pt-[22px] pb-[16px]`;
- форма — поля `rounded-[20px]`, карточки цветов/иконок `rounded-[28px] p-[15px]`, сетки `minmax(38px,1fr)`/`minmax(35px,1fr)`, CTA `rounded-[28px]`.

- [ ] **Step 2: Сверить design doc**

Проверить, что высоты скелетонов и адаптивные сетки в
`docs/superpowers/specs/2026-11-18-projects-figma-layout-design.md`
совпадают с реализацией (22 иконки — без фиксированной высоты).

- [ ] **Step 3: Прогнать полный набор проверок**

Run:

```bash
npm test
npm run typecheck
npm run build
```

Expected: все команды завершаются с кодом 0.

- [ ] **Step 4: Проверить SSR и вручную**

Запустить `npm run dev` и проверить SSR для списка и формы:

```bash
curl -s http://localhost:3000/tasks/projects | head
curl -s http://localhost:3000/tasks/projects/new | head
```

Ожидаемо: SSR отдаёт разметку без ошибок; для `/tasks/projects/new` —
скелетон и публичный `meta`, без значений формы.

Ручной чек-лист:
- `/tasks/projects` с 1, 4 и 5+ проектами, включая пустое состояние;
- `/tasks/projects/archive` с проектами и пустой;
- меню у нижнего и правого края, клавиатура, Escape, reduced motion;
- модалка удаления с длинным названием на 320px;
- `/tasks/projects/new` и `/tasks/projects/:id/edit`: 320px, 412px (контент 380px), светлая/тёмная тема, 22 иконки и 10 цветов;
- нижняя навигация и тексты не изменились.
