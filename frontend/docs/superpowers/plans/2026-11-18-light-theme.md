# Light Theme Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Включить светлую тему, которую отдаёт Telegram Mini App, и аккуратно обновить её палитру, не меняя тёмную тему, вёрстку и поведение экранов.

**Architecture:** Светлые значения остаются в `:root`, тёмные — в `:root[data-app-theme="dark"]`. Тема выбирается из `Telegram.WebApp.colorScheme` (в браузере — `prefers-color-scheme`) bootstrap-скриптом до гидратации и провайдером после неё. Тёмные тени и служебные цвета, которые раньше были захардкожены под тёмную тему, становятся парными CSS-токенами.

**Tech Stack:** React Router 8, React 19, TypeScript 5.9 strict, Tailwind CSS 4, Vitest (`renderToStaticMarkup`, среда `node`).

**Spec:** `docs/superpowers/specs/2026-11-18-light-theme-design.md`

## Global Constraints

- Только светлая тема: тёмные значения существующих токенов не менять.
- Не менять вёрстку, размеры, радиусы, отступы, структуру компонентов и логику экранов.
- Только токены `app-*`; `dark:` не использовать; новые hex в компонентах не добавлять.
- Новых зависимостей нет.
- SSR сохраняется; `window`/`document` не использовать на верхнем уровне модулей.
- Тесты — Vitest, `*.test.ts` рядом с модулем; jsdom и Testing Library не использовать.
- Коммиты в плане не выполняются: пользователь не просил коммитить.

## Review Focus

- Вне Telegram тема следует теме ОС и переключается без перезагрузки при изменении `prefers-color-scheme`.
- В Telegram `themeChanged` переключает палитру без перезагрузки; `colorScheme=light` больше не приводит к тёмной теме.
- Тёмная тема визуально не меняется: значения токенов и вычисленные тени остаются прежними.
- В светлой теме невыбранные плашки быстрого календаря видны на белой карточке, а даты вне месяца читаются.
- Первый рендер до гидратации не мигает чужой темой: inline-скрипт в `<head>` выставляет `data-app-theme` до body.

---

### Task 1: Светлые токены и парные теневые токены

**Files:**
- Modify: `app/app.css`
- Test: `app/app-css.test.ts`

**Interfaces:**
- Consumes: текущие CSS-переменные из `:root` и `:root[data-app-theme="dark"]`.
- Produces: CSS-переменные `--app-faint`, `--app-calendar-cell-bg`, `--app-calendar-cell-border`, `--app-calendar-shadow`, `--app-calendar-cell-shadow`, `--app-popover-shadow`, `--app-toast-shadow`; Tailwind-утилиты `app-faint`, `app-calendar-cell-bg`, `app-calendar-cell-border`.

- [ ] **Step 1: Написать падающие тесты палитры**

Добавить в `app/app-css.test.ts` тесты, которые извлекают блоки `:root` и `:root[data-app-theme="dark"]` и проверяют значения:

```ts
function cssBlock(selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return (
    appCss.match(new RegExp(`${escaped}\\s*\\{([\\s\\S]*?)\\n\\}`))?.[1] ?? ""
  );
}

it("uses the refreshed light palette", () => {
  const light = cssBlock(":root");

  expect(light).toContain("--app-text-secondary: #7a7d83;");
  expect(light).toContain("--app-hint: #8a9499;");
  expect(light).toContain("--app-stroke-active: #c7c7cc;");
  expect(light).toContain("--app-track: #eaeaf0;");
  expect(light).toContain("--app-progress-track: #eaeaf0;");
  expect(light).toContain("--app-tab-inactive: rgba(60, 60, 67, 0.6);");
  expect(light).toContain("--app-nav-bg: rgba(255, 255, 255, 0.72);");
  expect(light).toContain(
    "--app-nav-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);",
  );
  expect(light).toContain("--app-success: #22a34a;");
  expect(light).toContain("--app-warning: #d99a00;");
});

it("keeps the dark palette values intact", () => {
  const dark = cssBlock(':root[data-app-theme="dark"]');

  expect(dark).toContain("--app-text-secondary: #848487;");
  expect(dark).toContain("--app-hint: #a2acb0;");
  expect(dark).toContain("--app-stroke-active: #31373f;");
  expect(dark).toContain("--app-track: #303033;");
  expect(dark).toContain("--app-progress-track: #2E2E30;");
  expect(dark).toContain("--app-tab-inactive: rgba(255, 255, 255, 0.6);");
  expect(dark).toContain("--app-success: #32e55e;");
  expect(dark).toContain("--app-warning: #ffd21e;");
});

it("defines paired light and dark shadow tokens", () => {
  const light = cssBlock(":root");
  const dark = cssBlock(':root[data-app-theme="dark"]');

  expect(light).toContain("--app-faint: #c7c7cc;");
  expect(light).toContain("--app-calendar-cell-bg: #f2f2f7;");
  expect(light).toContain("--app-calendar-cell-border: #e9e9ee;");
  expect(light).toContain(
    "--app-calendar-shadow: 0 0 33px 13px rgba(15, 23, 42, 0.06);",
  );
  expect(light).toContain(
    "--app-calendar-cell-shadow: 0 0 4px 1px rgba(15, 23, 42, 0.05);",
  );
  expect(light).toContain(
    "--app-popover-shadow: 0 12px 40px rgba(15, 23, 42, 0.16);",
  );
  expect(light).toContain("--app-toast-shadow: 0 8px 10px rgba(15, 23, 42, 0.1)");

  expect(dark).toContain("--app-faint: #2e2e30;");
  expect(dark).toContain(
    "--app-calendar-cell-bg: rgba(46, 46, 48, 0.4);",
  );
  expect(dark).toContain(
    "--app-calendar-cell-border: rgba(46, 46, 48, 0.5);",
  );
  expect(dark).toContain(
    "--app-calendar-shadow: 0 0 33px 13px rgba(56, 56, 56, 0.25);",
  );
  expect(dark).toContain(
    "--app-calendar-cell-shadow: 0 0 4px 1px rgba(56, 56, 56, 0.25);",
  );
  expect(dark).toContain(
    "--app-popover-shadow: 0 12px 40px rgba(0, 0, 0, 0.25);",
  );
  expect(dark).toContain(
    "--app-toast-shadow: 0 8px 10px rgba(0, 0, 0, 0.2)",
  );
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/app-css.test.ts`
Expected: FAIL на новых проверках палитры и токенов.

- [ ] **Step 3: Обновить `:root` в `app/app.css`**

Заменить светлые значения:

```css
--app-text-secondary: #7a7d83;
--app-hint: #8a9499;
--app-stroke-active: #c7c7cc;
--app-success: #22a34a;
--app-warning: #d99a00;
--app-toast-success-glow: rgba(34, 163, 74, 0.1);
--app-toast-warning-glow: rgba(217, 154, 0, 0.12);
--app-toast-error-glow: rgba(229, 57, 53, 0.1);
--app-track: #eaeaf0;
--app-progress-track: #eaeaf0;
--app-tab-inactive: rgba(60, 60, 67, 0.6);
--app-nav-bg: rgba(255, 255, 255, 0.72);
--app-nav-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);
```

Добавить в `:root`:

```css
--app-faint: #c7c7cc;
--app-calendar-cell-bg: #f2f2f7;
--app-calendar-cell-border: #e9e9ee;
--app-calendar-shadow: 0 0 33px 13px rgba(15, 23, 42, 0.06);
--app-calendar-cell-shadow: 0 0 4px 1px rgba(15, 23, 42, 0.05);
--app-popover-shadow: 0 12px 40px rgba(15, 23, 42, 0.16);
--app-toast-shadow: 0 8px 10px rgba(15, 23, 42, 0.1), 0 6px 30px rgba(15, 23, 42, 0.08), 0 16px 24px rgba(15, 23, 42, 0.08);
```

- [ ] **Step 4: Добавить те же токены в тёмный блок с текущими значениями**

В `:root[data-app-theme="dark"]` добавить, не меняя существующие строки:

```css
--app-faint: #2e2e30;
--app-calendar-cell-bg: rgba(46, 46, 48, 0.4);
--app-calendar-cell-border: rgba(46, 46, 48, 0.5);
--app-calendar-shadow: 0 0 33px 13px rgba(56, 56, 56, 0.25);
--app-calendar-cell-shadow: 0 0 4px 1px rgba(56, 56, 56, 0.25);
--app-popover-shadow: 0 12px 40px rgba(0, 0, 0, 0.25);
--app-toast-shadow: 0 8px 10px rgba(0, 0, 0, 0.2), 0 6px 30px rgba(0, 0, 0, 0.12), 0 16px 24px rgba(0, 0, 0, 0.14);
```

- [ ] **Step 5: Добавить маппинги в `@theme inline`**

```css
--color-app-faint: var(--app-faint);
--color-app-calendar-cell-bg: var(--app-calendar-cell-bg);
--color-app-calendar-cell-border: var(--app-calendar-cell-border);
```

- [ ] **Step 6: Перезапустить тесты**

Run: `npx vitest run app/app-css.test.ts`
Expected: PASS.

---

### Task 2: Перевод компонентов на парные токены

**Files:**
- Modify: `app/components/tasks/search/quick-calendar.tsx`
- Modify: `app/components/tasks/quick-add/calendar.tsx`
- Modify: `app/components/tasks/schedule/repeat-menu.tsx`
- Modify: `app/components/ui/select-field.tsx`
- Modify: `app/components/ui/app-toaster.tsx`
- Test: `app/components/tasks/search/quick-calendar.test.ts`
- Test: `app/components/tasks/quick-add/calendar.test.ts`
- Test: `app/components/ui/app-toaster.test.ts`

**Interfaces:**
- Consumes: `--app-calendar-shadow`, `--app-calendar-cell-shadow`, `--app-calendar-cell-bg`, `--app-calendar-cell-border`, `--app-faint`, `--app-popover-shadow`, `--app-toast-shadow` из Task 1.
- Produces: компоненты без захардкоженных под тёмную тему цветов теней и дат вне месяца.

- [ ] **Step 1: Написать падающие тесты**

В `app/components/tasks/search/quick-calendar.test.ts` добавить:

```ts
it("uses theme-aware calendar surfaces and shadows", () => {
  const html = render();

  expect(html).toContain("shadow-[var(--app-calendar-shadow)]");
  expect(html).toContain("shadow-[var(--app-calendar-cell-shadow)]");
  expect(html).toContain("bg-app-calendar-cell-bg");
  expect(html).toContain("border-app-calendar-cell-border");
});
```

В `app/components/tasks/quick-add/calendar.test.ts` добавить:

```ts
it("uses the faint token for days outside the month", () => {
  const html = renderToStaticMarkup(
    createElement(Calendar, {
      value: "2026-11-11",
      today: "2026-11-05",
      onSelect: () => {},
    }),
  );

  expect(html).toContain("text-app-faint");
  expect(html).not.toContain("text-app-stroke");
});
```

В `app/components/ui/app-toaster.test.ts` добавить:

```ts
it("uses the theme-aware toast shadow", () => {
  const { toast } = APP_TOASTER_PROPS.toastOptions.classNames;

  expect(toast).toContain("shadow-[var(--app-toast-shadow)]");
  expect(toast).not.toContain("rgba(0,0,0,0.2)");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/search/quick-calendar.test.ts app/components/tasks/quick-add/calendar.test.ts app/components/ui/app-toaster.test.ts`
Expected: FAIL на новых проверках.

- [ ] **Step 3: Обновить `quick-calendar.tsx`**

В классе `<section>`: `shadow-[0_0_33px_13px_rgba(56,56,56,0.25)]` → `shadow-[var(--app-calendar-shadow)]`.

В классе плашки: `shadow-[0_0_4px_1px_rgba(56,56,56,0.25)]` → `shadow-[var(--app-calendar-cell-shadow)]`, невыбранный вариант `border-app-stroke/50 bg-app-stroke/40` → `border-app-calendar-cell-border bg-app-calendar-cell-bg`.

- [ ] **Step 4: Обновить `calendar.tsx`**

В тернарнике цвета дня заменить `"text-app-stroke"` на `"text-app-faint"`. Другие классы не менять.

- [ ] **Step 5: Обновить `repeat-menu.tsx` и `select-field.tsx`**

В обоих inline-стилях заменить `boxShadow: "0 12px 40px rgba(0, 0, 0, 0.25)"` на `boxShadow: "var(--app-popover-shadow)"`.

- [ ] **Step 6: Обновить `app-toaster.tsx`**

В `TOAST_CLASS_NAMES.toast` заменить хвост `shadow-[0_8px_10px_rgba(0,0,0,0.2),0_6px_30px_rgba(0,0,0,0.12),0_16px_24px_rgba(0,0,0,0.14)]` на `shadow-[var(--app-toast-shadow)]`.

- [ ] **Step 7: Перезапустить тесты**

Run: `npx vitest run app/components/tasks/search/quick-calendar.test.ts app/components/tasks/quick-add/calendar.test.ts app/components/ui/app-toaster.test.ts`
Expected: PASS.

- [ ] **Step 8: Проверить, что старые цвета теней не остались**

Run: `rg "rgba\\(56,56,56|0 12px 40px rgba\\(0, 0, 0" app/components`
Expected: no matches.

---

### Task 3: Тема из Telegram `colorScheme` и браузерного `prefers-color-scheme`

**Files:**
- Create: `app/lib/boot/theme.ts`
- Create: `app/lib/boot/theme.test.ts`
- Modify: `app/root.tsx`
- Modify: `app/providers/telegram-provider.tsx`
- Delete: `app/lib/theme.ts`

**Interfaces:**
- Consumes: `window.Telegram.WebApp.colorScheme`, `window.matchMedia("(prefers-color-scheme: dark)")`.
- Produces: `getThemeBootstrapScript(): string`; `data-app-theme` равен `light` или `dark` без принудительного тёмного значения.

- [ ] **Step 1: Написать падающий тест bootstrap-скрипта**

Создать `app/lib/boot/theme.test.ts`. Тест исполняет скрипт на подставных
`window`/`document` и проверяет получившийся `data-app-theme`:

```ts
import { describe, expect, it } from "vitest";

import { getThemeBootstrapScript } from "./theme";

interface FakeTelegram {
  platform?: string;
  colorScheme?: "light" | "dark";
}

function runScript(
  telegram: FakeTelegram | null,
  prefersDark: boolean,
): string | undefined {
  const dataset: Record<string, string> = {};
  const documentStub = { documentElement: { dataset } };
  const windowStub = {
    Telegram: telegram ? { WebApp: telegram } : undefined,
    matchMedia: (query: string) => ({
      matches: query.includes("prefers-color-scheme: dark") ? prefersDark : false,
    }),
  };

  new Function("window", "document", getThemeBootstrapScript())(
    windowStub,
    documentStub,
  );

  return dataset.appTheme;
}

describe("getThemeBootstrapScript", () => {
  it("takes the theme from the Telegram color scheme", () => {
    expect(runScript({ platform: "ios", colorScheme: "light" }, true)).toBe(
      "light",
    );
    expect(runScript({ platform: "ios", colorScheme: "dark" }, false)).toBe(
      "dark",
    );
  });

  it("falls back to prefers-color-scheme outside Telegram", () => {
    expect(runScript(null, true)).toBe("dark");
    expect(runScript(null, false)).toBe("light");
    expect(
      runScript({ platform: "unknown", colorScheme: "dark" }, false),
    ).toBe("light");
  });
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/boot/theme.test.ts`
Expected: FAIL — модуль `./theme` не найден.

- [ ] **Step 3: Создать `app/lib/boot/theme.ts`**

Вернуть ровно такой inline-скрипт:

```ts
export function getThemeBootstrapScript(): string {
  return `(() => {
  try {
    const app = window.Telegram && window.Telegram.WebApp;
    const inTelegram = Boolean(app && app.platform && app.platform !== "unknown");
    const scheme = inTelegram
      ? app.colorScheme
      : window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
    document.documentElement.dataset.appTheme = scheme;
  } catch {
    document.documentElement.dataset.appTheme = "light";
  }
})();`;
}
```

- [ ] **Step 4: Обновить `app/root.tsx`**

Удалить импорт `FORCED_APP_THEME` и атрибут `data-app-theme` у `<html>`: оставить `<html lang="ru">`. Импортировать `getThemeBootstrapScript` из `./lib/boot/theme` и заменить inline-скрипт с `scheme === "light" ? ...` на `dangerouslySetInnerHTML={{ __html: getThemeBootstrapScript() }}`. `getBootWatchdogScript()` оставить как есть.

- [ ] **Step 5: Обновить `app/providers/telegram-provider.tsx`**

Удалить импорт `FORCED_APP_THEME` и функцию `resolveAppTheme`. В `applyTheme` заменить `root.dataset.appTheme = resolveAppTheme(app.colorScheme)` на `root.dataset.appTheme = app.colorScheme`. В браузерном `applyBrowserTheme` заменить `resolveAppTheme(media.matches ? "dark" : "light")` на `media.matches ? "dark" : "light"`.

- [ ] **Step 6: Удалить `app/lib/theme.ts`**

Run: `rm app/lib/theme.ts`

- [ ] **Step 7: Перезапустить тест и проверить отсутствие принудительной темы**

Run: `npx vitest run app/lib/boot/theme.test.ts`
Expected: PASS.

Run: `rg "FORCED_APP_THEME|resolveAppTheme" app`
Expected: no matches.

- [ ] **Step 8: Проверить типы**

Run: `npm run typecheck`
Expected: PASS.

---

### Task 4: Документация темы и ручных проверок

**Files:**
- Modify: `AGENTS.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`

**Interfaces:**
- Consumes: поведение темы из Task 3, токены из Task 1.
- Produces: актуальные инварианты и ручной чеклист для светлой темы.

- [ ] **Step 1: Обновить `AGENTS.md`**

В разделе «Ключевые инварианты» заменить предложение про `FORCED_APP_THEME` на: тема следует `Telegram.WebApp.colorScheme`, в браузере — `prefers-color-scheme`; `data-app-theme` выставляется до гидратации; light-палитра — в `:root`, dark — в `:root[data-app-theme="dark"]`; `FORCED_APP_THEME` удалён.

- [ ] **Step 2: Обновить `docs/agents/ui.md`**

Заменить строку про `app-text-secondary — #AAAAAA` на: light `#7A7D83`, dark `#848487`; `app-hint` — light `#8A9499`, dark `#A2ACB0`; `app-input-hint` — `#707579` в обеих темах.

Заменить абзац «Тема всегда тёмная…» на: тема следует `Telegram.WebApp.colorScheme`; вне Telegram — `prefers-color-scheme`; light-значения в `:root`, dark — в `:root[data-app-theme="dark"]`; тени календаря, поповеров и тостов — парные токены `app-calendar-*`, `app-popover-shadow`, `app-toast-shadow`.

В описании нижней навигации уточнить значения по темам: активная вкладка — light `#007AFF`, dark `#387AFF`; неактивные — light `rgba(60, 60, 67, 0.6)`, dark `rgba(255, 255, 255, 0.6)`.

- [ ] **Step 3: Обновить `docs/agents/qa.md`**

В разделе «Auth, bootstrap, Telegram» заменить «при светлой теме Telegram приложение остаётся тёмным» на проверку: тема приложения совпадает с `colorScheme` Telegram (light → светлая, dark → тёмная), переключение темы Telegram применяется без перезагрузки; в браузере тема следует теме ОС.

- [ ] **Step 4: Проверить, что старые утверждения не остались**

Run: `bash -c 'test ! -f app/lib/theme.ts && ! grep -Erq "Тема всегда тёмная|принудительно выставляет|FORCED_APP_THEME в" AGENTS.md docs/agents'`
Expected: exit 0 — старых утверждений и `app/lib/theme.ts` нет.

---

### Task 5: Полная проверка

**Files:**
- No source changes.

**Interfaces:**
- Consumes: результаты Task 1–4.
- Produces: подтверждение, что сборка, тесты и SSR не сломаны.

- [ ] **Step 1: Запустить все тесты**

Run: `npm test`
Expected: PASS.

- [ ] **Step 2: Запустить typecheck**

Run: `npm run typecheck`
Expected: PASS.

- [ ] **Step 3: Запустить production-сборку**

Run: `npm run build`
Expected: PASS.

- [ ] **Step 4: Проверить SSR-ответы**

Запустить `npm start` и выполнить:

```bash
curl -s -o /tmp/opencode/root.html -w "%{http_code}\n" http://localhost:3000/
curl -s -o /tmp/opencode/projects-new.html -w "%{http_code}\n" http://localhost:3000/tasks/projects/new
curl -s -o /tmp/opencode/not-found.html -w "%{http_code}\n" http://localhost:3000/does-not-exist
```

Expected: `/` и `/tasks/projects/new` — `200`; `/does-not-exist` — `404`. В `/tmp/opencode/root.html` `data-app-theme` отсутствует в SSR-разметке; форма/значения задач не протекают.

- [ ] **Step 5: Ручная проверка светлой и тёмной темы**

В браузере (`npm run dev`) переключить тему ОС: приложение светлеет/темнеет без перезагрузки; в светлой теме проверить `/`, `/tasks`, `/tasks/search` с быстрым календарём, `/tasks/:id`, `/tasks/projects`, шторки и тосты. В Telegram проверить light и dark, переключение темы Telegram без перезагрузки, заголовок/фон Telegram совпадают с `--app-bg`. В тёмной теме визуальная регрессия отсутствует.
