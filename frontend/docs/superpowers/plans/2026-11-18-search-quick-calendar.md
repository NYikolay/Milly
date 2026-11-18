# Search Quick Calendar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Привести `/tasks/search` к фреймам `f845cb3d`/`ba83d520`: добавить горизонтальный быстрый календарь с мгновенным фильтром по дате, убрать заголовок экрана и чип календаря из фильтров, обновить поле поиска, чипы, заголовок дня и пустую карточку.

**Architecture:** Новый презентационный `QuickCalendar` (`app/components/tasks/search/quick-calendar.tsx`) строит ленту из чистых helper-ов (`app/lib/tasks/quick-calendar.ts`) и переиспользует существующую шторку `DateFilterStep`. Маршрут применяет дату через существующий reducer-action `patchAll`, поэтому API, кеш и пагинация не меняются.

**Tech Stack:** React 19, TypeScript strict, React Router 8, Tailwind CSS 4, Motion, Vitest (`renderToStaticMarkup`, среда node).

**Spec:** `docs/specs/2026-11-18-search-quick-calendar/spec.md`

## Global Constraints

- Не менять API, `TaskListQuery`, React Query-ключи, пагинацию, `keepPreviousData`, `shouldLoadNextPage`, кеш и инвалидации.
- Дата остаётся серверным фильтром `SearchTaskFilters.date`; `null` = все дни. Применение даты — через `dispatchFilters({ type: "patchAll", patch: { date } })`.
- Не менять поведение `SearchFiltersSheet`, `DateFilterStep`, `Calendar`, свайп месяца и другие экраны.
- `SearchField` с `variant="track"` (шторки проектов/меток) не меняется; меняется только `stroke` на `/tasks/search`.
- `OptionChip` используется только в панели фильтров поиска; текстовые чипы — radius `28px`/`12px`, иконочный — круг `50px`.
- Только Tailwind CSS 4 и токены `app-*`; без `dark:` и светлой темы. Тени — единственное исключение, значения из Figma.
- Горизонтальный скролл — `touch-pan-x`, скрытый scrollbar, без `preventDefault`; вертикальный скролл страницы не ломается.
- Уважать `prefers-reduced-motion`: автоскролл без плавности, переходы отключены.
- Новых зависимостей, jsdom и Testing Library нет. Компоненты тестируются через `renderToStaticMarkup`.
- SDD: локальный коммит на каждую задачу; push/PR не делать.
- Финальная проверка: `npm test`, `npm run typecheck`, `npm run build`, SSR-проверка `/tasks/search`.
- Известные падения baseline (не связаны с фичей, не чинить): `reminder-widget.test.ts` из-за отсутствующего `frontend/reminder-widget.html`, `bottom-navigation.test.ts` и `app-error-page.test.ts` из-за устаревшего «Воркспейсы».

## Review Focus

- **Дата на границе месяца и вне окна 90 дней:** выбранная через модалку дата есть в ленте, подсвечена, лента прокручивается к ней; подпись месяца соответствует первой видимой плашке. Покрыто тестами `buildQuickCalendarDates`, `getQuickCalendarAnchorIndex`, SSR-тестом компонента.
- **Повторный тап по активной дате:** фильтр снимается (`date: null`), бейдж «Все фильтры» остаётся `0`, возвращаются все дни. Покрыто `resolveQuickCalendarDate`, тестом reducer и тестом маршрута на haptic.
- **320px и длинная лента:** карточка не выходит за экран, месяц и кнопка «Календарь» не наезжают друг на друга, последняя плашка обрезана, правый градиент исчезает в конце. Проверка вручную + SSR-классы.
- **SSR/hydration:** скелетон `/tasks/search` не содержит дат, «Календарь», «Все фильтры», названий задач; `QuickCalendar` не обращается к `window` при рендере. Проверка `curl` + `search-tasks-page-skeleton.test.ts`.
- **Reduced motion:** автоскролл без `smooth`, переходы плашек и градиента отключены. Ручная проверка в Telegram.
- **Связка с модалкой:** «Календарь» открывает шаг даты с текущей датой; «Все дни»/«Готово»/закрытие без применения не меняют `applied.date` неожиданно. Покрыто существующими тестами `date-filter-step`/`search-filters-sheet` + ручная проверка.

---

### Task 1: Чистые date-helpers и лента дат

**Files:**
- Modify: `app/lib/tasks/date-time.ts`
- Create: `app/lib/tasks/quick-calendar.ts`
- Test: `app/lib/tasks/date-time.test.ts`
- Test: `app/lib/tasks/quick-calendar.test.ts`

**Interfaces:**
- Produces:
  - `formatQuickCalendarMonthTitle(date: string): string` — `"Февраль, 2026"`.
  - `formatQuickCalendarWeekday(date: string): string` — `"Пн."`, `"Вт."`, … `"Вс."`.
  - `formatSearchDayLabel(date: string): string` — `"Задачи на DD.MM.YYYY"` (перенесено из Task 5).
  - `QUICK_CALENDAR_DAYS = 90`
  - `QUICK_CALENDAR_PILL_WIDTH = 56`
  - `QUICK_CALENDAR_GAP = 10`
  - `QUICK_CALENDAR_PITCH = 66`
  - `buildQuickCalendarDates(today: string, selectedDate: string | null): string[]`
  - `resolveQuickCalendarDate(current: string | null, tapped: string): string | null`
  - `getQuickCalendarAnchorIndex(scrollLeft: number): number`
  - `shouldShowQuickCalendarRightFade(state: { scrollLeft: number; clientWidth: number; scrollWidth: number }): boolean`

- [ ] **Step 1: Написать падающие тесты форматтеров**

В `app/lib/tasks/date-time.test.ts` добавить новые функции в импорт из `./date-time` и блок:

```ts
describe("quick calendar formatters", () => {
  it("formats the month with a comma and year", () => {
    expect(formatQuickCalendarMonthTitle("2026-02-06")).toBe("Февраль, 2026");
  });

  it("formats short weekdays with a period", () => {
    expect(formatQuickCalendarWeekday("2026-11-16")).toBe("Пн.");
    expect(formatQuickCalendarWeekday("2026-11-22")).toBe("Вс.");
  });
});
```

В существующем блоке `formatSearchDayLabel` заменить ожидания «Сегодня»/«Завтра» на `Задачи на 16.11.2026`/`Задачи на 17.11.2026` и вызывать функцию с одним аргументом.

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/date-time.test.ts`
Expected: FAIL — функции не экспортированы.

- [ ] **Step 3: Реализовать форматтеры**

В `app/lib/tasks/date-time.ts` рядом с `formatMonthTitle` добавить:

- `formatQuickCalendarMonthTitle(date)` — разобрать дату существующим `parseDate`, вернуть `${MONTH_TITLES[month - 1] ?? ""}, ${year}`.
- `formatQuickCalendarWeekday(date)` — массив `["Вс.", "Пн.", "Вт.", "Ср.", "Чт.", "Пт.", "Сб."]`, индекс `new Date(Date.UTC(year, month - 1, day)).getUTCDay()`.
- `formatSearchDayLabel(date)` — без параметра `today`, вернуть `Задачи на ${formatNumericDate(date)}`.

- [ ] **Step 4: Написать падающие тесты ленты**

Создать `app/lib/tasks/quick-calendar.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { addDays } from "./date-time";
import {
  QUICK_CALENDAR_DAYS,
  buildQuickCalendarDates,
  getQuickCalendarAnchorIndex,
  resolveQuickCalendarDate,
  shouldShowQuickCalendarRightFade,
} from "./quick-calendar";

describe("buildQuickCalendarDates", () => {
  it("builds today plus 90 days inclusive", () => {
    const dates = buildQuickCalendarDates("2026-11-18", null);

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 1);
    expect(dates[0]).toBe("2026-11-18");
    expect(dates.at(-1)).toBe(addDays("2026-11-18", QUICK_CALENDAR_DAYS));
  });

  it("keeps an in-range selected date exactly once", () => {
    const dates = buildQuickCalendarDates("2026-11-18", "2026-11-20");

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 1);
    expect(dates.filter((date) => date === "2026-11-20")).toHaveLength(1);
  });

  it("prepends a selected date before today", () => {
    const dates = buildQuickCalendarDates("2026-11-18", "2026-11-17");

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 2);
    expect(dates[0]).toBe("2026-11-17");
    expect(dates[1]).toBe("2026-11-18");
  });

  it("appends a selected date after the window", () => {
    const dates = buildQuickCalendarDates("2026-11-18", "2027-03-01");

    expect(dates).toHaveLength(QUICK_CALENDAR_DAYS + 2);
    expect(dates.at(-1)).toBe("2027-03-01");
  });
});

describe("resolveQuickCalendarDate", () => {
  it("selects a new date", () => {
    expect(resolveQuickCalendarDate(null, "2026-11-20")).toBe("2026-11-20");
  });

  it("clears the same date", () => {
    expect(resolveQuickCalendarDate("2026-11-20", "2026-11-20")).toBeNull();
  });

  it("switches to another date", () => {
    expect(resolveQuickCalendarDate("2026-11-20", "2026-11-21")).toBe(
      "2026-11-21",
    );
  });
});

describe("getQuickCalendarAnchorIndex", () => {
  it("finds the first fully visible pill", () => {
    expect(getQuickCalendarAnchorIndex(0)).toBe(0);
    expect(getQuickCalendarAnchorIndex(65)).toBe(1);
    expect(getQuickCalendarAnchorIndex(66)).toBe(1);
    expect(getQuickCalendarAnchorIndex(67)).toBe(2);
  });
});

describe("shouldShowQuickCalendarRightFade", () => {
  it("shows the fade while content remains to the right", () => {
    expect(
      shouldShowQuickCalendarRightFade({
        scrollLeft: 0,
        clientWidth: 350,
        scrollWidth: 6000,
      }),
    ).toBe(true);
  });

  it("hides the fade at the end", () => {
    expect(
      shouldShowQuickCalendarRightFade({
        scrollLeft: 5650,
        clientWidth: 350,
        scrollWidth: 6000,
      }),
    ).toBe(false);
  });
});
```

- [ ] **Step 5: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/quick-calendar.test.ts`
Expected: FAIL — модуль не найден.

- [ ] **Step 6: Реализовать `quick-calendar.ts`**

Правила:

- `buildQuickCalendarDates`: 91 дата `today + 0..90` через существующий `addDays`; если `selectedDate !== null` и его нет в списке — добавить и отсортировать строки по возрастанию (ISO-даты сравниваются лексикографически).
- `resolveQuickCalendarDate`: `current === tapped ? null : tapped`.
- `getQuickCalendarAnchorIndex`: `Math.max(0, Math.ceil(scrollLeft / QUICK_CALENDAR_PITCH))`.
- `shouldShowQuickCalendarRightFade`: `scrollLeft + clientWidth < scrollWidth - 1`.

- [ ] **Step 7: Запустить тесты**

Run: `npx vitest run app/lib/tasks/date-time.test.ts app/lib/tasks/quick-calendar.test.ts`
Expected: PASS.

---

### Task 2: Компонент `QuickCalendar`

**Files:**
- Create: `app/assets/icons/calendar-task.svg`
- Create: `app/components/tasks/search/quick-calendar.tsx`
- Test: `app/components/tasks/search/quick-calendar.test.ts`

**Interfaces:**
- Consumes: всё из Task 1, `AssetIcon`, `useReducedMotion` из `motion/react`.
- Produces:

```ts
export interface QuickCalendarProps {
  today: string;
  selectedDate: string | null;
  onSelectDate: (date: string) => void;
  onOpenCalendar: () => void;
}
```

- [ ] **Step 1: Добавить иконку**

Создать `app/assets/icons/calendar-task.svg` — 24×24, `fill="none"`, календарь с галочкой (тонкие stroke-линии, `stroke="black"`; цвет задаётся через `AssetIcon`/`currentColor`). Основа — существующий `calendar.svg`; внутренний «циферблат» заменить на галочку `M9 14.5l2.2 2 4.3-4.5`.

- [ ] **Step 2: Написать падающие SSR-тесты**

Создать `app/components/tasks/search/quick-calendar.test.ts`:

```ts
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { QuickCalendar } from "./quick-calendar";

function render(selectedDate: string | null = null): string {
  return renderToStaticMarkup(
    createElement(QuickCalendar, {
      today: "2026-11-18",
      selectedDate,
      onSelectDate: vi.fn(),
      onOpenCalendar: vi.fn(),
    }),
  );
}

describe("QuickCalendar", () => {
  it("renders the Figma card shell, dates and month row", () => {
    const html = render();

    expect(html).toContain("rounded-[28px] bg-app-card");
    expect(html).toContain("Ноябрь, 2026");
    expect(html).toContain("Ср.");
    expect(html).toContain("Календарь");
    expect(html).toContain('aria-haspopup="dialog"');
    expect(html).toContain("calendar-task.svg");
    expect(html).toContain("calendar.svg");
    expect(html).toContain("touch-pan-x");
    expect(html).toContain("[scrollbar-width:none]");
    expect(html).toContain("bg-gradient-to-l");
    expect(html.match(/aria-pressed="false"/g)?.length).toBe(91);
    expect(html).not.toContain('aria-pressed="true"');
  });

  it("marks exactly one selected date", () => {
    const html = render("2026-11-20");

    expect(html.match(/aria-pressed="true"/g)?.length).toBe(1);
    expect(html).toContain("bg-app-accent/15");
    expect(html).toContain("border-app-accent");
    expect(html).toContain('data-date="2026-11-20"');
  });

  it("includes a selected date outside the 90-day window", () => {
    const html = render("2026-11-17");

    expect(html.match(/aria-pressed="true"/g)?.length).toBe(1);
    expect(html.indexOf('data-date="2026-11-17"')).toBeLessThan(
      html.indexOf('data-date="2026-11-18"'),
    );
    expect(html.match(/aria-pressed="false"/g)?.length).toBe(91);
  });
});
```

- [ ] **Step 3: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/search/quick-calendar.test.ts`
Expected: FAIL — модуль не найден.

- [ ] **Step 4: Реализовать `QuickCalendar`**

Структура и значения:

- `section` с `aria-label="Быстрый календарь"`, `relative overflow-hidden rounded-[28px] bg-app-card px-[15px] pt-[15px] pb-[15px] shadow-[0_0_33px_13px_rgba(56,56,56,0.25)]`.
- Скролл-контейнер: `-mx-[15px] flex touch-pan-x gap-[10px] overflow-x-auto px-[15px] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden`; `onScroll` обновляет месяц и видимость градиента.
- Плашка `button type="button"` с `data-date`, `aria-pressed`, `aria-label={formatScheduleDate(date)}`:
  - общие: `flex h-[62px] w-[56px] shrink-0 flex-col items-center justify-center gap-[2px] rounded-[18px] border transition-[background-color,border-color,transform] duration-200 active:scale-[0.96] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent motion-reduce:transition-none motion-reduce:active:scale-100`;
  - активная: `border-app-accent bg-app-accent/15`;
  - неактивная: `border-app-stroke/50 bg-app-stroke/40`;
  - обе: `shadow-[0_0_4px_1px_rgba(56,56,56,0.25)]`.
- Число дня: `text-[16px] font-semibold leading-none text-app-text`, значение `Number(date.slice(8, 10))`.
- День недели: `text-[13px] leading-[1.4] text-app-accent`, значение `formatQuickCalendarWeekday(date)`.
- Правый градиент: `pointer-events-none absolute right-0 top-[15px] h-[62px] w-10 bg-gradient-to-l from-app-card via-app-card/80 to-transparent transition-opacity duration-200 motion-reduce:transition-none`, рендерить при `rightFade`, `aria-hidden="true"`.
- Ряд месяца: `mt-[15px] flex h-[21px] items-center justify-between gap-[10px]` (горизонтальный отступ уже даёт padding карточки).
  - Слева: `AssetIcon src={calendarTaskIcon} className="size-[21px] text-app-text-secondary"` + `span` `text-[16px] leading-[1.3] text-app-text-secondary`.
  - Справа: `button` «Календарь» с `aria-haspopup="dialog"`, `relative inline-flex h-[21px] items-center gap-[5px] text-[16px] leading-[1.3] text-app-accent active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent` и расширенной областью нажатия `before:absolute before:-inset-x-[5px] before:-inset-y-[12px] before:content-['']`; внутри `AssetIcon src={calendarIcon} className="size-5"`.
- Состояние: `dates = buildQuickCalendarDates(today, selectedDate)`; `activeIndex = selectedDate === null ? null : dates.indexOf(selectedDate)`; `monthIndex` инициализировать `0`; `rightFade` инициализировать `true`.
- `useEffect` на `[selectedDate]`: `scrollRef.current?.scrollTo({ left: Math.max(0, activeIndex ?? 0) * QUICK_CALENDAR_PITCH, behavior: reduceMotion ? "auto" : "smooth" })`.
- `useEffect` на монтирование: обновить `rightFade` по `scrollWidth/clientWidth/scrollLeft`; при наличии `ResizeObserver` подписаться на контейнер, cleanup обязателен.
- `onScroll`: `monthIndex = Math.min(dates.length - 1, getQuickCalendarAnchorIndex(scrollLeft))`; `rightFade = shouldShowQuickCalendarRightFade(...)`; месячный текст — `formatQuickCalendarMonthTitle(dates[monthIndex])`.
- Нажатие плашки: `onSelectDate(date)`; нажатие «Календарь»: `onOpenCalendar()`. Haptics остаются в маршруте.

- [ ] **Step 5: Запустить тесты**

Run: `npx vitest run app/components/tasks/search/quick-calendar.test.ts`
Expected: PASS.

---

### Task 3: Интеграция в маршрут, панель фильтров и `OptionChip`

**Files:**
- Modify: `app/routes/task-search.tsx`
- Modify: `app/components/tasks/search/search-filter-bar.tsx`
- Modify: `app/components/ui/option-chip.tsx`
- Delete: `app/components/tasks/search/search-header.tsx`
- Delete: `app/components/tasks/search/search-header.test.ts`
- Test: `app/routes/task-search.test.ts`
- Test: `app/components/tasks/search/search-filter-bar.test.ts`
- Test: `app/components/ui/option-chip.test.ts`

**Interfaces:**
- Consumes: `QuickCalendarProps` из Task 2, `resolveQuickCalendarDate` из Task 1.
- Produces `SearchFilterBarProps` без `activeDate`/`onOpenDate`:

```ts
export interface SearchFilterBarProps {
  activeFilterCount: number;
  activePriority: boolean;
  activeProject: boolean;
  activeRecurrence: boolean;
  onOpenAll: () => void;
  onOpenPriority: () => void;
  onOpenProject: () => void;
  onOpenRecurrence: () => void;
}
```

- [ ] **Step 1: Обновить тесты `OptionChip`**

В `option-chip.test.ts`:

- в тесте с `label` добавить `expect(html).toContain("rounded-[28px]")`, `expect(html).toContain("text-[12px]")`, `expect(html).not.toContain("rounded-[50px]")`;
- в тесте иконочного чипа добавить `expect(html).toContain("rounded-[50px]")`, `expect(html).not.toContain("rounded-[28px]")`.

- [ ] **Step 2: Обновить тесты панели фильтров**

В `search-filter-bar.test.ts`:

- убрать `activeDate`/`onOpenDate` из `RenderOptions` и `render`;
- переименовать тест в «renders four enabled filter buttons in the Figma order»;
- ожидать «Все фильтры», «По приоритету», «Проект», «Периодичность»; не ожидать «Фильтр по дате» и `calendar.svg`; `aria-haspopup="dialog"` — 4;
- удалить тест «renders the active date icon»;
- добавить проверку, что иконка «Все фильтры» имеет `size-[18px]`.

- [ ] **Step 3: Обновить тесты маршрута**

В `app/routes/task-search.test.ts`:

- убрать мок `search-header` и ожидания `HEADER` из всех тестов;
- добавить в `routeState` поле `quickCalendar` и мок:

```ts
interface QuickCalendarCapture {
  today: string;
  selectedDate: string | null;
  onSelectDate: (date: string) => void;
  onOpenCalendar: () => void;
}

vi.mock("~/components/tasks/search/quick-calendar", () => ({
  QuickCalendar: (props: QuickCalendarCapture) => {
    routeState.quickCalendar = props;
    return createElement("div", null, "QUICK_CALENDAR");
  },
}));
```

- в `SearchResultsCapture` пока оставить `today` (Task 5 удалит его вместе с реальным пропсом); в моке `SearchResults` вызывать `formatSearchDayLabel(group.date)` (один аргумент, сигнатура уже обновлена в Task 1);
- в `FilterBarProps` убрать `activeDate`; все `toEqual`-объекты обновить без него;
- заменить ожидания «Сегодня»/«Завтра» на `formatSearchDayLabel(currentToday())`/`formatSearchDayLabel(dayOffset(1))`; добавить `formatSearchDayLabel` в импорт из `~/lib/tasks/date-time` рядом с `formatZonedToday`;
- добавить тесты:

```ts
it("passes today and the applied date to the quick calendar", () => {
  const html = render();

  expect(html).toContain("QUICK_CALENDAR");
  expect(routeState.quickCalendar?.today).toBe(currentToday());
  expect(routeState.quickCalendar?.selectedDate).toBeNull();
});

it("applies a date from the quick calendar with a selection haptic", () => {
  render();

  routeState.quickCalendar?.onSelectDate("2026-11-20");
  expect(telegramHaptics.selection).toHaveBeenCalledTimes(1);
});

it("opens the date filter from the quick calendar", () => {
  render();

  routeState.quickCalendar?.onOpenCalendar();
  expect(telegramHaptics.selection).toHaveBeenCalledTimes(1);
});
```

> Проверка самого `patchAll`/снятия даты — в Task 4 (`resolveQuickCalendarDate` и reducer), потому что `renderToStaticMarkup` не сохраняет состояние между вызовами.

- [ ] **Step 4: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/ui/option-chip.test.ts app/components/tasks/search/search-filter-bar.test.ts app/routes/task-search.test.ts`
Expected: FAIL на новых/удалённых пропсах и классах.

- [ ] **Step 5: Обновить `OptionChip`**

В `option-chip.tsx`:

- убрать `rounded-[50px] text-[13px]` из общей строки;
- для текстового чипа: `rounded-[28px] px-[10px] text-[12px]`;
- для иконочного: `w-[45px] justify-center rounded-[50px] px-0`;
- остальные классы, ARIA и поведение не менять.

- [ ] **Step 6: Убрать чип даты из `SearchFilterBar`**

- Удалить импорт `calendar.svg` и `calendarIcon`.
- Удалить `activeDate`/`onOpenDate` из пропсов, деструктуризации и JSX.
- Для «Все фильтры» передать `AssetIcon className="size-[18px]"`.
- Порядок чипов: «Все фильтры», «По приоритету», «Проект», «Периодичность».
- Контейнер не менять.

- [ ] **Step 7: Интегрировать маршрут**

В `app/routes/task-search.tsx`:

- убрать импорт и рендер `SearchHeader`;
- импортировать `QuickCalendar` и `resolveQuickCalendarDate`;
- убрать `activeDate = appliedFilters.date !== null`;
- в `SearchFilterBar` убрать `activeDate` и `onOpenDate`;
- после `SearchFilterBar` вставить:

```tsx
<QuickCalendar
  onOpenCalendar={() => openFilters("date")}
  onSelectDate={handleSelectDate}
  selectedDate={appliedFilters.date}
  today={today}
/>
```

- добавить:

```ts
function handleSelectDate(date: string) {
  haptics.selection();
  dispatchFilters({
    type: "patchAll",
    patch: { date: resolveQuickCalendarDate(appliedFilters.date, date) },
  });
}
```

- `openFilters("date")` уже вызывает `haptics.selection()`.
- Убедиться, что `SearchFiltersSheet` и `DateFilterStep` не меняются.

- [ ] **Step 8: Удалить `SearchHeader`**

Удалить `app/components/tasks/search/search-header.tsx` и `search-header.test.ts`; проверить, что импортов не осталось.

- [ ] **Step 9: Запустить тесты**

Run: `npx vitest run app/components/ui/option-chip.test.ts app/components/tasks/search/search-filter-bar.test.ts app/routes/task-search.test.ts`
Expected: PASS.

---

### Task 4: Дата не входит в счётчик фильтров

**Files:**
- Modify: `app/lib/tasks/search-filters.ts`
- Test: `app/lib/tasks/search-filters.test.ts`
- Test: `app/lib/tasks/search-filters-reducer.test.ts`

**Interfaces:**
- `countActiveFilterGroups(filters): number` — 0…5, дата не учитывается.
- `isDateFilterActive` удаляется (в маршруте используется `appliedFilters.date !== null`).
- `resolveQuickCalendarDate` из Task 1 покрывает снятие даты.

- [ ] **Step 1: Обновить тесты**

В `search-filters.test.ts`:

- убрать импорт/тесты `isDateFilterActive`;
- в тесте счётчика групп ожидать `5` для всех групп, `0` для `{ date: "2026-11-20" }` и `0` для дефолта;
- проверить, что `buildSearchTaskListQuery` по-прежнему отправляет `date` при непустой дате и не отправляет при `null`.

В `search-filters-reducer.test.ts` добавить:

```ts
it("applies a quick calendar date to both draft and applied", () => {
  const state = searchFiltersReducer(createSearchFiltersState(), {
    type: "patchAll",
    patch: { date: "2026-11-20" },
  });

  expect(state.applied.date).toBe("2026-11-20");
  expect(state.draft.date).toBe("2026-11-20");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/lib/tasks/search-filters.test.ts app/lib/tasks/search-filters-reducer.test.ts`
Expected: FAIL на счётчике/удалённом экспорте.

- [ ] **Step 3: Реализовать**

В `search-filters.ts`:

- удалить `isDateFilterActive`;
- убрать `isDateFilterActive(filters)` из массива `countActiveFilterGroups`.

Больше ничего не менять: `date` остаётся в `SearchTaskFilters`, `createDefaultSearchFilters`, `buildSearchTaskListQuery`, `canonicalizeSearchFilters` и reducer.

- [ ] **Step 4: Запустить тесты**

Run: `npx vitest run app/lib/tasks/search-filters.test.ts app/lib/tasks/search-filters-reducer.test.ts`
Expected: PASS.

---

### Task 5: Поле поиска, заголовок дня, результаты и пустая карточка

**Files:**
- Modify: `app/components/ui/search-field.tsx`
- Modify: `app/components/tasks/search/search-results.tsx`
- Modify: `app/components/tasks/search/search-day-group.tsx`
- Modify: `app/components/tasks/search/search-empty-card.tsx`
- Modify: `app/routes/task-search.tsx`
- Test: `app/components/ui/search-field.test.ts`
- Test: `app/components/tasks/search/search-results.test.ts`
- Test: `app/components/tasks/search/search-day-group.test.ts`
- Test: `app/components/tasks/search/search-empty-card.test.ts`
- Test: `app/routes/task-search.test.ts`

**Interfaces:**
- `SearchField` stroke: `rounded-[28px] border border-app-stroke bg-app-card`; track: `rounded-[15px] bg-app-track`.
- `formatSearchDayLabel(date: string): string` → `Задачи на DD.MM.YYYY` (уже обновлён в Task 1).
- `SearchResultsProps`/`SearchDayGroupProps` без `today`; маршрут перестаёт передавать `today` в `SearchResults` (но оставляет его для `QuickCalendar`).

- [ ] **Step 1: Написать/обновить падающие тесты**

`search-field.test.ts`:

```ts
it("uses the Figma outline surface on the search page", () => {
  const html = render("", "stroke");

  expect(html).toContain("bg-app-card");
  expect(html).toContain("border-app-stroke");
  expect(html).toContain("rounded-[28px]");
  expect(html).not.toContain("bg-app-stroke");
});
```

`date-time.test.ts` уже обновлён в Task 1; в этой задаче его не трогать.

`search-day-group.test.ts`:

- убрать `today` из `render`/props;
- заменить тест «labels today and tomorrow» на проверки `Задачи на 16.11.2026` / `Задачи на 17.11.2026`.

`search-results.test.ts`:

- убрать `today` из `render` и ожиданий;
- в тесте порядка дней искать `Задачи на 16.11.2026`, `Задачи на 17.11.2026`, `Задачи на 18.11.2026`;
- заменить тест «does not show the old single-day title» на проверку `Задачи на 16.11.2026`;
- обновить остальные вхождения «Сегодня»/«Завтра» на новые заголовки;
- добавить `expect(html).toContain("pt-[15px]")`.

Создать `search-empty-card.test.ts`:

```ts
it("renders the Figma empty card", () => {
  const html = renderToStaticMarkup(createElement(SearchEmptyCard));

  expect(html).toContain("min-h-[150px]");
  expect(html).toContain("rounded-[28px] bg-app-card");
  expect(html).toContain("min-h-[92px]");
  expect(html).toContain("К сожалению задач не найдено");
  expect(html).toContain("😔");
});
```

- [ ] **Step 2: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/ui/search-field.test.ts app/components/tasks/search/search-results.test.ts app/components/tasks/search/search-day-group.test.ts app/components/tasks/search/search-empty-card.test.ts app/routes/task-search.test.ts`
Expected: FAIL.

- [ ] **Step 3: Реализовать**

- `search-field.tsx`: вынести радиус/фон/бордер в условный `surfaceClassName`; убрать `rounded-[15px]` из общей строки.
- `task-search.tsx`: убрать `today={today}` из `<SearchResults>`; `today` остаётся для `<QuickCalendar>`.
- `search-day-group.tsx`: убрать `today` из пропсов, `formatSearchDayLabel(group.date)`.
- `search-results.tsx`: убрать `today` из пропсов и проброса; `pt-4` → `pt-[15px]`.
- `search-empty-card.tsx`: внешний блок `flex min-h-[150px] items-center rounded-[28px] bg-app-card p-[15px]`, внутренний блок `min-h-[92px]` и gap `6px`; тексты не менять.
- `task-search.test.ts`: убрать `today` из `SearchResultsCapture` (реальный пропс удалён); мок `SearchResults` продолжает вызывать `formatSearchDayLabel(group.date)`.

- [ ] **Step 4: Запустить тесты**

Run: тот же набор из Step 2.
Expected: PASS.

---

### Task 6: Скелетон страницы поиска

**Files:**
- Modify: `app/components/tasks/search/search-tasks-page-skeleton.tsx`
- Test: `app/components/tasks/search/search-tasks-page-skeleton.test.ts`

**Interfaces:**
- Скелетон повторяет каркас без `SearchHeader`: сегменты, поле, 1 иконочный + 3 текстовых чипа, карточка календаря, результаты.

- [ ] **Step 1: Обновить тест**

В `search-tasks-page-skeleton.test.ts`:

- убрать ожидания `h-[29px] w-1/2 rounded-[8px]` и `h-[18px] w-2/3 rounded-[6px]`;
- ожидать ровно один `size-[45px] shrink-0 rounded-[50px]`;
- ожидать `rounded-[28px]` у текстовых чипов;
- ожидать карточку календаря: `h-[62px] w-[56px]` и `rounded-[18px]`;
- сохранить проверки `aria-busy`, `skeleton-shimmer`, отсутствия текстов.

- [ ] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/components/tasks/search/search-tasks-page-skeleton.test.ts`
Expected: FAIL.

- [ ] **Step 3: Реализовать**

- Удалить блок скелетона заголовка (`29px` + `18px`).
- Оставить `pb-[15px] pt-[15px]` у сегментов.
- В панели фильтров: один `Skeleton className="size-[45px] shrink-0 rounded-[50px]"`; текстовые — `h-[45px] shrink-0 rounded-[28px]` с ширинами `118/86/132`.
- После панели добавить карточку:

```tsx
<div className="relative overflow-hidden rounded-[28px] bg-app-card px-[15px] pt-[15px] pb-[15px]">
  <div className="-mx-[15px] flex gap-[10px] overflow-x-auto px-[15px] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
    {Array.from({ length: 6 }, (_, index) => (
      <Skeleton
        className="h-[62px] w-[56px] shrink-0 rounded-[18px]"
        key={index}
      />
    ))}
  </div>
  <div className="mt-[15px] flex items-center justify-between">
    <Skeleton className="h-[21px] w-[143px] rounded-[6px]" />
    <Skeleton className="h-[21px] w-[111px] rounded-[6px]" />
  </div>
</div>
```

- Результаты (`SearchTasksSkeleton`) не менять.

- [ ] **Step 4: Запустить тест**

Run: `npx vitest run app/components/tasks/search/search-tasks-page-skeleton.test.ts`
Expected: PASS.

---

### Task 7: Документация, полная проверка и ручной чеклист

**Files:**
- Modify: `docs/agents/features/search.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`
- Modify: `docs/agents/structure.md` / `frontend/AGENTS.md` (если упомянуты `search-header` или нужны новые файлы)

- [ ] **Step 1: Обновить документацию**

`docs/agents/features/search.md`:
- быстрый календарь: диапазон «сегодня + 90», подпись месяца по первой видимой плашке, автоскролл к выбранной дате, повторный тап снимает фильтр, правая градиентная подсказка;
- «Календарь» открывает существующий шаг даты; отдельного чипа даты нет;
- дата не входит в счётчик «Все фильтры» (0…5);
- заголовки дней «Задачи на DD.MM.YYYY»;
- поле поиска `stroke` — outline radius 28; текстовые чипы radius 28/12px;
- пустая карточка radius 28, 150px;
- удалить упоминания `SearchHeader`.

`docs/agents/ui.md`:
- `OptionChip` — текстовый radius 28/12px, иконочный круг 50;
- `SearchField` stroke;
- паттерн правого градиента + `touch-pan-x` для горизонтальных лент.

`docs/agents/qa.md` (раздел `/tasks/search`):
- лента от сегодня, нет активной при всех днях;
- скролл влево/вправо, обрезанная плашка, градиент исчезает в конце;
- месяц меняется при скролле;
- тап по дате применяет фильтр, повторный — снимает;
- бейдж «Все фильтры» не считает дату;
- «Календарь» открывает шторку с текущей датой; «Все дни»/«Готово»;
- пустое состояние;
- 320/412/448, safe-area, reduced motion;
- отсутствие заголовка и чипа календаря.

- [ ] **Step 2: Проверить ссылки на удалённые/новые файлы**

Run: `rg -n "search-header|SearchHeader|quick-calendar|QuickCalendar" app docs AGENTS.md` (из корня `frontend/`).
Expected: только новые `QuickCalendar`/`quick-calendar`, никаких живых импортов `SearchHeader`.

- [ ] **Step 3: Полный прогон**

Run: `npm test`
Expected: PASS, кроме известных 7 падений baseline: 5 в `reminder-widget.test.ts` (нет `frontend/reminder-widget.html`), по 1 в `bottom-navigation.test.ts` и `app-error-page.test.ts` (устаревшее «Воркспейсы»). Эти падения не чинить в рамках задачи.

Run: `npm run typecheck`
Expected: PASS.

Run: `npm run build`
Expected: PASS.

- [ ] **Step 4: SSR-проверка**

Собрать и запустить production-сервер:

```bash
npm run build
npm start
```

В другом терминале:

```bash
curl -s http://localhost:3000/tasks/search | grep -o 'aria-label="Загружаем задачи"'
curl -s http://localhost:3000/tasks/search | grep -c 'Календарь'
curl -s http://localhost:3000/tasks/search | grep -c 'Февраль'
```

Expected: `aria-label="Загружаем задачи"` найден; `0` и `0` — даты и кнопка календаря не попадают в SSR-скелетон.

- [ ] **Step 5: Ручной чеклист в Telegram**

Проверить на 320/412/448px, тёмная тема, `prefers-reduced-motion`:
- лента дат начинается с сегодня, 90 дней, нет активной плашки;
- горизонтальный свайп не двигает страницу по горизонтали, вертикальный скролл работает;
- последняя плашка обрезана, правый градиент виден и исчезает в конце;
- тап по дате: accent-граница/заливка, haptic, результаты только за дату;
- повторный тап: все дни, бейдж фильтров не меняется;
- «Календарь»: шторка с выбранной датой, «Все дни»/«Готово», закрытие без применения;
- фильтры проекта/приоритета/периодичности не сломаны;
- пустой поиск: карточка radius 28 без обрезки;
- заголовка «Поиск задач» и чипа календаря в фильтрах нет;
- reduced motion: автоскролл без плавности, переходы отключены.

- [ ] **Step 6: Локальный коммит**

Закоммитить только изменения Task 7 в текущей ветке worktree. Push/PR не делать.
