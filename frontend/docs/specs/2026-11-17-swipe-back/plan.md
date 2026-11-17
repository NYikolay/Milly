# Свайп от левого края для возврата назад — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** iOS-подобный свайп от левого края вправо возвращает на шаг
назад по истории на вложенных экранах, показывает плавно появляющуюся
круглую стрелку и не работает на главной, корневых сегментах и при
открытых оверлеях.

**Architecture:** Чистый state machine в `app/lib/ui/swipe-back.ts`
распознаёт жест и считает пороги. `SwipeBackLayer` в `_app.tsx`
подписывается на pointer-события `document`, проверяет маршрут, историю и
оверлеи, двигает motion values индикатора и на отпускании вызывает
`navigate(-1)`. Контент не двигается; индикатор — fixed-слой.

**Tech Stack:** React 19, React Router 8 Framework Mode, TypeScript 5.9
strict, Tailwind CSS 4, `motion` 14 (`motion/react`), Vitest (среда
`node`, `renderToStaticMarkup`).

**Spec:** `docs/specs/2026-11-17-swipe-back/spec.md`

## Global Constraints

- Новых зависимостей нет: только `motion` 14 из текущего `package.json`.
- Только Tailwind CSS 4 и токены `app-*`; без `dark:`, хардкода цветов и
  новых CSS-переменных.
- TypeScript strict, без `any`; типы через `import type`; файлы —
  `kebab-case`, компоненты — `PascalCase`.
- Не обращаться к `window`/`document` на верхнем уровне модулей; только
  в обработчиках и `useEffect`.
- Не менять `Modal`, `BottomSheet`, поповеры и нативную Telegram
  `BackButton`.
- Жест работает только на вложенных маршрутах, только при
  `shouldGoBack(window.history.state)` и только без открытых оверлеев.
- Стартовая зона — `clientX <= 24px`; пороги: активация `8px`,
  отмена `12px` по вертикали, прогресс `96px`, срабатывание `72px` или
  флик `32px` при `0.5 px/ms`.
- Контент не двигается; индикатор `pointer-events-none`,
  `aria-hidden="true"`, `z-30`.
- Тесты — Vitest (среда `node`), `app/**/*.test.ts`,
  `renderToStaticMarkup`; jsdom и Testing Library не использовать.
- Проверки: `npm test`, `npm run typecheck`, `npm run build`. Линтера
  нет; `npm run lint` не добавлять.
- Не коммитить без явной просьбы пользователя.
- Обновить `docs/agents/features/swipe-back.md`, `AGENTS.md`,
  `docs/agents/structure.md`, `docs/agents/ui.md`, `docs/agents/qa.md`.

## Review Focus

- **Вертикальный/диагональный старт у левого края:** страница должна
  прокручиваться, индикатор не появляется, навигации нет. Пока `pending`,
  отмена по `|dy| >= 12` и `|dy| > dx`; после отмены до конца жеста
  состояние не возвращается в `active`.
- **Оверлей открыт или закрывается:** пока `[role="dialog"][aria-modal]`,
  `[role="listbox"]` или `[role="menu"]` есть в DOM (включая exit-анимацию
  `Modal`), жест не начинается; на `pointerup` проверка повторяется.
- **Корневые маршруты и deep link:** на `/`, `/tasks`, `/tasks/search`,
  `/tasks/projects` и при `history.state.idx = 0` не должно быть ни
  индикатора, ни `navigate(-1)`.
- **Тапы и поля у левого края:** обработчик не вызывает
  `preventDefault`, не меняет `touch-action`, индикатор не перехватывает
  события; короткий тап/клик работают как раньше.
- **Ровно один возврат:** повторный `pointerup`, `pointercancel`, смена
  `pathname` и `window.blur` не должны приводить к двум `navigate(-1)`
  или оставлять видимый индикатор.
- **SSR и reduced motion:** в серверном HTML нет индикатора; при
  `prefers-reduced-motion` нет scale/translate, только opacity.

---

### Task 1: Чистые помощники и state machine жеста

**Files:**
- Create: `app/lib/ui/swipe-back.ts`
- Test: `app/lib/ui/swipe-back.test.ts`

**Interfaces:**
- Produces: константы `SWIPE_BACK_EDGE_PX = 24`,
  `SWIPE_BACK_ACTIVATE_PX = 8`, `SWIPE_BACK_CANCEL_PX = 12`,
  `SWIPE_BACK_PROGRESS_PX = 96`, `SWIPE_BACK_TRIGGER_PX = 72`,
  `SWIPE_BACK_FLICK_PX = 32`, `SWIPE_BACK_FLICK_VELOCITY = 0.5`,
  `SWIPE_BACK_TOP_LEVEL_PATHS: readonly string[]`,
  `SWIPE_BACK_OVERLAY_SELECTOR: string`.
- Produces: `isSwipeBackStart(clientX: number): boolean`,
  `isSwipeBackRoute(pathname: string): boolean`,
  `isSwipeBackOverlayOpen(root: Pick<ParentNode, "querySelector"> | null):
  boolean`,
  `swipeBackProgress(distance: number): number`,
  `shouldTriggerSwipeBack(distance: number, elapsedMs: number): boolean`.
- Produces: `SwipeBackPhase = "idle" | "pending" | "active"`;
  `SwipeBackGesture = { phase: SwipeBackPhase; pointerId: number;
  startX: number; startY: number; startedAt: number; progress: number }`;
  `startSwipeBack(pointerId: number, x: number, y: number, now: number):
  SwipeBackGesture`,
  `moveSwipeBack(gesture: SwipeBackGesture, pointerId: number, x: number,
  y: number): SwipeBackGesture`,
  `releaseSwipeBack(gesture: SwipeBackGesture, pointerId: number, x: number,
  y: number, now: number): { gesture: SwipeBackGesture; trigger: boolean }`,
  `cancelSwipeBack(): SwipeBackGesture`.

- [ ] **Step 1: Написать падающие тесты**

`app/lib/ui/swipe-back.test.ts`:

```ts
import { describe, expect, it, vi } from "vitest";

import {
  SWIPE_BACK_EDGE_PX,
  SWIPE_BACK_OVERLAY_SELECTOR,
  SWIPE_BACK_TOP_LEVEL_PATHS,
  cancelSwipeBack,
  isSwipeBackOverlayOpen,
  isSwipeBackRoute,
  isSwipeBackStart,
  moveSwipeBack,
  releaseSwipeBack,
  shouldTriggerSwipeBack,
  startSwipeBack,
  swipeBackProgress,
} from "./swipe-back";

describe("isSwipeBackRoute", () => {
  it("disables every top-level route", () => {
    for (const path of SWIPE_BACK_TOP_LEVEL_PATHS) {
      expect(isSwipeBackRoute(path)).toBe(false);
    }
  });

  it("enables nested routes", () => {
    for (const path of [
      "/tasks/42",
      "/tasks/42/edit",
      "/tasks/series/7/occurrences/2026-11-06",
      "/tasks/series/7/occurrences/2026-11-06/edit",
      "/tasks/42/reminders",
      "/tasks/42/priority",
      "/tasks/42/project",
      "/tasks/42/labels",
      "/tasks/projects/new",
      "/tasks/projects/archive",
      "/tasks/projects/7/edit",
    ]) {
      expect(isSwipeBackRoute(path)).toBe(true);
    }
  });
});

describe("isSwipeBackOverlayOpen", () => {
  it("is false without a root", () => {
    expect(isSwipeBackOverlayOpen(null)).toBe(false);
  });

  it("queries the shared overlay selector", () => {
    const root = {
      querySelector: vi.fn(() => null),
    } as unknown as Pick<ParentNode, "querySelector">;

    expect(isSwipeBackOverlayOpen(root)).toBe(false);
    expect(root.querySelector).toHaveBeenCalledWith(
      SWIPE_BACK_OVERLAY_SELECTOR,
    );
  });

  it("detects an open overlay", () => {
    const root = {
      querySelector: vi.fn(() => ({})),
    } as unknown as Pick<ParentNode, "querySelector">;

    expect(isSwipeBackOverlayOpen(root)).toBe(true);
  });
});

describe("swipe thresholds", () => {
  it("uses the left edge zone", () => {
    expect(isSwipeBackStart(SWIPE_BACK_EDGE_PX)).toBe(true);
    expect(isSwipeBackStart(SWIPE_BACK_EDGE_PX + 1)).toBe(false);
  });

  it("maps distance to progress", () => {
    expect(swipeBackProgress(-5)).toBe(0);
    expect(swipeBackProgress(48)).toBe(0.5);
    expect(swipeBackProgress(200)).toBe(1);
  });

  it("pins trigger thresholds", () => {
    expect(shouldTriggerSwipeBack(72, 1000)).toBe(true);
    expect(shouldTriggerSwipeBack(71, 1000)).toBe(false);
    expect(shouldTriggerSwipeBack(32, 64)).toBe(true);
    expect(shouldTriggerSwipeBack(31, 62)).toBe(false);
    expect(shouldTriggerSwipeBack(32, 65)).toBe(false);
  });
});

describe("swipe gesture state machine", () => {
  const started = startSwipeBack(1, 10, 100, 1000);

  it("activates on horizontal movement", () => {
    const gesture = moveSwipeBack(started, 1, 30, 101);

    expect(gesture.phase).toBe("active");
    expect(gesture.progress).toBeCloseTo(20 / 96);
  });

  it("cancels on vertical movement", () => {
    expect(moveSwipeBack(started, 1, 11, 130).phase).toBe("idle");
  });

  it("cancels on leftward movement", () => {
    expect(moveSwipeBack(started, 1, 2, 100).phase).toBe("idle");
  });

  it("ignores another pointer while pending", () => {
    expect(moveSwipeBack(started, 2, 90, 100)).toEqual(started);
  });

  it("clamps active progress", () => {
    const gesture = moveSwipeBack(started, 1, 210, 100);

    expect(gesture.phase).toBe("active");
    expect(gesture.progress).toBe(1);
  });

  it("keeps the gesture active and clamps progress at zero", () => {
    const active = moveSwipeBack(started, 1, 90, 101);
    const back = moveSwipeBack(active, 1, 0, 101);

    expect(back.phase).toBe("active");
    expect(back.progress).toBe(0);
  });

  it("triggers by distance", () => {
    const gesture = moveSwipeBack(started, 1, 90, 101);

    expect(releaseSwipeBack(gesture, 1, 90, 101, 2000).trigger).toBe(true);
  });

  it("triggers on a fast flick", () => {
    const gesture = moveSwipeBack(started, 1, 50, 101);

    expect(releaseSwipeBack(gesture, 1, 50, 101, 1050).trigger).toBe(true);
  });

  it("does not trigger a slow short drag", () => {
    const gesture = moveSwipeBack(started, 1, 50, 101);

    expect(releaseSwipeBack(gesture, 1, 50, 101, 1500).trigger).toBe(false);
  });

  it("does not trigger from pending", () => {
    expect(releaseSwipeBack(started, 1, 16, 100, 1500).trigger).toBe(false);
  });

  it("uses the release position to activate without a move event", () => {
    expect(releaseSwipeBack(started, 1, 90, 100, 1100).trigger).toBe(true);
  });

  it("uses the release position to cancel a long drag", () => {
    const gesture = moveSwipeBack(started, 1, 90, 101);

    expect(releaseSwipeBack(gesture, 1, 20, 101, 2000).trigger).toBe(false);
  });

  it("ignores release from another pointer", () => {
    const result = releaseSwipeBack(started, 2, 200, 100, 2000);

    expect(result.trigger).toBe(false);
    expect(result.gesture.phase).toBe("idle");
  });

  it("is idempotent after release", () => {
    const gesture = moveSwipeBack(started, 1, 90, 101);
    const first = releaseSwipeBack(gesture, 1, 90, 101, 2000);
    const second = releaseSwipeBack(first.gesture, 1, 90, 101, 2001);

    expect(first.trigger).toBe(true);
    expect(second.trigger).toBe(false);
  });

  it("resets on cancel", () => {
    expect(cancelSwipeBack().phase).toBe("idle");
  });
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npm test -- app/lib/ui/swipe-back.test.ts`
Expected: FAIL — модуль `./swipe-back` не найден.

- [ ] **Step 3: Реализовать `app/lib/ui/swipe-back.ts`**

Константы и типы:

```ts
export const SWIPE_BACK_EDGE_PX = 24;
export const SWIPE_BACK_ACTIVATE_PX = 8;
export const SWIPE_BACK_CANCEL_PX = 12;
export const SWIPE_BACK_PROGRESS_PX = 96;
export const SWIPE_BACK_TRIGGER_PX = 72;
export const SWIPE_BACK_FLICK_PX = 32;
export const SWIPE_BACK_FLICK_VELOCITY = 0.5;
export const SWIPE_BACK_TOP_LEVEL_PATHS: readonly string[] = [
  "/",
  "/tasks",
  "/tasks/search",
  "/tasks/projects",
];
export const SWIPE_BACK_OVERLAY_SELECTOR =
  '[role="dialog"][aria-modal="true"], [role="listbox"], [role="menu"]';

export type SwipeBackPhase = "idle" | "pending" | "active";

export interface SwipeBackGesture {
  phase: SwipeBackPhase;
  pointerId: number;
  startX: number;
  startY: number;
  startedAt: number;
  progress: number;
}
```

Функции:

```ts
export function isSwipeBackStart(clientX: number): boolean {
  return clientX <= SWIPE_BACK_EDGE_PX;
}

export function isSwipeBackRoute(pathname: string): boolean {
  return !SWIPE_BACK_TOP_LEVEL_PATHS.includes(pathname);
}

export function isSwipeBackOverlayOpen(
  root: Pick<ParentNode, "querySelector"> | null,
): boolean {
  if (!root) {
    return false;
  }

  return root.querySelector(SWIPE_BACK_OVERLAY_SELECTOR) !== null;
}

export function swipeBackProgress(distance: number): number {
  return Math.min(1, Math.max(0, distance / SWIPE_BACK_PROGRESS_PX));
}

export function shouldTriggerSwipeBack(
  distance: number,
  elapsedMs: number,
): boolean {
  if (distance >= SWIPE_BACK_TRIGGER_PX) {
    return true;
  }

  return (
    distance >= SWIPE_BACK_FLICK_PX &&
    distance / Math.max(elapsedMs, 1) >= SWIPE_BACK_FLICK_VELOCITY
  );
}
```

State machine:

```ts
export function cancelSwipeBack(): SwipeBackGesture {
  return {
    phase: "idle",
    pointerId: -1,
    startX: 0,
    startY: 0,
    startedAt: 0,
    progress: 0,
  };
}

export function startSwipeBack(
  pointerId: number,
  x: number,
  y: number,
  now: number,
): SwipeBackGesture {
  return {
    phase: "pending",
    pointerId,
    startX: x,
    startY: y,
    startedAt: now,
    progress: 0,
  };
}

export function moveSwipeBack(
  gesture: SwipeBackGesture,
  pointerId: number,
  x: number,
  y: number,
): SwipeBackGesture {
  if (gesture.phase === "idle" || gesture.pointerId !== pointerId) {
    return gesture;
  }

  const dx = x - gesture.startX;
  const dy = y - gesture.startY;

  if (gesture.phase === "pending") {
    if (dx < 0) {
      return cancelSwipeBack();
    }

    if (Math.abs(dy) >= SWIPE_BACK_CANCEL_PX && Math.abs(dy) > dx) {
      return cancelSwipeBack();
    }

    if (dx < SWIPE_BACK_ACTIVATE_PX || dx <= Math.abs(dy) * 1.25) {
      return gesture;
    }

    return { ...gesture, phase: "active", progress: swipeBackProgress(dx) };
  }

  return { ...gesture, progress: swipeBackProgress(dx) };
}

export function releaseSwipeBack(
  gesture: SwipeBackGesture,
  pointerId: number,
  x: number,
  y: number,
  now: number,
): { gesture: SwipeBackGesture; trigger: boolean } {
  if (gesture.phase === "idle" || gesture.pointerId !== pointerId) {
    return { gesture: cancelSwipeBack(), trigger: false };
  }

  const moved = moveSwipeBack(gesture, pointerId, x, y);

  if (moved.phase !== "active") {
    return { gesture: cancelSwipeBack(), trigger: false };
  }

  const distance = x - moved.startX;
  const elapsedMs = now - moved.startedAt;

  return {
    gesture: cancelSwipeBack(),
    trigger: shouldTriggerSwipeBack(distance, elapsedMs),
  };
}
```

- [ ] **Step 4: Запустить тесты**

Run: `npm test -- app/lib/ui/swipe-back.test.ts`
Expected: PASS.

---

### Task 2: Презентационный индикатор

**Files:**
- Create: `app/components/layout/swipe-back-indicator.tsx`
- Test: `app/components/layout/swipe-back-indicator.test.ts`

**Interfaces:**
- Consumes: `AssetIcon` из `~/components/ui/asset-icon`,
  `chevron-left.svg`, `cn` из `~/lib/cn`.
- Produces: `SwipeBackIndicator({ className }: { className?: string }):
  ReactElement` — круглая плашка `44×44` с иконкой `24×24`.

- [ ] **Step 1: Написать падающий SSR-тест**

`app/components/layout/swipe-back-indicator.test.ts`:

```ts
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { SwipeBackIndicator } from "./swipe-back-indicator";

describe("SwipeBackIndicator", () => {
  it("renders the circular arrow badge", () => {
    const html = renderToStaticMarkup(createElement(SwipeBackIndicator));

    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("size-11");
    expect(html).toContain("rounded-full");
    expect(html).toContain("bg-app-icon-button");
    expect(html).toContain("text-app-icon");
    expect(html).toContain("mask-image");
  });

  it("merges an external className", () => {
    const html = renderToStaticMarkup(
      createElement(SwipeBackIndicator, { className: "opacity-100" }),
    );

    expect(html).toContain("opacity-100");
    expect(html).toContain("size-11");
  });
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/layout/swipe-back-indicator.test.ts`
Expected: FAIL — модуль не найден.

- [ ] **Step 3: Реализовать `swipe-back-indicator.tsx`**

```tsx
import type { ReactElement } from "react";

import chevronLeftIcon from "~/assets/icons/chevron-left.svg";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";

export interface SwipeBackIndicatorProps {
  className?: string;
}

export function SwipeBackIndicator({
  className,
}: SwipeBackIndicatorProps): ReactElement {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "flex size-11 items-center justify-center rounded-full bg-app-icon-button text-app-icon",
        className,
      )}
    >
      <AssetIcon className="size-6" src={chevronLeftIcon} />
    </div>
  );
}
```

- [ ] **Step 4: Запустить тест**

Run: `npm test -- app/components/layout/swipe-back-indicator.test.ts`
Expected: PASS.

---

### Task 3: Слой жеста и подключение в `_app.tsx`

**Files:**
- Create: `app/components/layout/swipe-back-layer.tsx`
- Create: `app/components/layout/swipe-back-layer.test.ts`
- Modify: `app/routes/_app.tsx`

**Interfaces:**
- Consumes: `SwipeBackIndicator`, все экспорты `~/lib/ui/swipe-back`,
  `shouldGoBack` из `~/lib/errors/navigation`, `useTelegram` из
  `~/providers/telegram-provider`, `useLocation`/`useNavigate` из
  `react-router`, `animate`/`motion`/`useMotionValue`/`useReducedMotion`/
  `useTransform` из `motion/react`.
- Produces: `SwipeBackLayer({ children }: PropsWithChildren):
  ReactElement` — рендерит детей и fixed-индикатор после mount.

- [ ] **Step 1: Написать падающий SSR-тест**

`app/components/layout/swipe-back-layer.test.ts`:

```ts
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";

import { TelegramProvider } from "~/providers/telegram-provider";

import { SwipeBackLayer } from "./swipe-back-layer";

describe("SwipeBackLayer", () => {
  it("renders children without the indicator on the server", () => {
    const router = createMemoryRouter(
      [
        {
          path: "/tasks/:id",
          element: createElement(
            TelegramProvider,
            null,
            createElement(
              SwipeBackLayer,
              null,
              createElement("p", null, "Контент"),
            ),
          ),
        },
      ],
      { initialEntries: ["/tasks/42"] },
    );

    const html = renderToStaticMarkup(
      createElement(RouterProvider, { router }),
    );

    expect(html).toContain("Контент");
    expect(html).not.toContain("bg-app-icon-button");
  });
});
```

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npm test -- app/components/layout/swipe-back-layer.test.ts`
Expected: FAIL — модуль не найден.

- [ ] **Step 3: Реализовать `swipe-back-layer.tsx`**

Структура (полная логика в обработчиках):

```tsx
import {
  animate,
  motion,
  useMotionValue,
  useReducedMotion,
  useTransform,
} from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { PropsWithChildren, ReactElement } from "react";
import { useLocation, useNavigate } from "react-router";

import { SwipeBackIndicator } from "~/components/layout/swipe-back-indicator";
import { shouldGoBack } from "~/lib/errors/navigation";
import {
  cancelSwipeBack,
  isSwipeBackOverlayOpen,
  isSwipeBackRoute,
  isSwipeBackStart,
  moveSwipeBack,
  releaseSwipeBack,
  startSwipeBack,
} from "~/lib/ui/swipe-back";
import type { SwipeBackGesture } from "~/lib/ui/swipe-back";
import { useTelegram } from "~/providers/telegram-provider";

const IDLE_GESTURE = cancelSwipeBack();
const HIDE_DURATION_SECONDS = 0.16;

export function SwipeBackLayer({ children }: PropsWithChildren): ReactElement {
  const navigate = useNavigate();
  const location = useLocation();
  const { haptics } = useTelegram();
  const reducedMotion = useReducedMotion();
  const [mounted, setMounted] = useState(false);
  const progress = useMotionValue(0);
  const opacity = useTransform(progress, [0, 1], [0, 1]);
  const scale = useTransform(progress, [0, 1], [0.8, 1]);
  const translateX = useTransform(progress, [0, 1], [-16, 0]);
  const gestureRef = useRef<SwipeBackGesture>(IDLE_GESTURE);
  const hideAnimationRef = useRef<ReturnType<typeof animate> | null>(null);
  const locationRef = useRef(location.pathname);
  const navigateRef = useRef(navigate);
  const hapticsRef = useRef(haptics);

  locationRef.current = location.pathname;
  navigateRef.current = navigate;
  hapticsRef.current = haptics;

  function stopHideAnimation(): void {
    hideAnimationRef.current?.stop();
    hideAnimationRef.current = null;
  }

  function hideIndicator(): void {
    stopHideAnimation();
    hideAnimationRef.current = animate(progress, 0, {
      duration: HIDE_DURATION_SECONDS,
      ease: "easeOut",
    });
  }

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    function isEnabled(): boolean {
      return (
        isSwipeBackRoute(locationRef.current) &&
        shouldGoBack(window.history.state) &&
        !isSwipeBackOverlayOpen(document)
      );
    }

    function handlePointerDown(event: PointerEvent): void {
      if (
        !event.isPrimary ||
        (event.pointerType !== "touch" && event.pointerType !== "pen")
      ) {
        return;
      }

      if (gestureRef.current.phase !== "idle") {
        gestureRef.current = cancelSwipeBack();
        hideIndicator();
      }

      if (!isSwipeBackStart(event.clientX) || !isEnabled()) {
        return;
      }

      gestureRef.current = startSwipeBack(
        event.pointerId,
        event.clientX,
        event.clientY,
        performance.now(),
      );
    }

    function handlePointerMove(event: PointerEvent): void {
      const gesture = gestureRef.current;

      if (
        gesture.phase === "idle" ||
        gesture.pointerId !== event.pointerId
      ) {
        return;
      }

      const next = moveSwipeBack(
        gesture,
        event.pointerId,
        event.clientX,
        event.clientY,
      );

      gestureRef.current = next;

      if (next.phase === "active") {
        stopHideAnimation();
        progress.set(next.progress);
      }
    }

    function handlePointerUp(event: PointerEvent): void {
      const gesture = gestureRef.current;

      if (
        gesture.phase === "idle" ||
        gesture.pointerId !== event.pointerId
      ) {
        return;
      }

      const result = releaseSwipeBack(
        gesture,
        event.pointerId,
        event.clientX,
        event.clientY,
        performance.now(),
      );

      gestureRef.current = result.gesture;
      hideIndicator();

      if (result.trigger && isEnabled()) {
        hapticsRef.current.selection();
        void navigateRef.current(-1);
      }
    }

    function handlePointerCancel(event: PointerEvent): void {
      if (gestureRef.current.pointerId !== event.pointerId) {
        return;
      }

      gestureRef.current = cancelSwipeBack();
      hideIndicator();
    }

    function handleBlur(): void {
      if (gestureRef.current.phase === "idle") {
        return;
      }

      gestureRef.current = cancelSwipeBack();
      hideIndicator();
    }

    const options: AddEventListenerOptions = { passive: true };

    document.addEventListener("pointerdown", handlePointerDown, options);
    document.addEventListener("pointermove", handlePointerMove, options);
    document.addEventListener("pointerup", handlePointerUp, options);
    document.addEventListener("pointercancel", handlePointerCancel, options);
    window.addEventListener("blur", handleBlur);

    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("pointerup", handlePointerUp);
      document.removeEventListener("pointercancel", handlePointerCancel);
      window.removeEventListener("blur", handleBlur);
    };
  }, [progress]);

  useEffect(() => {
    if (gestureRef.current.phase === "idle") {
      return;
    }

    gestureRef.current = cancelSwipeBack();
    hideIndicator();
  }, [location.pathname, progress]);

  useEffect(() => {
    return () => {
      stopHideAnimation();
    };
  }, []);

  return (
    <>
      {children}
      {mounted ? (
        <div
          aria-hidden="true"
          className="pointer-events-none fixed left-0 top-1/2 z-30 -translate-y-1/2"
          style={{ paddingLeft: "var(--app-inset-left)" }}
        >
          <motion.div
            style={{
              opacity,
              scale: reducedMotion ? 1 : scale,
              x: reducedMotion ? 0 : translateX,
            }}
          >
            <SwipeBackIndicator />
          </motion.div>
        </div>
      ) : null}
    </>
  );
}
```

Важно: фиксированное позиционирование и вертикальное центрирование —
на внешнем `div` (`-translate-y-1/2`), а `x`/`scale` — на внутреннем
`motion.div`, чтобы Tailwind-трансформ и motion не перезаписывали друг
друга. `pointer-events-none` — на внешнем слое. Обработчики не вызывают
`preventDefault` и не меняют `touch-action`.

- [ ] **Step 4: Подключить слой в `app/routes/_app.tsx`**

```tsx
<AppShell>
  <AuthGate>
    <SwipeBackLayer>
      <Outlet />
    </SwipeBackLayer>
  </AuthGate>
</AppShell>
```

Импорт: `import { SwipeBackLayer } from "~/components/layout/swipe-back-layer";`.

- [ ] **Step 5: Запустить тесты и typecheck**

Run: `npm test -- app/components/layout/swipe-back-layer.test.ts`
Expected: PASS — «Контент» есть, `bg-app-icon-button` до mount нет.

Run: `npm run typecheck`
Expected: без ошибок.

---

### Task 4: Документация и финальные проверки

**Files:**
- Create: `docs/agents/features/swipe-back.md`
- Modify: `AGENTS.md`
- Modify: `docs/agents/structure.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`

**Interfaces:**
- Consumes: поведение и константы из spec и Tasks 1–3.
- Produces: документация, по которой следующий агент повторит проверку.

- [ ] **Step 1: Написать `docs/agents/features/swipe-back.md`**

Разделы:

- «Область»: `SwipeBackLayer` в `_app.tsx`, индикатор, чистый модуль.
- «Когда работает»: только вложенные маршруты, `shouldGoBack`,
  `pointerType` touch/pen, старт `clientX <= 24`, нет оверлеев.
- «Когда не работает»: `/`, `/tasks`, `/tasks/search`, `/tasks/projects`,
  `idx = 0`, любой
  `[role="dialog"][aria-modal="true"], [role="listbox"], [role="menu"]`.
- «Пороги»: 8 / 12 / 96 / 72 / 32 / 0.5.
- «Возврат»: один `navigate(-1)` на жест, `haptics.selection()`.
- «Индикатор»: 44px, `bg-app-icon-button`, `text-app-icon`,
  `chevron-left.svg`, `z-30`, fixed слева по центру, opacity/scale/x,
  reduced motion — только opacity.
- «Ограничения»: системный back-жест Android; браузерный edge-swipe вне
  Telegram; новые оверлеи обязаны иметь роли; горизонтальные скроллеры
  на вложенных экранах сейчас отсутствуют.
- «Проверки»: `npm test`, `npm run typecheck`, `npm run build`, ручной
  раздел `docs/agents/qa.md`.

- [ ] **Step 2: Обновить `AGENTS.md`**

- В таблицу «Тема → файл» добавить строку:
  `| Свайп от левого края для возврата (`/tasks/:id` и другие вложенные экраны) | docs/agents/features/swipe-back.md |`.
- В «Быструю карту» добавить
  `app/components/layout/swipe-back-layer.tsx` и
  `app/components/layout/swipe-back-indicator.tsx`; в описание
  `app/lib/ui/` — `swipe-back.ts`.
- В инварианты добавить: свайп от левого края работает только на
  вложенных экранах, требует `shouldGoBack`, блокируется любым
  `[role="dialog"][aria-modal="true"]`/`[role="listbox"]`/`[role="menu"]`,
  контент не двигается, новых зависимостей нет.

- [ ] **Step 3: Обновить `docs/agents/structure.md`**

- В дереве `components/layout/` указать
  `swipe-back-layer.tsx` (pointer-жест, motion values, навигация) и
  `swipe-back-indicator.tsx` (круглая плашка со стрелкой).
- В дереве `lib/ui/` указать `swipe-back.ts` (константы, проверка
  маршрута/оверлея, state machine).

- [ ] **Step 4: Обновить `docs/agents/ui.md`**

Добавить пункт:

- Индикатор свайпа назад — fixed-слой `z-30`, `pointer-events-none`,
  `aria-hidden`, слева по центру с `--app-inset-left`; плашка `44×44`,
  `rounded-full bg-app-icon-button text-app-icon`, иконка
  `chevron-left.svg` `24×24`; появление по `opacity`/`scale`/`x` от
  прогресса, исчезновение ~160ms; reduced motion — только opacity.
- Новые модалки, шторки и поповеры обязаны иметь
  `role="dialog" aria-modal="true"`, `role="listbox"` или `role="menu"`,
  иначе свайп не увидит открытый оверлей.

- [ ] **Step 5: Обновить `docs/agents/qa.md`**

Добавить раздел «Свайп назад» (рядом с «Возврат с `/tasks/:id`»):

1. `/tasks/:id`, `/tasks/:id/edit`, occurrence-маршруты,
   `/tasks/projects/new`, `/tasks/projects/:id/edit`,
   `/tasks/projects/archive`: свайп от левого края вправо показывает
   индикатор, отпускание за порогом возвращает на шаг назад ровно один
   раз. Короткий свайп/возврат пальца — без навигации.
2. `/`, `/tasks`, `/tasks/search`, `/tasks/projects`: индикатора и
   навигации нет.
3. Прямой deep link на вложенный экран (`idx = 0`): свайпа нет, нативная
   `BackButton` ведёт по существующему fallback.
4. Открыта шторка срока/удаления/фильтров/создания метки/быстрого
   создания/голоса, меню повтора, `SelectField` или меню проекта —
   свайп не работает; после закрытия работает.
5. Вертикальный скролл и диагональный жест у левого края не показывают
   индикатор и не навигируют; тапы и поля у левого края работают.
   Свайп, начатый на интерактивной строке (`/tasks/:id/priority`,
   `/tasks/:id/project`, `/tasks/:id/labels`), не должен дополнительно
   выбирать эту строку после возврата.
6. Reduced motion: индикатор только проявляется/исчезает, без
   scale/translate.
7. Android: проверить взаимодействие с системным back-жестом; при
   перехвате ОС зафиксировать в отчёте. iOS: проверить в Telegram.
8. Ширины 320/412/448px, safe-area слева, `z-30` под модалками и над
   нижней навигацией; SSR-ответ не содержит `bg-app-icon-button`.

- [ ] **Step 6: Финальные проверки**

Run: `npm test`
Expected: PASS.

Run: `npm run typecheck`
Expected: без ошибок.

Run: `npm run build`
Expected: production-сборка завершается успешно.

Run (после `npm start`): `curl -s http://localhost:3000/tasks/42`
Expected: SSR-ответ без индикатора (`bg-app-icon-button` не встречается)
и без защищённых данных задачи.
