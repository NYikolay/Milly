import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { buildProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectResponse } from "~/lib/projects/types";

import { ProjectsView } from "./projects-view";
import type { ProjectsViewProps } from "./projects-view";

function project(
  id: number,
  overrides: Partial<ProjectResponse> = {},
): ProjectResponse {
  return {
    id,
    name: `Проект ${id}`,
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Голубой", hex: "#1685FF" },
    progress: { total: 10, completed: 0, remaining: 3 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

function activeProjects(count: number): ProjectResponse[] {
  return Array.from({ length: count }, (_, index) =>
    project(index + 1, {
      progress: { total: 10, completed: 0, remaining: 3 + index },
    }),
  );
}

function archivedProjects(count: number): ProjectResponse[] {
  const completed = [10, 8];

  return Array.from({ length: count }, (_, index) =>
    project(101 + index, {
      name: `Архив ${index + 1}`,
      archived_at: "2026-11-02T10:00:00.000Z",
      progress: {
        total: 12,
        completed: completed[index] ?? 1,
        remaining: 0,
      },
    }),
  );
}

function overviewOf(
  active: ProjectResponse[],
  archived: ProjectResponse[],
): ProjectOverview {
  return buildProjectOverview([...active, ...archived]);
}

type RenderProps = Omit<ProjectsViewProps, "overview"> & {
  overview: ProjectOverview;
};

function render(props: Partial<RenderProps> & { overview: ProjectOverview }): string {
  return renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(ProjectsView, {
        showAll: false,
        openMenuProjectId: null,
        inlineError: null,
        onSelectSegment: () => undefined,
        onCreate: () => undefined,
        onOpenArchive: () => undefined,
        onShowAll: () => undefined,
        onOpenMenu: () => undefined,
        onCloseMenu: () => undefined,
        onArchive: () => undefined,
        onDelete: () => undefined,
        ...props,
      }),
    ),
  );
}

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

function cardCount(html: string): number {
  return html.match(/role="progressbar"/g)?.length ?? 0;
}

describe("ProjectsView", () => {
  it("renders the populated list blocks in order", () => {
    const html = render({
      overview: overviewOf(activeProjects(4), archivedProjects(2)),
    });

    expect(projectTab(html)).toContain('aria-selected="true"');
    expect(html).toContain('aria-label="Разделы задач"');
    expect(html).toContain("Проекты");
    expect(html).toContain("Важное - по своим местам");
    expect(html).toContain(">4<");
    expect(html).toContain(">18<");
    expect(html).toContain("задач в планах");
    expect(html).toContain("Создать проект");
    expect(html).toContain("Разделяйте большие планы на маленькие шаги.");
    expect(html).toContain("Архив проектов");
    expect(html).toContain(">2<");
    expect(html).toContain("Мои проекты");
    expect(cardCount(html)).toBe(4);

    const create = html.indexOf("Создать проект");
    const archive = html.indexOf("Архив проектов");
    const section = html.indexOf("Мои проекты");

    expect(create).toBeLessThan(archive);
    expect(archive).toBeLessThan(section);
  });

  it("renders the empty list in the empty-state order", () => {
    const html = render({ overview: overviewOf([], []) });

    expect(html.match(/>0</g)?.length).toBe(3);
    expect(html).toContain("Действующие проекты отсутствуют");
    expect(html).toContain("Архив проектов");
    expect(cardCount(html)).toBe(0);
    expect(html).not.toContain("Посмотреть все");

    const empty = html.indexOf("Действующие проекты отсутствуют");
    const archive = html.indexOf("Архив проектов");
    const create = html.indexOf("Создать проект");
    const hint = html.indexOf("Разделяйте большие планы на маленькие шаги.");

    expect(empty).toBeLessThan(archive);
    expect(archive).toBeLessThan(create);
    expect(create).toBeLessThan(hint);

    expect(html).toMatch(
      /<section[^>]*class="[^"]*pt-4[^"]*"[^>]*>[\s\S]*?Действующие проекты отсутствуют[\s\S]*?<\/section>/,
    );
  });

  it("keeps the first four projects until show-all expands them in place", () => {
    const collapsed = render({
      overview: overviewOf(activeProjects(5), []),
      showAll: false,
    });

    expect(cardCount(collapsed)).toBe(4);
    expect(collapsed).toContain("Посмотреть все (5)");
    expect(collapsed).toContain('aria-label="Посмотреть все проекты: 5"');

    const expanded = render({
      overview: overviewOf(activeProjects(5), []),
      showAll: true,
    });

    expect(cardCount(expanded)).toBe(5);
    expect(expanded).not.toContain("Посмотреть все");
  });

  it("renders an active create button", () => {
    const html = render({
      overview: overviewOf(activeProjects(2), []),
    });

    expect(button(html, "Создать проект")).not.toContain(
      'aria-disabled="true"',
    );
  });

  it("renders the inline error between the header and the stats", () => {
    const html = render({
      overview: overviewOf(activeProjects(2), []),
      inlineError: createElement("p", null, "Не удалось обновить проекты"),
    });

    const subtitle = html.indexOf("Важное - по своим местам");
    const inlineError = html.indexOf("Не удалось обновить проекты");
    const stats = html.indexOf("активных проекта");

    expect(subtitle).toBeLessThan(inlineError);
    expect(inlineError).toBeLessThan(stats);
  });

  it("does not render dark styles or bottom navigation", () => {
    const html = render({
      overview: overviewOf(activeProjects(2), []),
    });

    expect(html).not.toContain("dark:");
    expect(html).not.toContain("Основная навигация");
  });
});
