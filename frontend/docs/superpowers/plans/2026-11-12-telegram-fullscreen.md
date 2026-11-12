# Telegram Fullscreen on Launch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mini App автоматически открывается в полноэкранном режиме в Telegram на Bot API 8.0+, с откатом в expanded-режим при неудаче.

**Architecture:** Маленький helper в `app/lib/telegram/fullscreen.ts` инкапсулирует гейты (Telegram-окружение, версия 8.0+, `isFullscreen`, наличие метода) и fallback через `expand()`. `TelegramProvider` вызывает его после `ready()` и подписывается на `fullscreenFailed`. UI, insets и тема не меняются.

**Tech Stack:** React 19, TypeScript 5.9 (strict), Telegram WebApp API 8.0+, Vitest (node).

**Spec:** `docs/specs/2026-11-12-telegram-fullscreen/spec.md`

## Global Constraints

- `requestFullscreen()` не возвращает promise — не вызывать `.catch()`.
- Гейт: `isTelegramEnvironment(app)` и `supportsVersion("8.0", app)`; метод вызывать только если он есть.
- `expand()` остаётся fallback: на старых клиентах, вне Telegram и при `fullscreenFailed`.
- Никаких новых зависимостей, кнопок и экранов; работать через `app/lib/telegram/`.
- Tests — Vitest, среда `node`, файлы `*.test.ts` рядом с модулем.
- Обновить `docs/agents/telegram.md` при изменении поведения.

## Review Focus

- `fullscreenFailed` приходит на клиенте 8.0+, где fullscreen недоступен: приложение должно оказаться в expanded, а не остаться compact.
- Клиент < 8.0: `requestFullscreen` не вызывается, поведение прежнее (`expand()`).
- `isFullscreen` уже `true`: повторный запрос не отправляется.
- В окружении без `requestFullscreen` (браузер/старый скрипт) вызов не бросает.
- Уход из fullscreen пользователем: layout обновляется существующим `fullscreenChanged`, `expand()` повторно не форсируется.

---

### Task 1: Fullscreen helper, вызов из провайдера и документация

**Files:**
- Create: `app/lib/telegram/fullscreen.ts`
- Create: `app/lib/telegram/fullscreen.test.ts`
- Modify: `app/providers/telegram-provider.tsx:201-260`
- Modify: `docs/agents/telegram.md:4-7`

**Interfaces:**
- Consumes: `isTelegramEnvironment(app)`, `supportsVersion(version, app)` из `./client`; `TelegramWebApp` из `./types`.
- Produces:
  - `requestFullscreenOnLaunch(app: TelegramWebApp): boolean` — `true`, если запрос отправлен.
  - `expandIfNeeded(app: TelegramWebApp): void` — вызывает `app.expand()`, только если `!app.isExpanded`.

- [ ] **Step 1: Write the failing tests**

`app/lib/telegram/fullscreen.test.ts`:

```ts
import { describe, expect, it, vi } from "vitest";

import { expandIfNeeded, requestFullscreenOnLaunch } from "./fullscreen";
import type { TelegramWebApp } from "./types";

function createWebApp(overrides: Partial<TelegramWebApp> = {}) {
  const requestFullscreen = vi.fn();
  const expand = vi.fn();
  const app = {
    platform: "android",
    isExpanded: true,
    isFullscreen: false,
    isVersionAtLeast: (version: string) => version === "8.0",
    requestFullscreen,
    expand,
    ...overrides,
  } as unknown as TelegramWebApp;
  return { app, requestFullscreen, expand };
}

describe("requestFullscreenOnLaunch", () => {
  it("requests fullscreen on Bot API 8.0+ in Telegram", () => {
    const { app, requestFullscreen } = createWebApp();
    expect(requestFullscreenOnLaunch(app)).toBe(true);
    expect(requestFullscreen).toHaveBeenCalledTimes(1);
  });

  it("skips older clients", () => {
    const { app, requestFullscreen } = createWebApp({
      isVersionAtLeast: () => false,
    });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });

  it("skips non-Telegram environments", () => {
    const { app, requestFullscreen } = createWebApp({ platform: "unknown" });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });

  it("skips when already fullscreen", () => {
    const { app, requestFullscreen } = createWebApp({ isFullscreen: true });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });

  it("does not throw without the method", () => {
    const { app, requestFullscreen } = createWebApp({
      requestFullscreen: undefined,
    });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });
});

describe("expandIfNeeded", () => {
  it("expands a compact app", () => {
    const { app, expand } = createWebApp({ isExpanded: false });
    expandIfNeeded(app);
    expect(expand).toHaveBeenCalledTimes(1);
  });

  it("keeps an expanded app", () => {
    const { app, expand } = createWebApp({ isExpanded: true });
    expandIfNeeded(app);
    expect(expand).not.toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `npx vitest run app/lib/telegram/fullscreen.test.ts`
Expected: FAIL — `Cannot find module './fullscreen'`.

- [ ] **Step 3: Implement `app/lib/telegram/fullscreen.ts`**

```ts
import { isTelegramEnvironment, supportsVersion } from "./client";
import type { TelegramWebApp } from "./types";

export function requestFullscreenOnLaunch(app: TelegramWebApp): boolean {
  if (
    !isTelegramEnvironment(app) ||
    !supportsVersion("8.0", app) ||
    app.isFullscreen ||
    !app.requestFullscreen
  ) {
    return false;
  }

  app.requestFullscreen();
  return true;
}

export function expandIfNeeded(app: TelegramWebApp): void {
  if (!app.isExpanded) {
    app.expand();
  }
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `npx vitest run app/lib/telegram/fullscreen.test.ts`
Expected: PASS, 7 tests.

- [ ] **Step 5: Wire into `TelegramProvider`**

В `app/providers/telegram-provider.tsx`:

- импортировать `expandIfNeeded, requestFullscreenOnLaunch` из `~/lib/telegram/fullscreen`;
- заменить блок:
  ```ts
  if (!app.isExpanded) {
    app.expand();
  }
  ```
  на:
  ```ts
  const fullscreenRequested = requestFullscreenOnLaunch(app);

  if (!fullscreenRequested) {
    expandIfNeeded(app);
  }
  ```
- добавить обработчик и подписку:
  ```ts
  const handleFullscreenFailed = () => {
    expandIfNeeded(app);
  };
  ```
  `app.onEvent("fullscreenFailed", handleFullscreenFailed);` рядом с остальными
  подписками и `app.offEvent("fullscreenFailed", handleFullscreenFailed);`
  в cleanup.

- [ ] **Step 6: Update `docs/agents/telegram.md`**

Добавить пункт после строки про `TelegramProvider`:

```md
- При старте `TelegramProvider` запрашивает `requestFullscreen()` на Bot API 8.0+ (`isTelegramEnvironment` + `supportsVersion("8.0")`, без `.catch()`); если API нет или пришёл `fullscreenFailed`, приложение остаётся/переходит в expanded через `expand()`. В fullscreen шапка прозрачная — контраст статус-бара задаёт существующий `setHeaderColor()`.
```

- [ ] **Step 7: Run the full verification**

Run: `npm test && npm run typecheck && npm run build`
Expected: все команды завершаются успешно.

- [ ] **Step 8: Commit**

```bash
git add app/lib/telegram/fullscreen.ts app/lib/telegram/fullscreen.test.ts app/providers/telegram-provider.tsx docs/agents/telegram.md
git commit -m "feat: open mini app in fullscreen on launch"
```

## Self-Review

- Spec coverage: автозапрос при старте (Step 5), гейт 8.0+ и окружение (Step 3), fallback при `fullscreenFailed` (Step 5), тесты (Step 1), документация (Step 6), проверка (Step 7).
- Step scan: каждый шаг содержит одно действие с проверяемым результатом.
- Type consistency: `requestFullscreenOnLaunch` и `expandIfNeeded` используются с теми же именами в тестах и провайдере.
- Review Focus: compact-fallback покрыт `expandIfNeeded`; отсутствие метода и повторный запрос — тестами helper; уход из fullscreen обрабатывается существующим `fullscreenChanged`.
- Proportion: план короче спеки.
