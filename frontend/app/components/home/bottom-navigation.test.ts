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
  it("renders the Figma capsule geometry", () => {
    const html = render("home");

    expect(html).toContain("nav-capsule");
    expect(html).not.toContain("glass-nav");
    expect(html).toContain("h-[65px]");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("justify-between");
    expect(html).toContain("px-6");
    expect(html).not.toContain("px-10");
    expect(html).toContain("max-[359px]:px-4");
    expect(html).toContain("py-1");
    expect(html).toContain("text-xs");
    expect(html).toContain("font-normal");
    expect(html).toContain("leading-[1.4]");
    expect(html).toContain("w-[54px]");
    expect(html).toContain("shrink-0");
    expect(html).not.toContain("min-w-[");
    expect(html).not.toContain("truncate");
    expect(html).toContain("whitespace-nowrap");
  });

  it("renders all four tabs", () => {
    const html = render("home");

    expect(html).toContain("Главная");
    expect(html).toContain("Задачи");
    expect(html).toContain("Финансы");
    expect(html).toContain("Воркспейсы");
  });

  it("highlights only the active tab by color, without a fill", () => {
    const html = render("tasks");

    expect(tab(html, "Задачи")).toContain('aria-current="page"');
    expect(tab(html, "Задачи")).toContain("text-app-tab-accent");
    expect(tab(html, "Главная")).not.toContain("text-app-tab-accent");
  });
});
