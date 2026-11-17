# Calendar Month Swipe Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Переключение месяца в общем `Calendar` горизонтальным свайпом: влево — следующий, вправо — предыдущий.

**Architecture:** Чистый helper `calendar-swipe.ts` (порог/флик/горизонтальная доминанта + учёт границ), `Calendar` запоминает touch/pen-pointer на `pointerdown` и на `pointerup` вызывает существующий `goToMonth`. Вертикальный скролл, тапы, стрелки и анимация не меняются.

**Tech Stack:** React 19, TypeScript strict, Motion, Vitest (node), Tailwind CSS 4.

**Spec:** `docs/superpowers/specs/2026-11-17-calendar-month-swipe-design.md`

## Global Constraints

- Новые зависимости не добавлять.
- Свайп только для `pointerType` `touch`/`pen`; мышь и клавиатуру не перехватывать.
- Тесты — Vitest в среде node; jsdom и Testing Library не использовать, компоненты — через `renderToStaticMarkup`.
- Внешний вид, ARIA-разметка, выбор дня, `AnimatePresence` и кнопки-стрелки не меняются.
- `preventDefault` не вызывать; вертикальный скролл шторки должен работать.
- Не коммитить без явной просьбы пользователя.
- Проверки перед завершением: `npm test`, `npm run typecheck`, `npm run build`.

## Review Focus

- **Вертикальный/диагональный жест на календаре:** шторка скроллится, месяц не переключается; `pointercancel` не оставляет залипшее состояние. Покрыто тестами helper на вертикальную доминанту и нулевой/большой `elapsedMs`.
- **Границы `minDate`/`maxDate`:** свайп на границе ничего не делает, стрелки остаются disabled. Покрыто тестами `resolveCalendarMonthSwipe`.
- **Тап по дню:** обычный тап и тап после жеста выбирают день, свайп не «съедает» клик. Ручная проверка в Telegram (DOM-тестов нет).
- **Быстрые повторные свайпы:** месяц не застревает, нет пустой сетки и наложения месяцев. Ручная проверка (анимация и `AnimatePresence`).
- **Мышь и клавиатура:** drag мышью не переключает месяц, стрелки и Enter работают. SSR-тест фиксирует кнопки и `touch-pan-y`; поведение мыши — ручная проверка.

---

### Task 1: Helper свайпа месяца

**Files:**
- Create: `app/lib/ui/calendar-swipe.ts`
- Test: `app/lib/ui/calendar-swipe.test.ts`

**Interfaces:**
- Produces:
  - `CALENDAR_SWIPE_TRIGGER_PX: 40`
  - `CALENDAR_SWIPE_FLICK_PX: 20`
  - `CALENDAR_SWIPE_FLICK_VELOCITY: 0.35`
  - `CALENDAR_SWIPE_HORIZONTAL_RATIO: 1.25`
  - `getCalendarSwipeDirection(dx: number, dy: number, elapsedMs: number): -1 | 1 | null`
  - `resolveCalendarMonthSwipe(direction: -1 | 1 | null, canGoPrevious: boolean, canGoNext: boolean): -1 | 1 | null`

- [ ] **Step 1: Написать падающие тесты**

Создать `app/lib/ui/calendar-swipe.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import {
  CALENDAR_SWIPE_FLICK_PX,
  CALENDAR_SWIPE_TRIGGER_PX,
  getCalendarSwipeDirection,
  resolveCalendarMonthSwipe,
} from "./calendar-swipe";

describe("getCalendarSwipeDirection", () => {
  it("returns next month for a left swipe beyond the distance threshold", () => {
    expect(
      getCalendarSwipeDirection(-CALENDAR_SWIPE_TRIGGER_PX, 0, 500),
    ).toBe(1);
  });

  it("returns previous month for a right swipe beyond the distance threshold", () => {
    expect(getCalendarSwipeDirection(CALENDAR_SWIPE_TRIGGER_PX, 0, 500)).toBe(
      -1,
    );
  });

  it("returns null below the distance and flick thresholds", () => {
    expect(
      getCalendarSwipeDirection(-(CALENDAR_SWIPE_FLICK_PX - 1), 0, 10),
    ).toBeNull();
  });

  it("triggers on a short fast flick", () => {
    expect(getCalendarSwipeDirection(-CALENDAR_SWIPE_FLICK_PX, 0, 40)).toBe(1);
  });

  it("returns null for a slow short drag", () => {
    expect(
      getCalendarSwipeDirection(-(CALENDAR_SWIPE_TRIGGER_PX - 1), 0, 5000),
    ).toBeNull();
  });

  it("returns null when vertical movement dominates", () => {
    expect(
      getCalendarSwipeDirection(-CALENDAR_SWIPE_TRIGGER_PX, 40, 500),
    ).toBeNull();
  });

  it("treats zero elapsed time as one millisecond", () => {
    expect(getCalendarSwipeDirection(-CALENDAR_SWIPE_FLICK_PX, 0, 0)).toBe(1);
  });
});

describe("resolveCalendarMonthSwipe", () => {
  it("passes the swipe through when the target month exists", () => {
    expect(resolveCalendarMonthSwipe(1, true, true)).toBe(1);
    expect(resolveCalendarMonthSwipe(-1, true, true)).toBe(-1);
  });

  it("blocks the next month at the maximum bound", () => {
    expect(resolveCalendarMonthSwipe(1, true, false)).toBeNull();
  });

  it("blocks the previous month at the minimum bound", () => {
    expect(resolveCalendarMonthSwipe(-1, false, true)).toBeNull();
  });

  it("passes null through", () => {
    expect(resolveCalendarMonthSwipe(null, true, true)).toBeNull();
  });
});
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `npx vitest run app/lib/ui/calendar-swipe.test.ts`
Expected: FAIL — модуль `./calendar-swipe` не найден.

- [ ] **Step 3: Реализовать helper**

Создать `app/lib/ui/calendar-swipe.ts` с экспортами из Interfaces. Поведение:

- `getCalendarSwipeDirection`: `distance = Math.abs(dx)`; вернуть `null`, если `distance < CALENDAR_SWIPE_FLICK_PX` или `distance <= Math.abs(dy) * CALENDAR_SWIPE_HORIZONTAL_RATIO`; жест сработал, если `distance >= CALENDAR_SWIPE_TRIGGER_PX` или `distance / Math.max(elapsedMs, 1) >= CALENDAR_SWIPE_FLICK_VELOCITY`; направление: `dx < 0` → `1` (следующий месяц), иначе `-1`.
- `resolveCalendarMonthSwipe`: `1` вернуть только при `canGoNext`, `-1` — только при `canGoPrevious`, иначе `null`.

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/lib/ui/calendar-swipe.test.ts`
Expected: PASS.

---

### Task 2: Подключить жест к `Calendar`

**Files:**
- Modify: `app/components/tasks/quick-add/calendar.tsx`
- Test: `app/components/tasks/quick-add/calendar.test.ts`

**Interfaces:**
- Consumes: `getCalendarSwipeDirection`, `resolveCalendarMonthSwipe` из Task 1.
- Produces: `Calendar` без изменения публичного `CalendarProps`.

- [ ] **Step 1: Написать падающий SSR-тест**

В `app/components/tasks/quick-add/calendar.test.ts` в тест «renders a single month grid inside an overflow-hidden wrapper» добавить проверку:

```ts
expect(html).toContain("touch-pan-y");
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `npx vitest run app/components/tasks/quick-add/calendar.test.ts`
Expected: FAIL — в разметке нет `touch-pan-y`.

- [ ] **Step 3: Реализовать жест**

В `app/components/tasks/quick-add/calendar.tsx`:

1. Импортировать `PointerEvent as ReactPointerEvent` из `react` (рядом с `ReactElement`) и helper из Task 1.
2. Добавить интерфейс и ref:

```ts
interface CalendarSwipeGesture {
  pointerId: number;
  startX: number;
  startY: number;
  startedAt: number;
}
```

```ts
const swipeGestureRef = useRef<CalendarSwipeGesture | null>(null);
```

3. Обработчики (рядом с `goToMonth`):

```ts
function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
  if (
    !event.isPrimary ||
    (event.pointerType !== "touch" && event.pointerType !== "pen")
  ) {
    return;
  }

  swipeGestureRef.current = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    startedAt: performance.now(),
  };
}

function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>) {
  const gesture = swipeGestureRef.current;

  if (!gesture || gesture.pointerId !== event.pointerId) {
    return;
  }

  swipeGestureRef.current = null;

  const delta = resolveCalendarMonthSwipe(
    getCalendarSwipeDirection(
      event.clientX - gesture.startX,
      event.clientY - gesture.startY,
      performance.now() - gesture.startedAt,
    ),
    canGoPrevious,
    canGoNext,
  );

  if (delta !== null) {
    goToMonth(delta);
  }
}

function handlePointerCancel(event: ReactPointerEvent<HTMLDivElement>) {
  if (swipeGestureRef.current?.pointerId === event.pointerId) {
    swipeGestureRef.current = null;
  }
}

function handlePointerLeave() {
  swipeGestureRef.current = null;
}
```

4. На внешней обёртке сетки (`div` с `relative mt-4 overflow-hidden`): добавить класс `touch-pan-y` и пропсы `onPointerCancel`, `onPointerDown`, `onPointerLeave`, `onPointerUp` с обработчиками выше. Внутренние `motion.div`, `AnimatePresence`, сетку, кнопки и ARIA не менять.

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `npx vitest run app/components/tasks/quick-add/calendar.test.ts`
Expected: PASS.

- [ ] **Step 5: Прогнать полный набор тестов**

Run: `npm test`
Expected: все тесты PASS.

- [ ] **Step 6: Проверить типы**

Run: `npm run typecheck`
Expected: без ошибок.

---

### Task 3: Документация и финальная проверка

**Files:**
- Modify: `docs/agents/features/quick-add.md`
- Modify: `docs/agents/features/task-scheduling.md`
- Modify: `docs/agents/features/search.md`
- Modify: `docs/agents/qa.md`

**Interfaces:**
- Consumes: поведение из Task 2.

- [ ] **Step 1: Обновить `quick-add.md`**

В `docs/agents/features/quick-add.md` в пункте про строку даты добавить: свайп по сетке календаря влево/вправо переключает месяц (влево — следующий, вправо — предыдущий) с учётом `minDate`/`maxDate`.

- [ ] **Step 2: Обновить `task-scheduling.md`**

В `docs/agents/features/task-scheduling.md` в абзаце про раскрытие календарей и смену месяца добавить: месяц можно переключить горизонтальным свайпом по сетке; жест не срабатывает на границах `minDate`/`maxDate` и не мешает вертикальному скроллу.

- [ ] **Step 3: Обновить `search.md`**

В `docs/agents/features/search.md` в абзаце про шаг даты добавить: в календаре даты месяц переключается свайпом влево/вправо.

- [ ] **Step 4: Обновить ручной чеклист `qa.md`**

В `docs/agents/qa.md` в разделе «Шторка „Дата и время задачи“» (рядом с пунктом про календари срока/дедлайна/окончания) добавить проверки:

- свайп по сетке влево/вправо переключает месяц с той же анимацией, что стрелки;
- на границах `minDate`/`maxDate` свайп ничего не делает;
- вертикальный скролл шторки, начатый на календаре, не переключает месяц;
- тап по дню после жеста выбирает именно этот день;
- при `prefers-reduced-motion` месяц меняется мгновенно.

В разделе быстрого создания (пункт «Шаг „Дата и время“») добавить аналогичную проверку свайпа по календарю.

- [ ] **Step 5: Прогнать полный набор тестов**

Run: `npm test`
Expected: все тесты PASS.

- [ ] **Step 6: Проверить типы**

Run: `npm run typecheck`
Expected: без ошибок.

- [ ] **Step 7: Проверить production-сборку**

Run: `npm run build`
Expected: сборка завершилась успешно.

- [ ] **Step 8: Ручная проверка в Telegram**

Проверить на touch-устройстве: свайп в обе стороны в календарях быстрого создания, срока, дедлайна, окончания повтора и фильтра даты; вертикальный скролл шторки; тапы по дням; границы `minDate`/`maxDate`; reduced motion. Мышь на десктопе не должна переключать месяц.
