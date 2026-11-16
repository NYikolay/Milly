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
  it("renders the glass capsule for the bottom bar", () => {
    const html = render("home");

    expect(html).toContain("glass-nav");
    expect(html).toContain("rounded-full");
  });

  it("highlights only the active tab with the glass pill", () => {
    const html = render("tasks");

    expect(html.match(/glass-tab-active/g)?.length).toBe(1);
    expect(tab(html, "Задачи")).toContain('aria-current="page"');
    expect(tab(html, "Задачи")).toContain("glass-tab-active");
    expect(tab(html, "Главная")).not.toContain("glass-tab-active");
  });
});
