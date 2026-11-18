import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { SearchFilterBar } from "./search-filter-bar";

interface RenderOptions {
  activeFilterCount?: number;
  activeLabels?: boolean;
  activePriority?: boolean;
  activeProject?: boolean;
  activeRecurrence?: boolean;
  activeStatus?: boolean;
}

function render(options: RenderOptions = {}) {
  return renderToStaticMarkup(
    createElement(SearchFilterBar, {
      activeFilterCount: options.activeFilterCount ?? 0,
      activeLabels: options.activeLabels ?? false,
      activePriority: options.activePriority ?? false,
      activeProject: options.activeProject ?? false,
      activeRecurrence: options.activeRecurrence ?? false,
      activeStatus: options.activeStatus ?? false,
      onOpenAll: vi.fn(),
      onOpenLabels: vi.fn(),
      onOpenPriority: vi.fn(),
      onOpenProject: vi.fn(),
      onOpenRecurrence: vi.fn(),
      onOpenStatus: vi.fn(),
    }),
  );
}

function expectChipActive(html: string, ariaLabel: string) {
  const escapedLabel = ariaLabel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  expect(html).toMatch(
    new RegExp(
      `aria-label="${escapedLabel}" class="[^"]*border-app-accent[^"]*text-app-accent[^"]*"`,
    ),
  );
}

describe("SearchFilterBar", () => {
  it("renders six enabled filter buttons in the Figma order", () => {
    const html = render();

    expect(html).toContain("Все фильтры");
    expect(html).toContain("Приоритет");
    expect(html).toContain("Проект");
    expect(html).toContain("Метки");
    expect(html).toContain("Статус");
    expect(html).toContain("Регулярность");
    expect(html).not.toContain("По приоритету");
    expect(html).not.toContain("Периодичность");
    expect(html).not.toContain("Фильтр по дате");
    expect(html).toContain("adjustments-horizontal.svg");
    expect(html).not.toContain("calendar.svg");
    expect(html.match(/aria-haspopup="dialog"/g)?.length).toBe(6);
    expect(html).toContain("size-6");
    expect(html).not.toContain("size-[18px]");
    expect(html).not.toContain("aria-disabled");
    expect(html).not.toContain("tabindex");
    expect(html).toContain("[scrollbar-width:none]");
    expect(html).toContain("overflow-x-auto");
    expect(html).toContain("touch-pan-x");
    expect(html).not.toContain("-mx-4");
  });

  it("shows the active badge and active project chip", () => {
    const html = render({ activeFilterCount: 3, activeProject: true });

    expect(html).toContain("Все фильтры, активно: 3");
    expect(html).toContain("aria-hidden=\"true\"");
    expect(html).toContain("bg-app-accent");
    expect(html).toContain(">3<");
    expectChipActive(html, "Все фильтры, активно: 3");
    expectChipActive(html, "Фильтр по проекту");
  });

  it("renders an active recurrence chip", () => {
    const html = render({ activeRecurrence: true });

    expect(html).toContain("Регулярность");
    expectChipActive(html, "Фильтр по регулярности");
  });

  it("renders an active labels chip", () => {
    const html = render({ activeLabels: true });

    expect(html).toContain("Метки");
    expectChipActive(html, "Фильтр по меткам");
  });

  it("renders an active priority chip", () => {
    const html = render({ activePriority: true });

    expect(html).toContain("Приоритет");
    expectChipActive(html, "Фильтр по приоритету");
  });

  it("renders an active status chip", () => {
    const html = render({ activeStatus: true });

    expect(html).toContain("Статус");
    expectChipActive(html, "Фильтр по статусу");
  });
});
