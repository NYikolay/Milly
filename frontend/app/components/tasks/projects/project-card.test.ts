import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "~/lib/projects/types";

import { ProjectCard } from "./project-card";

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 1,
    name: "Дом",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#16A34A" },
    progress: { total: 10, completed: 4, remaining: 6 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

describe("ProjectCard", () => {
  it("renders the name, subtitle and progress with the project color", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectCard, {
        project: project(),
        menuMode: "active",
        menuOpen: false,
        onOpenMenu: () => undefined,
        onCloseMenu: () => undefined,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    );

    expect(html).toContain("Дом");
    expect(html).toContain("6 задач осталось");
    expect(html).toContain("4 из 10 выполнено");
    expect(html).toContain("background-color:#16A34A");
    expect(html).toContain('role="progressbar"');
    expect(html).toContain('aria-label="Прогресс проекта «Дом»"');
    expect(html).toContain('aria-label="Действия с проектом «Дом»"');
    expect(html).not.toContain("dark:");
  });

  it("renders the empty project state with a 4px marker", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectCard, {
        project: project({ progress: { total: 0, completed: 0, remaining: 0 } }),
        menuMode: "active",
        menuOpen: false,
        onOpenMenu: () => undefined,
        onCloseMenu: () => undefined,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    );

    expect(html).toContain("Задач нет");
    expect(html).toContain("width:4px");
  });
});
