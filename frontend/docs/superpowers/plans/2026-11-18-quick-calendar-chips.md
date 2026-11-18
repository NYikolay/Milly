# Quick Calendar Chips Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the noisy quick-calendar chips with the approved quiet strip in both light and dark themes.

**Architecture:** Change only theme tokens in `app.css`, the weekday formatter, and the `QuickCalendar` cell markup. Existing scroll/date behavior stays untouched.

**Tech Stack:** React 19, TypeScript, Tailwind CSS 4, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-18-quick-calendar-chips-design.md`

## Global Constraints

- Do not change scroll behavior, the 90-day window, haptics, month label, right fade, or the «Календарь» button.
- Only `app-*` tokens; no `dark:` variants and no hardcoded colors in components.
- Do not commit unless the user asks.
- Final verification: `npm test && npm run typecheck && npm run build`.

## Review Focus

- Weekday text must not keep the trailing dot; older tests assert `"Ср."` — update them.
- Every chip reserves the 4px today-dot slot, including non-today chips, so numbers stay on one baseline.
- Active chip must remain readable: solid `#2f6be6` with white text, no accent border.
- Dark theme must not inherit light cell colors; all new tokens need both light and dark values.
- The cell shadow token is removed everywhere, including `app-css.test.ts`.

---

### Task 1: Theme tokens

**Files:**
- Modify: `app/app.css:19-20`, `app/app.css:106-109`, `app/app.css:171-174`
- Test: `app/app-css.test.ts:46-79`

**Interfaces:**
- Produces: `bg-app-calendar-cell-bg`, `border-app-calendar-cell-border`, `text-app-calendar-weekday`, `bg-app-calendar-active-bg`, `text-app-calendar-active-text`, `bg-app-calendar-active-text`; removes `--app-calendar-cell-shadow`.

- [ ] **Step 1: Update the failing test**

In `app-css.test.ts` replace the calendar assertions with:

```ts
expect(light).toContain("--app-calendar-cell-bg: #eef1f7;");
expect(light).toContain("--app-calendar-cell-border: #e1e5ee;");
expect(light).toContain("--app-calendar-weekday: #6b6e75;");
expect(light).toContain("--app-calendar-active-bg: #2f6be6;");
expect(light).toContain("--app-calendar-active-text: #ffffff;");

expect(dark).toContain("--app-calendar-cell-bg: #232327;");
expect(dark).toContain("--app-calendar-cell-border: #2e2e34;");
expect(dark).toContain("--app-calendar-weekday: #9a9aa1;");
expect(dark).toContain("--app-calendar-active-bg: #2f6be6;");
expect(dark).toContain("--app-calendar-active-text: #ffffff;");
expect(appCss).not.toContain("--app-calendar-cell-shadow");
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm test -- app/app-css.test.ts`
Expected: FAIL on the new token assertions.

- [ ] **Step 3: Implement tokens**

In `@theme inline` add:

```css
--color-app-calendar-weekday: var(--app-calendar-weekday);
--color-app-calendar-active-bg: var(--app-calendar-active-bg);
--color-app-calendar-active-text: var(--app-calendar-active-text);
```

In `:root` replace the calendar token lines with:

```css
--app-calendar-cell-bg: #eef1f7;
--app-calendar-cell-border: #e1e5ee;
--app-calendar-weekday: #6b6e75;
--app-calendar-active-bg: #2f6be6;
--app-calendar-active-text: #ffffff;
```

In `:root[data-app-theme="dark"]` replace them with:

```css
--app-calendar-cell-bg: #232327;
--app-calendar-cell-border: #2e2e34;
--app-calendar-weekday: #9a9aa1;
--app-calendar-active-bg: #2f6be6;
--app-calendar-active-text: #ffffff;
```

Keep `--app-calendar-shadow` unchanged in both themes.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm test -- app/app-css.test.ts`
Expected: PASS.

### Task 2: Weekday without dots

**Files:**
- Modify: `app/lib/tasks/date-time.ts:45-53`
- Test: `app/lib/tasks/date-time.test.ts:280-281`

**Interfaces:**
- Produces: `formatQuickCalendarWeekday("2026-11-16") === "Пн"`.

- [ ] **Step 1: Update the failing test**

```ts
expect(formatQuickCalendarWeekday("2026-11-16")).toBe("Пн");
expect(formatQuickCalendarWeekday("2026-11-22")).toBe("Вс");
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm test -- app/lib/tasks/date-time.test.ts`
Expected: FAIL, received `"Пн."`.

- [ ] **Step 3: Implement**

```ts
const QUICK_CALENDAR_WEEKDAYS = ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npm test -- app/lib/tasks/date-time.test.ts`
Expected: PASS.

### Task 3: Chip markup

**Files:**
- Modify: `app/components/tasks/search/quick-calendar.tsx:106-132`
- Test: `app/components/tasks/search/quick-calendar.test.ts`
- Modify: `docs/agents/features/search.md:118-122`
- Modify: `docs/agents/qa.md:195`

**Interfaces:**
- Consumes: tokens from Task 1 and weekday strings from Task 2.
- Produces: one `data-today="true"` element per render, inside the today chip.

- [ ] **Step 1: Update failing tests**

In `quick-calendar.test.ts`:

```ts
expect(html).toContain("Ср");
expect(html).not.toContain("Ср.");
```

In `marks exactly one selected date`:

```ts
expect(html).toContain("bg-app-calendar-active-bg");
expect(html).toContain("text-app-calendar-active-text");
expect(html).not.toContain("bg-app-accent/15");
```

In `uses theme-aware calendar surfaces and shadows`:

```ts
expect(html).toContain("shadow-[var(--app-calendar-shadow)]");
expect(html).not.toContain("shadow-[var(--app-calendar-cell-shadow)]");
expect(html).toContain("bg-app-calendar-cell-bg");
expect(html).toContain("border-app-calendar-cell-border");
expect(html).toContain("text-app-calendar-weekday");
```

Add:

```ts
it("marks today with a single dot slot", () => {
  const html = render();

  expect(html.match(/data-today="true"/g)?.length).toBe(1);
  expect(html).not.toContain("Ср.");
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `npm test -- app/components/tasks/search/quick-calendar.test.ts`
Expected: FAIL on weekday, active classes and today dot.

- [ ] **Step 3: Implement cells**

For each date compute `const isToday = date === today;`.

Base button classes: drop the cell-shadow arbitrary class, keep
`h-[62px] w-[56px] ... gap-[2px] rounded-[18px] border ... transition-[background-color,border-color,color,transform] ...`.

Active classes: `border-transparent bg-app-calendar-active-bg`.
Inactive: `border-app-calendar-cell-border bg-app-calendar-cell-bg`.

Number:

```tsx
<span className={cn("text-[17px] font-semibold leading-none", active ? "text-app-calendar-active-text" : "text-app-text")}>
```

Weekday:

```tsx
<span className={cn("text-[12px] font-medium leading-[1.3]", active ? "text-app-calendar-active-text" : "text-app-calendar-weekday")}>
```

After the weekday add:

```tsx
<span
  aria-hidden="true"
  className={cn(
    "mt-[2px] size-1 rounded-full",
    isToday
      ? active
        ? "bg-app-calendar-active-text"
        : "bg-app-accent"
      : "opacity-0",
  )}
  data-today={isToday ? "true" : undefined}
/>
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `npm test -- app/components/tasks/search/quick-calendar.test.ts`
Expected: PASS.

- [ ] **Step 5: Update docs**

In `docs/agents/features/search.md:118-122` replace the chip description with
`56×62`, radius `18`, `17px/600` number, `12px/500` muted weekday without a
dot, today marker, solid `#2f6be6` active fill with white text, no cell
shadow, and the new token names. In `docs/agents/qa.md:195` change
«accent-граница и заливка» to «сплошная accent-заливка и белый текст;
точка у сегодняшней даты».

### Task 4: Verification

**Files:** none.

- [ ] **Step 1: Run the test suite**

Run: `npm test`
Expected: PASS.

- [ ] **Step 2: Typecheck**

Run: `npm run typecheck`
Expected: exit 0.

- [ ] **Step 3: Build**

Run: `npm run build`
Expected: exit 0.

- [ ] **Step 4: SSR sanity check**

Run dev server if needed, then `curl -s http://localhost:3000/tasks/search`.
Expected: skeleton only; no calendar chips, dates, or «Календарь».
