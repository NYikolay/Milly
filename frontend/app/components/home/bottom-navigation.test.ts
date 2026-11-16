import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TabId } from "./bottom-navigation";
import { BottomNavigation } from "./bottom-navigation";

function render(active: TabId): string {
  return renderToStaticMarkup(
    createElement(BottomNavigation, { active, onSelect: () => {} }),
  );
}

function tab(html: string, label: string): string {
  const tabs = html.match(/<button[\s\S]*?<\/button>/g) ?? [];
  const match = tabs.find((entry) => entry.includes(label));

  expect(match).toBeDefined();

  return match ?? "";
}

describe("BottomNavigation", () => {
  it("renders the glass capsule with auto-spaced tabs and 30px side padding", () => {
    const html = render("home");

    expect(html).toContain("glass-nav");
    expect(html).toContain("rounded-[25px]");
    expect(html).toContain("justify-between");
    expect(html).toContain("px-[30px]");
    expect(html).not.toContain("glass-tab-active");
  });

  it("highlights only the active tab by color, without a fill", () => {
    const html = render("tasks");

    expect(tab(html, "Задачи")).toContain('aria-current="page"');
    expect(tab(html, "Задачи")).toContain("text-app-tab-accent");
    expect(tab(html, "Главная")).not.toContain("text-app-tab-accent");
  });
});
