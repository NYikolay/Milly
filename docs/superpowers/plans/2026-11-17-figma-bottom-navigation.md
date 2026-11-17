# Figma Bottom Navigation Implementation Plan

> **Status (2026-11-17):** classic-навбар удалён по решению пользователя;
> единственная реализация — `bottom-navigation.tsx`. Пункты про откат и
> `bottom-navigation-classic.tsx` ниже — исторические.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Сверстать нижний навбар Milly по фрейму Figma `148:27689` с возможностью вернуть текущую реализацию одним импортом.

**Architecture:** Текущая реализация переносится без изменения поведения в `bottom-navigation-classic.tsx`, новый навбар занимает `bottom-navigation.tsx`, а `BottomNavigationDock` импортирует новый компонент. Общий `TabId` выносится в `bottom-navigation-tabs.ts`, чтобы обе версии не зависели друг от друга.

**Tech Stack:** React 19, TypeScript 5.9 strict, Tailwind CSS 4, Vitest, React Router 8.

**Spec:** Figma frame `5f887113-22fa-43c1-b2e9-ca467e1ebe52` (node `148:27689`), прочитан через Figma MCP.

## Global Constraints

- Поведение, состав и порядок вкладок (`home`, `tasks`, `finance`, `workspaces`), маршруты и `BottomNavigationDock` не меняются.
- Откат: в `bottom-navigation-dock.tsx` заменить импорт на `import { BottomNavigationClassic as BottomNavigation } from "./bottom-navigation-classic";`.
- Цвета — только через токены `app-*`; не хардкодить hex/rgba в JSX.
- Тема принудительно тёмная (`FORCED_APP_THEME`); меняются только тёмные значения токенов.
- Иконки — существующие SVG через `AssetIcon`; `app/assets/icons/laptop.svg` уже есть, но пока untracked.
- `docs/agents/ui.md` — живой документ по UI; обновить описание навбара.
- Коммиты не создаются без отдельной просьбы.

## Review Focus

- Узкий viewport 320px: фиксированные ширины пунктов и `px-10` не должны вызывать горизонтальный overflow; подписи могут усекаться, иконки остаются по центру.
- Откат: после смены импорта в dock классический навбар рендерится и его тест проходит.
- Контраст неактивных вкладок: белый 60% на стекле читаем в тёмной теме.
- Иконка «Задач» 22×22 не должна визуально съезжать относительно 24×24 соседей.
- `laptop.svg` должен попасть в итоговое состояние репозитория (файл сейчас untracked).

---

### Task 1: Общий `TabId` и classic-навбар

**Files:**
- Create: `frontend/app/components/home/bottom-navigation-tabs.ts`
- Create: `frontend/app/components/home/bottom-navigation-classic.tsx`
- Create: `frontend/app/components/home/bottom-navigation-classic.test.ts`

**Interfaces:**
- Consumes: текущий `app/components/home/bottom-navigation.tsx`.
- Produces:
  - `export type TabId = "home" | "tasks" | "finance" | "workspaces";`
  - `export function BottomNavigationClassic(props: { active?: TabId; className?: string; onSelect?: (id: TabId) => void }): ReactElement`.

- [ ] **Step 1: Написать падающий тест классического навбара**

```ts
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TabId } from "./bottom-navigation-tabs";
import { BottomNavigationClassic } from "./bottom-navigation-classic";

function render(active: TabId): string {
  return renderToStaticMarkup(
    createElement(BottomNavigationClassic, { active, onSelect: () => {} }),
  );
}

function tab(html: string, label: string): string {
  const tabs = html.match(/<button[\s\S]*?<\/button>/g) ?? [];
  const match = tabs.find((entry) => entry.includes(label));

  expect(match).toBeDefined();

  return match ?? "";
}

describe("BottomNavigationClassic", () => {
  it("renders the classic glass capsule with 35px radius", () => {
    const html = render("home");

    expect(html).toContain("glass-nav");
    expect(html).toContain("h-[65px]");
    expect(html).toContain("rounded-[35px]");
    expect(html).toContain("justify-between");
    expect(html).toContain("px-[30px]");
  });

  it("highlights only the active tab by color, without a fill", () => {
    const html = render("tasks");

    expect(tab(html, "Задачи")).toContain('aria-current="page"');
    expect(tab(html, "Задачи")).toContain("text-app-tab-accent");
    expect(tab(html, "Главная")).not.toContain("text-app-tab-accent");
  });
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `npm test -- --run app/components/home/bottom-navigation-classic.test.ts`
Expected: FAIL — модуль `bottom-navigation-classic` не найден.

- [ ] **Step 3: Создать общий тип**

```ts
export type TabId = "home" | "tasks" | "finance" | "workspaces";
```

- [ ] **Step 4: Создать `BottomNavigationClassic`**

Перенести текущий `bottom-navigation.tsx` 1:1, переименовать экспорт в `BottomNavigationClassic`, убрать локальный `TabId`/`TABS`-тип и импортировать `TabId` из `./bottom-navigation-tabs`. `TABS` оставить с `coop.svg` и `h-7 w-6` для «Воркспейсов».

- [ ] **Step 5: Убедиться, что тест проходит**

Run: `npm test -- --run app/components/home/bottom-navigation-classic.test.ts`
Expected: PASS, 2 tests.

---

### Task 2: Новый навбар по макету

**Files:**
- Modify: `frontend/app/components/home/bottom-navigation.tsx`
- Modify: `frontend/app/components/home/bottom-navigation.test.ts`

**Interfaces:**
- Consumes: `TabId` из `./bottom-navigation-tabs`, `AssetIcon`, `cn`, `home.svg`, `tasks.svg`, `finance.svg`, `laptop.svg`.
- Produces: `BottomNavigation` с прежними пропсами и `export type { TabId } from "./bottom-navigation-tabs";` (нужен `use-bottom-navigation.ts` и dock).

- [ ] **Step 1: Обновить тест под макет**

```ts
describe("BottomNavigation", () => {
  it("renders the Figma glass capsule geometry", () => {
    const html = render("home");

    expect(html).toContain("glass-nav");
    expect(html).toContain("h-[55px]");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("justify-between");
    expect(html).toContain("px-10");
    expect(html).toContain("py-1");
    expect(html).toContain("text-xs");
    expect(html).toContain("font-normal");
    expect(html).toContain("leading-[1.4]");
  });

  it("renders all four tabs", () => {
    const html = render("home");

    expect(html).toContain("Главная");
    expect(html).toContain("Задачи");
    expect(html).toContain("Финансы");
    expect(html).toContain("Воркспейсы");
  });

  it("highlights only the active tab by color, without a fill", () => {
    const html = render("tasks");

    expect(tab(html, "Задачи")).toContain('aria-current="page"');
    expect(tab(html, "Задачи")).toContain("text-app-tab-accent");
    expect(tab(html, "Главная")).not.toContain("text-app-tab-accent");
  });
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `npm test -- --run app/components/home/bottom-navigation.test.ts`
Expected: FAIL — старый компонент отдаёт `h-[65px]`, `rounded-[35px]`, `px-[30px]`.

- [ ] **Step 3: Переписать `bottom-navigation.tsx`**

```tsx
import financeIcon from "~/assets/icons/finance.svg";
import homeIcon from "~/assets/icons/home.svg";
import laptopIcon from "~/assets/icons/laptop.svg";
import tasksIcon from "~/assets/icons/tasks.svg";

import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import type { TabId } from "./bottom-navigation-tabs";

export type { TabId } from "./bottom-navigation-tabs";

const TABS = [
  { id: "home", label: "Главная", iconSrc: homeIcon, iconClassName: "size-6", widthClassName: "w-[54px]" },
  { id: "tasks", label: "Задачи", iconSrc: tasksIcon, iconClassName: "size-[22px]", widthClassName: "w-[54px]" },
  { id: "finance", label: "Финансы", iconSrc: financeIcon, iconClassName: "size-6", widthClassName: "w-[54px]" },
  { id: "workspaces", label: "Воркспейсы", iconSrc: laptopIcon, iconClassName: "size-6", widthClassName: "w-[72px]" },
] as const;

interface BottomNavigationProps {
  active?: TabId;
  className?: string;
  onSelect?: (id: TabId) => void;
}

export function BottomNavigation({ active = "home", className, onSelect }: BottomNavigationProps) {
  return (
    <nav
      aria-label="Основная навигация"
      className={cn(
        "glass-nav flex h-[55px] items-center justify-between rounded-[28px] px-10 py-1",
        className,
      )}
    >
      {TABS.map(({ id, label, iconSrc, iconClassName, widthClassName }) => {
        const isActive = id === active;

        return (
          <button
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "flex min-w-0 flex-col items-center justify-center text-xs font-normal leading-[1.4] tracking-normal transition-colors active:opacity-70",
              widthClassName,
              isActive ? "text-app-tab-accent" : "text-app-tab-inactive",
            )}
            key={id}
            onClick={() => onSelect?.(id)}
            type="button"
          >
            <AssetIcon className={iconClassName} src={iconSrc} />
            <span className="max-w-full truncate">{label}</span>
          </button>
        );
      })}
    </nav>
  );
}
```

- [ ] **Step 4: Убедиться, что тесты навбара проходят**

Run: `npm test -- --run app/components/home/bottom-navigation.test.ts app/components/home/bottom-navigation-dock.test.ts`
Expected: PASS, 5 tests.

---

### Task 3: Токены, glass и документация

**Files:**
- Modify: `frontend/app/app.css:141-155`, `frontend/app/app.css:194-211`
- Modify: `frontend/app/app-css.test.ts`
- Modify: `frontend/docs/agents/ui.md` (раздел `Нижняя навигация`)

**Interfaces:**
- Consumes: новый навбар из Task 2.
- Produces: тёмные токены и glass-стиль, соответствующие фрейму.

- [ ] **Step 1: Добавить падающий CSS-тест**

```ts
it("matches the Figma dark bottom-navigation tokens", () => {
  expect(appCss).toMatch(/--app-tab-inactive:\s*rgba\(255,\s*255,\s*255,\s*0\.6\);/);
  expect(appCss).toMatch(/--app-tab-accent:\s*#387aff;/i);
  expect(appCss).toMatch(/--app-glass-bg:\s*rgba\(46,\s*46,\s*48,\s*0\.6\);/);
  expect(appCss).toMatch(/--app-glass-shadow:\s*0 6px 19px rgba\(0,\s*0,\s*0,\s*0\.1\);/);
  expect(appCss).toMatch(/backdrop-filter:\s*blur\(28px\)/);
});
```

- [ ] **Step 2: Убедиться, что CSS-тест падает**

Run: `npm test -- --run app/app-css.test.ts`
Expected: FAIL — текущие значения `rgba(235, 235, 245, 0.92)`, `blur(30px)` и т.д.

- [ ] **Step 3: Обновить тёмные токены и blur**

В блоке `:root[data-app-theme="dark"]`:

```css
--app-tab-inactive: rgba(255, 255, 255, 0.6);
--app-tab-accent: #387aff;
--app-glass-bg: rgba(46, 46, 48, 0.6);
--app-glass-shadow: 0 6px 19px rgba(0, 0, 0, 0.1);
```

В `.glass-nav` заменить `blur(30px)` на `blur(28px)`; `saturate(160%)`, кромку и sheen оставить как в существующем glass-примитиве.

- [ ] **Step 4: Обновить `docs/agents/ui.md`**

Заменить пункт про `BottomNavigation`: высота `55px`, `rounded-[28px]`, `px-10`, `py-1`, blur 28, фиксированные ширины пунктов `54px` (`72px` у «Воркспейсов»), иконки `24×24` (`22×22` у «Задач»), подпись `12px` Inter Regular / `140%`, активный `#387AFF`, неактивный белый `60%`, «Воркспейсы» — `laptop.svg`. Добавить строку: текущая версия сохранена в `bottom-navigation-classic.tsx`, откат — импорт в `bottom-navigation-dock.tsx`.

- [ ] **Step 5: Прогнать CSS-тест**

Run: `npm test -- --run app/app-css.test.ts`
Expected: PASS.

---

### Task 4: Полная проверка

**Files:** нет новых изменений.

- [ ] **Step 1: Разогреть тесты**

Run: `npm test`
Expected: PASS (все файлы, включая classic и dock).

- [ ] **Step 2: Typecheck**

Run: `npm run typecheck`
Expected: PASS без ошибок.

- [ ] **Step 3: Production build**

Run: `npm run build`
Expected: PASS.

- [ ] **Step 4: SSR-проверка**

Run: `npm start` в фоне, затем `curl -s http://localhost:3000/ | grep -o "Основная навигация" | head -1`.
Expected: `Основная навигация` в SSR-ответе; затем остановить сервер.

- [ ] **Step 5: Ручная проверка в Telegram**

Проверить: высота/радиус капсулы, отступы, активная вкладка «Главная» голубая, остальные белые 60%, «Воркспейсы» с ноутбуком, отсутствие горизонтального скролла на 320–430px.
