import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TaskSegmentId } from "./task-segments";
import { TaskSegments } from "./task-segments";

function render(value: TaskSegmentId): string {
  return renderToStaticMarkup(
    createElement(TaskSegments, { value, onSelect: () => {} }),
  );
}

function tab(html: string, label: string): string {
  const tabs =
    html.match(/<button[^>]*role="tab"[^>]*>[\s\S]*?<\/button>/g) ?? [];
  const match = tabs.find((entry) => entry.includes(label));

  expect(match).toBeDefined();

  return match ?? "";
}

describe("TaskSegments", () => {
  it("enables all task segments including projects", () => {
    const html = render("today");

    expect(html).toContain('aria-label="Разделы задач"');
    expect(html).not.toContain('aria-disabled="true"');
    expect(html.match(/tabindex="-1"/g)?.length).toBe(2);
    expect(html).toContain("Сегодня");
    expect(html).toContain("Поиск задач");
    expect(html).toContain("Проекты");
  });

  it("marks the search segment active on the search screen", () => {
    const html = render("search");

    expect(html.match(/aria-selected="true"/g)?.length).toBe(1);
  });

  it("marks the projects segment active on the projects screen", () => {
    const html = render("projects");

    expect(tab(html, "Проекты")).toContain('aria-selected="true"');
  });
});
