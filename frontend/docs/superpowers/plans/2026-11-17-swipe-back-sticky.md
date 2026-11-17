# Sticky Swipe-Back Indicator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Плашка свайпа назад остаётся видимой до отпускания, отменяется осознанным обратным свайпом, даёт вибрацию и не теряет жест из-за iOS-скролла; зона старта расширена до 40px.

**Architecture:** Чистая state machine в `app/lib/ui/swipe-back.ts` получает отмену по обратному движению, helper отображаемого прогресса, helper активации и проверку «блокировать ли скролл». `SwipeBackLayer` использует их: непассивный `touchmove`-страж вешается на `pointerdown` в зоне и снимается при завершении жеста, при активации играет `impact("light")`, отображаемый прогресс не опускается ниже 0.7.

**Tech Stack:** React 19, TypeScript 5.9 strict, `motion` 14, Vitest (node), Telegram haptics via `useTelegram()`.

**Spec:** `docs/superpowers/specs/2026-11-17-swipe-back-sticky-design.md`

## Global Constraints

- Без новых зависимостей; `motion` 14, React 19, Tailwind CSS 4.
- TypeScript strict: без `any`, типы через `import type`.
- Тесты — Vitest в node; jsdom и Testing Library не использовать.
- Гаптика — только через `useTelegram()`; не логировать и не хранить токены.
- `preventDefault` — только в непассивном `touchmove` и только для горизонтального/активного жеста.
- SSR: индикатор не рендерится до `useEffect`; `window`/`document` — только в эффектах и обработчиках.
- Не менять направление жеста, порог 72px/флик, `navigate(-1)` и нативную `BackButton`.
- Не коммитить без явной просьбы пользователя.

## Review Focus

- Вертикальный скролл, начатый в левой 40px-зоне, должен работать: `preventDefault` не вызывается при вертикальной доминанте.
- Тап по строке/полю в левой зоне не должен навигировать и не должен блокироваться `touchstart`.
- Обратная отмена (`dx <= -16`) не навигирует и не оставляет плашку видимой.
- `pointercancel`, `blur`, смена маршрута и unmount гасят плашку и снимают `touchmove`-страж; залипшего слушателя быть не должно.
- `impact("light")` играет ровно один раз на переход `pending → active`, не на каждый `pointermove`.
- Минимум 0.7 меняет только отображение; порог срабатывания считается по сырому `dx`.
- iOS: диагональный/«грязный» свайп не должен обрываться `pointercancel`; при этом настоящий вертикальный скролл не блокируется.

---

### Task 1: Чистые помощники свайпа

**Files:**
- Modify: `app/lib/ui/swipe-back.ts`
- Test: `app/lib/ui/swipe-back.test.ts`

**Interfaces:**
- Produces: `SWIPE_BACK_EDGE_PX = 40`, `SWIPE_BACK_REVERSE_CANCEL_PX = 16`, `SWIPE_BACK_HORIZONTAL_RATIO = 1.25`, `SWIPE_BACK_INDICATOR_MIN_PROGRESS = 0.7`.
- Produces: `swipeBackIndicatorProgress(progress: number): number` — `max(0.7, min(1, progress))`.
- Produces: `didSwipeBackActivate(previous: SwipeBackGesture, next: SwipeBackGesture): boolean`.
- Produces: `shouldPreventSwipeBackTouchMove(gesture: SwipeBackGesture, x: number, y: number): boolean`.
- Changes: `moveSwipeBack` в фазе `active` возвращает `cancelSwipeBack()` при `dx <= -16`.

- [ ] **Step 1: Написать падающие тесты**

Добавить в `app/lib/ui/swipe-back.test.ts` импорты `SWIPE_BACK_REVERSE_CANCEL_PX`, `didSwipeBackActivate`, `shouldPreventSwipeBackTouchMove`, `swipeBackIndicatorProgress` и тесты:

```ts
describe("sticky indicator and reverse cancel", () => {
  it("pins the widened edge zone", () => {
    expect(SWIPE_BACK_EDGE_PX).toBe(40);
  });

  it("keeps the indicator visible once active", () => {
    expect(swipeBackIndicatorProgress(0)).toBe(0.7);
    expect(swipeBackIndicatorProgress(0.4)).toBe(0.7);
    expect(swipeBackIndicatorProgress(0.85)).toBe(0.85);
    expect(swipeBackIndicatorProgress(1)).toBe(1);
  });

  it("reports activation only on the active transition", () => {
    const pending = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(pending, 1, 30, 101);

    expect(didSwipeBackActivate(pending, active)).toBe(true);
    expect(didSwipeBackActivate(active, active)).toBe(false);
    expect(didSwipeBackActivate(pending, pending)).toBe(false);
    expect(didSwipeBackActivate(active, cancelSwipeBack())).toBe(false);
  });

  it("keeps the gesture active on a small return", () => {
    const started = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(started, 1, 90, 101);
    const returned = moveSwipeBack(active, 1, -5, 101);

    expect(returned.phase).toBe("active");
    expect(returned.progress).toBe(0);
  });

  it("cancels after a deliberate reverse swipe", () => {
    const started = startSwipeBack(1, 10, 100, 1000);
    const active = moveSwipeBack(started, 1, 90, 101);

    expect(SWIPE_BACK_REVERSE_CANCEL_PX).toBe(16);
    expect(moveSwipeBack(active, 1, -6, 101).phase).toBe("idle");
  });
});

describe("touchmove scroll guard", () => {
  const started = startSwipeBack(1, 10, 100, 1000);

  it("blocks scrolling for a horizontal pending gesture", () => {
    expect(shouldPreventSwipeBackTouchMove(started, 18, 101)).toBe(true);
    expect(shouldPreventSwipeBackTouchMove(started, 18, 108)).toBe(false);
    expect(shouldPreventSwipeBackTouchMove(started, 8, 100)).toBe(false);
  });

  it("keeps blocking while the active gesture is held", () => {
    const active = moveSwipeBack(started, 1, 90, 101);

    expect(shouldPreventSwipeBackTouchMove(active, 0, 100)).toBe(true);
    expect(shouldPreventSwipeBackTouchMove(active, -6, 100)).toBe(false);
  });

  it("never blocks an idle gesture", () => {
    expect(
      shouldPreventSwipeBackTouchMove(cancelSwipeBack(), 90, 100),
    ).toBe(false);
  });
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/ui/swipe-back.test.ts`
Expected: FAIL — новые именованные экспорты не найдены, `SWIPE_BACK_EDGE_PX` равен 24.

- [ ] **Step 3: Реализовать константы и помощники**

В `app/lib/ui/swipe-back.ts`:

```ts
export const SWIPE_BACK_EDGE_PX = 40;
export const SWIPE_BACK_ACTIVATE_PX = 8;
export const SWIPE_BACK_CANCEL_PX = 12;
export const SWIPE_BACK_REVERSE_CANCEL_PX = 16;
export const SWIPE_BACK_HORIZONTAL_RATIO = 1.25;
export const SWIPE_BACK_PROGRESS_PX = 96;
export const SWIPE_BACK_TRIGGER_PX = 72;
export const SWIPE_BACK_FLICK_PX = 32;
export const SWIPE_BACK_FLICK_VELOCITY = 0.5;
export const SWIPE_BACK_INDICATOR_MIN_PROGRESS = 0.7;
```

Добавить:

```ts
export function swipeBackIndicatorProgress(progress: number): number {
  return Math.max(SWIPE_BACK_INDICATOR_MIN_PROGRESS, Math.min(1, progress));
}

export function didSwipeBackActivate(
  previous: SwipeBackGesture,
  next: SwipeBackGesture,
): boolean {
  return previous.phase !== "active" && next.phase === "active";
}

export function shouldPreventSwipeBackTouchMove(
  gesture: SwipeBackGesture,
  x: number,
  y: number,
): boolean {
  if (gesture.phase === "idle") {
    return false;
  }

  if (gesture.phase === "active") {
    return x - gesture.startX > -SWIPE_BACK_REVERSE_CANCEL_PX;
  }

  const dx = x - gesture.startX;
  const dy = y - gesture.startY;

  return (
    dx >= SWIPE_BACK_ACTIVATE_PX &&
    dx > Math.abs(dy) * SWIPE_BACK_HORIZONTAL_RATIO
  );
}
```

В `moveSwipeBack` заменить `1.25` на `SWIPE_BACK_HORIZONTAL_RATIO`, а в конце активной ветки перед `return { ...gesture, progress: swipeBackProgress(dx) }` добавить:

```ts
  if (dx <= -SWIPE_BACK_REVERSE_CANCEL_PX) {
    return cancelSwipeBack();
  }
```

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/ui/swipe-back.test.ts`
Expected: PASS.

- [ ] **Step 5: Прогнать весь набор и typecheck**

Run: `npm test && npm run typecheck`
Expected: PASS.

---

### Task 2: Липкая плашка, вибрация и touchmove-страж в слое

**Files:**
- Modify: `app/components/layout/swipe-back-layer.tsx`

**Interfaces:**
- Consumes: `didSwipeBackActivate`, `shouldPreventSwipeBackTouchMove`, `swipeBackIndicatorProgress`, `SWIPE_BACK_REVERSE_CANCEL_PX` (поведение из Task 1).
- Produces: `SwipeBackLayer` без изменения публичных props; при активации вызывает `haptics.impact("light")`; отображаемый прогресс — `swipeBackIndicatorProgress(raw)`.

- [ ] **Step 1: Добавить импорты и ref стража**

В импорт из `~/lib/ui/swipe-back` добавить `didSwipeBackActivate`, `shouldPreventSwipeBackTouchMove`, `swipeBackIndicatorProgress`. Рядом с `hideAnimationRef` добавить:

```ts
const detachSwipeScrollGuardRef = useRef<(() => void) | null>(null);
```

- [ ] **Step 2: Реализовать страж внутри основного эффекта**

Перед `isEnabled()` добавить:

```ts
function handleTouchMove(event: TouchEvent): void {
  const gesture = gestureRef.current;

  if (gesture.phase === "idle") {
    return;
  }

  const touch = event.touches[0];

  if (!touch) {
    return;
  }

  if (
    shouldPreventSwipeBackTouchMove(
      gesture,
      touch.clientX,
      touch.clientY,
    )
  ) {
    event.preventDefault();
  }
}

function attachScrollGuard(): void {
  if (detachSwipeScrollGuardRef.current) {
    return;
  }

  document.addEventListener("touchmove", handleTouchMove, {
    passive: false,
  });
  detachSwipeScrollGuardRef.current = () => {
    document.removeEventListener("touchmove", handleTouchMove);
  };
}

function detachScrollGuard(): void {
  detachSwipeScrollGuardRef.current?.();
  detachSwipeScrollGuardRef.current = null;
}
```

- [ ] **Step 3: Подключить страж к жизненному циклу жеста**

В `handlePointerDown`:

- перед сбросом старого жеста вызвать `detachScrollGuard();`;
- после `gestureRef.current = startSwipeBack(...)` вызвать `attachScrollGuard();`.

В `handlePointerMove` заменить блок обновления на:

```ts
const wasActive = gesture.phase === "active";
const next = moveSwipeBack(
  gesture,
  event.pointerId,
  event.clientX,
  event.clientY,
);

gestureRef.current = next;

if (next.phase === "active") {
  stopHideAnimation();

  if (didSwipeBackActivate(gesture, next)) {
    hapticsRef.current.impact("light");
  }

  progress.set(swipeBackIndicatorProgress(next.progress));
} else if (wasActive) {
  detachScrollGuard();
  hideIndicator();
}
```

В `handlePointerUp` перед `hideIndicator()` вызвать `detachScrollGuard();`.
В `handlePointerCancel` и `handleBlur` перед `hideIndicator()` вызвать `detachScrollGuard();`.
В cleanup основного эффекта добавить `detachScrollGuard();` перед снятием DOM-слушателей.

- [ ] **Step 4: Отцеплять страж при смене маршрута**

В эффекте на `location.pathname` после `gestureRef.current = cancelSwipeBack()` добавить:

```ts
detachSwipeScrollGuardRef.current?.();
detachSwipeScrollGuardRef.current = null;
```

- [ ] **Step 5: Проверить сборку и тесты**

Run: `npm test && npm run typecheck && npm run build`
Expected: PASS; SSR-тест `swipe-back-layer.test.ts` по-прежнему не содержит `bg-app-icon-button`.

- [ ] **Step 6: Ручная проверка в Telegram iOS**

Проверить на вложенном экране (`/tasks/:id`): плашка появляется и держится, пока палец на экране; лёгкая вибрация при появлении; возврат пальца к старту не гасит плашку; обратный свайп больше 16px гасит её без навигации; отпускание за порогом возвращает назад с `selection()`; вертикальный скролл из левой 40px-зоны работает; диагональный свайп не обрывается. Записать результат в отчёт.

---

### Task 3: Документация

**Files:**
- Modify: `docs/agents/features/swipe-back.md`
- Modify: `docs/agents/qa.md` (раздел «Свайп назад», строка ~506)
- Modify: `docs/specs/2026-11-17-swipe-back/spec.md`
- Modify: `frontend/AGENTS.md` (инвариант свайпа в разделе 3)

**Interfaces:**
- Consumes: значения и поведение из Task 1 и Task 2.
- Produces: документация без расхождений с кодом.

- [ ] **Step 1: Обновить `docs/agents/features/swipe-back.md`**

- Вступление: стартовая зона — 40px.
- «Когда работает»: `clientX <= SWIPE_BACK_EDGE_PX` (40px).
- Добавить раздел «Липкость и отмена»: отображаемый прогресс `max(0.7, dx/96)`; плашка не гаснет до отпускания; `dx <= -16px` — отмена без навигации; `pointercancel`, `blur`, смена пути и unmount гасят плашку.
- «Возврат»: `haptics.impact("light")` на `pending → active`; `haptics.selection()` на успешном возврате.
- Добавить раздел «iOS и скролл»: причина (`pointercancel` при диагональном свайпе), непассивный `touchmove`-страж, `preventDefault` только по `shouldPreventSwipeBackTouchMove`, снятие стража.
- Таблица порогов: обновить `SWIPE_BACK_EDGE_PX` до 40; добавить `SWIPE_BACK_REVERSE_CANCEL_PX` 16, `SWIPE_BACK_HORIZONTAL_RATIO` 1.25, `SWIPE_BACK_INDICATOR_MIN_PROGRESS` 0.7.
- «Ограничения»: заменить 24px на 40px; отметить, что системный жест у самой кромки всё ещё может перехватить касание.
- «Проверки»: перечислить новые тесты (`reverse cancel`, `touchmove guard`, `activation`, `sticky progress`).

- [ ] **Step 2: Обновить `docs/agents/qa.md`**

В раздел «Свайп назад» добавить проверки:

- плашка не гаснет, пока палец на экране, в том числе при возврате к точке старта;
- обратный свайп больше 16px отменяет жест без навигации;
- при появлении — лёгкая вибрация, при успешном возврате — `selection`;
- вертикальный скролл и тапы в левой 40px-зоне работают;
- на iOS диагональный/«грязный» свайп не пропадает на середине;
- стартовая зона 40px.

- [ ] **Step 3: Обновить спеку `docs/specs/2026-11-17-swipe-back/spec.md`**

- Термины и FR-1: зона 40px.
- FR-2: sticky-прогресс, обратная отмена `-16px`, `touchmove`-страж.
- FR-3: `impact("light")` при активации.
- FR-4: минимум opacity 0.7.
- Раздел 5: новые константы и значения.
- Сценарии 1–4: липкость, вибрация, обратная отмена.
- Убрать утверждение «`preventDefault` не вызывается»; описать исключение для `touchmove`.

- [ ] **Step 4: Обновить инвариант в `frontend/AGENTS.md`**

В bullet про свайп добавить: зона 40px; после активации плашка липкая (прогресс не ниже 0.7); отмена обратным свайпом `-16px`; `impact("light")` при активации; непассивный `touchmove` с `preventDefault` только для горизонтального/активного жеста.

- [ ] **Step 5: Финальная проверка**

Run: `npm test && npm run typecheck && npm run build`
Expected: PASS.

Run: `rg -n "24px|preventDefault не вызывается" docs/agents/features/swipe-back.md docs/specs/2026-11-17-swipe-back/spec.md`
Expected: нет устаревших упоминаний зоны 24px и старого поведения `preventDefault` (кроме исторических частей, если решено их оставить).
