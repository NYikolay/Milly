import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectsErrorView } from "./projects-error-view";
import { ProjectsInlineError } from "./projects-inline-error";

function projectTab(html: string): string {
  const tabs =
    html.match(/<button[^>]*role="tab"[^>]*>[\s\S]*?<\/button>/g) ?? [];
  const tab = tabs.find((entry) => entry.includes("Проекты"));

  expect(tab).toBeDefined();

  return tab ?? "";
}

function button(html: string, label: string): string {
  const buttons = html.match(/<button[\s\S]*?<\/button>/g) ?? [];
  const match = buttons.find((entry) => entry.includes(label));

  expect(match).toBeDefined();

  return match ?? "";
}

describe("ProjectsErrorView", () => {
  it("renders the list error with segments, copy and retry", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsErrorView, {
        variant: "list",
        onRetry: () => undefined,
        onSelectSegment: () => undefined,
      }),
    );

    expect(projectTab(html)).toContain('aria-selected="true"');
    expect(html).toContain("Проекты");
    expect(html).toContain("Важное - по своим местам");
    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось загрузить проекты");
    expect(html).toContain("Повторить");
    expect(html.match(/role="alert"/g)?.length).toBe(1);

    const retry = button(html, "Повторить");

    expect(retry).toContain("text-[15px]");
    expect(retry).toContain("font-semibold");
    expect(retry).toContain("text-app-accent");
    expect(retry).toContain("focus-visible:outline-2");
    expect(retry).toContain("focus-visible:-outline-offset-2");
    expect(retry).toContain("focus-visible:outline-app-accent");
  });

  it("renders the archive error with archive copy", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsErrorView, {
        variant: "archive",
        onRetry: () => undefined,
        onSelectSegment: () => undefined,
      }),
    );

    expect(projectTab(html)).toContain('aria-selected="true"');
    expect(html).toContain("Архив проектов");
    expect(html).toContain(
      "Тут хранятся архивы ваших проектов, при необходимости вы можете их восстановить.",
    );
    expect(html).not.toContain("Важное - по своим местам");
    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось загрузить проекты");
    expect(html).toContain("Повторить");
  });
});

describe("ProjectsInlineError", () => {
  it("renders a retry alert for a background refresh failure", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsInlineError, { onRetry: () => undefined }),
    );

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось обновить проекты");
    expect(html).toContain("Повторить");
    expect(html).toContain("rounded-[20px] bg-app-card p-[15px]");

    const retry = button(html, "Повторить");

    expect(retry).toContain("text-[13px]");
    expect(retry).toContain("font-semibold");
    expect(retry).toContain("text-app-accent");
    expect(retry).toContain("focus-visible:outline-2");
    expect(retry).toContain("focus-visible:-outline-offset-2");
    expect(retry).toContain("focus-visible:outline-app-accent");
  });

  it("does not use dark styles", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsInlineError, { onRetry: () => undefined }),
    );

    expect(html).not.toContain("dark:");
  });
});
