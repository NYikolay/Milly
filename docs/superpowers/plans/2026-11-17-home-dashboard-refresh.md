# Home Dashboard Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести контент главного экрана `/` к фреймам Figma `3425602e…`, `3607bc26…` и `4534f629…`, не меняя логику и нижнее меню.

**Architecture:** Перекомпоновать существующие home-компоненты: шапка получает аватар и кнопку настроек, карточка прогресса — новое кольцо `DailyProgressRing`, секции используют обновлённые `SectionHeading`/радиусы. Данные, loader, React Query, Zustand и маршруты не меняются.

**Tech Stack:** React 19, React Router 8, TypeScript strict, Tailwind CSS 4, Vitest (`renderToStaticMarkup`).

**Spec:** `frontend/docs/specs/2026-11-17-home-dashboard-refresh/spec.md`

## Global Constraints

- Нижнее меню (`BottomNavigationDock`) не изменять.
- Логику, API, Zustand, маршруты и тексты ошибок не менять.
- Цвета — только через `app-*` токены; в тёмной теме `--app-accent: #387aff`.
- Контент: `px-4` (16px), вертикальный gap `8px`.
- Новые зависимости не добавлять.
- Тесты — Vitest, `renderToStaticMarkup`; jsdom/Testing Library не использовать.

## Review Focus

- Очень длинное имя пользователя: шапка не должна ломать кнопку настроек и горизонтальный скролл.
- `total = 0` и `completed > 0`: кольцо показывает точку, а не дугу.
- `total > 0`, `completed = 0`: нет accent-дуги.
- `completed > total` или отрицательный `completed`: кольцо и `aria-valuenow` нормализуются.
- `loading`/`error`: кольцо без accent-дуги и без ложного progressbar.

---

### Task 1: Токен accent и заголовки секций

**Files:**
- Modify: `frontend/app/app.css:126-165`
- Modify: `frontend/app/components/home/section-heading.tsx`
- Test: `frontend/app/components/home/section-heading.test.ts`

**Interfaces:**
- Produces: `SectionHeading({ children, id })` — `h2` `16px/600`, `leading 19px`, `px-[15px]`, `text-app-text-secondary`.

- [ ] **Step 1: Написать падающий тест** на классы `text-[16px]`, `font-semibold`, `leading-[19px]`.
- [ ] **Step 2: Запустить** `npm test -- section-heading` — тест падает.
- [ ] **Step 3: Обновить** `SectionHeading` и `--app-accent` в dark-теме на `#387aff`.
- [ ] **Step 4: Запустить тест** — PASS.

### Task 2: Кольцо прогресса

**Files:**
- Create: `frontend/app/components/home/daily-progress-ring.tsx`
- Create: `frontend/app/components/home/daily-progress-ring.test.ts`

**Interfaces:**
- Produces: `DailyProgressRing({ completed: number; total: number; showProgress?: boolean; className?: string })`.
- `showProgress !== false` → `role="progressbar"`, `aria-valuemin=0`,
  `aria-valuemax={total > 0 ? total : 1}`, `aria-valuenow={normalizeCompleted(total, completed)}`.
- `total === 0` → короткая accent-дуга (точка); `total > 0`, `completed === 0` → без дуги;
  `completed === total` → полная accent-окружность.
- `showProgress === false` → только трек и логотип, без role/дуги.

- [ ] **Step 1: Написать тесты** на progressbar/arc, пустую точку, ноль без дуги, полный круг, нормализацию, `showProgress=false`.
- [ ] **Step 2: Запустить** `npm test -- daily-progress-ring` — падает.
- [ ] **Step 3: Реализовать** SVG `40×40`, radius `18.75`, stroke `2.5`; дуга против часовой от 12 часов; логотип `Logo.svg` `18×18`.
- [ ] **Step 4: Запустить тест** — PASS.

### Task 3: Карточка прогресса

**Files:**
- Modify: `frontend/app/components/home/daily-progress-card.tsx`
- Modify: `frontend/app/components/home/daily-progress-card.test.ts`

**Interfaces:**
- Consumes: `DailyProgressRing`.
- Produces: `DailyProgressCard({ completed, total, status, onOpen })` без `photoUrl`; ссылка на `/tasks`.

- [ ] **Step 1: Обновить тесты**: нет аватара; title/subtitle 16/13; «Всё идёт по плану!»; «…на сегодня выполнено»; пустое состояние; loading/error.
- [ ] **Step 2: Запустить** — падает.
- [ ] **Step 3: Реализовать** карточку `min-h-[72px] rounded-[28px] p-[15px] gap-[10px]`, ring + текст + chevron `18`.
- [ ] **Step 4: Запустить** — PASS.

### Task 4: Шапка

**Files:**
- Modify: `frontend/app/components/home/home-header.tsx`
- Modify: `frontend/app/components/home/home-header.test.ts`

**Interfaces:**
- Produces: `HomeHeader({ greeting, photoUrl?, onSettings? })`.
- Аватар `45×45`, fallback логотип `24×24`, кнопка настроек `45×45`, `aria-label="Настройки"`.

- [ ] **Step 1: Написать тесты** на фото, fallback-логотип, greeting, кнопку настроек.
- [ ] **Step 2: Запустить** — падает.
- [ ] **Step 3: Реализовать** шапку `py-[15px]`, gap `5/15`, greeting `24/700 -0.8`.
- [ ] **Step 4: Запустить** — PASS.

### Task 5: Быстрое создание

**Files:**
- Modify: `frontend/app/components/tasks/quick-add/quick-add-form.tsx`
- Modify: `frontend/app/components/tasks/quick-add/quick-add-chips.tsx`
- Modify: `frontend/app/components/tasks/quick-add/quick-add-form.test.ts`
- Modify: `frontend/app/components/tasks/quick-add/quick-add-chips.test.ts`
- Modify: `frontend/app/components/ui/bottom-sheet.tsx:532-547`

**Interfaces:**
- `QuickAddChips` order: due → labels → priority → project → reminders; row gap `10px`.
- `QuickAddForm` card `rounded-[28px]`, без рамки; counter `16px`.
- `BottomSheetPrimaryAction` text `16px` (общий, соответствует Figma).

- [ ] **Step 1: Обновить тесты**: `gap-[10px]`, labels до priority, `rounded-[28px]`, counter `text-[16px]`.
- [ ] **Step 2: Запустить** — падает.
- [ ] **Step 3: Обновить** форму, порядок чипов, primary action.
- [ ] **Step 4: Запустить** — PASS.

### Task 6: FAQ

**Files:**
- Modify: `frontend/app/components/home/faq-section.tsx`
- Create: `frontend/app/components/home/faq-section.test.ts`

**Interfaces:**
- Карточка `rounded-[28px]`, title `text-[16px]`, chevron `18px`; структура строк сохраняется.

- [ ] **Step 1: Написать тест** на `rounded-[28px]`, `text-[16px]`, `size-[18px]`, тексты FAQ.
- [ ] **Step 2: Запустить** — падает.
- [ ] **Step 3: Обновить** стили FAQ.
- [ ] **Step 4: Запустить** — PASS.

### Task 7: Маршрут и skeleton

**Files:**
- Modify: `frontend/app/routes/home.tsx`
- Modify: `frontend/app/components/home/home-skeleton.tsx`
- Modify: `frontend/app/components/home/home-skeleton.test.ts`

**Interfaces:**
- `HomeHeader` получает `photoUrl` и `onSettings`;
  `DailyProgressCard` — без `photoUrl`.
- Контент `px-4`; skeleton повторяет новую структуру.

- [ ] **Step 1: Обновить тест skeleton** на `size-[45px]`, `size-[40px]`, `rounded-[28px]`, `gap-[10px]`, `h-[19px]`.
- [ ] **Step 2: Запустить** — падает.
- [ ] **Step 3: Обновить** route и skeleton.
- [ ] **Step 4: Запустить** — PASS.

### Task 8: Документация и полная проверка

**Files:**
- Modify: `frontend/docs/agents/ui.md:167`
- Modify: `frontend/docs/agents/qa.md` (новый раздел `/`)
- Modify: `frontend/docs/agents/features/quick-add.md` (порядок чипов/визуальные значения)
- Modify: `frontend/docs/specs/2026-11-02-home-dashboard/spec.md` (пометка об актуальном spec)

- [ ] **Step 1: Обновить docs.**
- [ ] **Step 2: `npm test`.**
- [ ] **Step 3: `npm run typecheck`.**
- [ ] **Step 4: `npm run build`.**
- [ ] **Step 5: SSR smoke** `PORT=3000 npm start` + `curl -s http://localhost:3000/` (только skeleton, без защищённых данных).
