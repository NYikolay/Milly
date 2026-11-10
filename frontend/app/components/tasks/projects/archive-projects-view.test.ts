import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { buildProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectResponse } from "~/lib/projects/types";

import { ArchiveProjectsView } from "./archive-projects-view";
import type { ArchiveProjectsViewProps } from "./archive-projects-view";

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

type RenderProps = Omit<ArchiveProjectsViewProps, "overview"> & {
  overview: ProjectOverview;
};

function render(props: Partial<RenderProps> & { overview: ProjectOverview }): string {
  return renderToStaticMarkup(
    createElement(ArchiveProjectsView, {
      openMenuProjectId: null,
      inlineError: null,
      onSelectSegment: () => undefined,
      onOpenMenu: () => undefined,
      onCloseMenu: () => undefined,
      onUnarchive: () => undefined,
      onDelete: () => undefined,
      ...props,
    }),
  );
}

function projectTab(html: string): string {
  const tabs =
    html.match(/<button[^>]*role="tab"[^>]*>[\s\S]*?<\/button>/g) ?? [];
  const tab = tabs.find((entry) => entry.includes("Проекты"));

  expect(tab).toBeDefined();

  return tab ?? "";
}

function cardCount(html: string): number {
  return html.match(/role="progressbar"/g)?.length ?? 0;
}

describe("ArchiveProjectsView", () => {
  it("renders the archive header, stats and archived cards", () => {
    const html = render({
      overview: overviewOf(activeProjects(4), archivedProjects(2)),
    });

    expect(projectTab(html)).toContain('aria-selected="true"');
    expect(html).toContain("Архив проектов");
    expect(html).toContain(
      "Тут хранятся архивы ваших проектов, при необходимости вы можете их восстановить.",
    );
    expect(html).toContain(">4<");
    expect(html).toContain(">18<");
    expect(html).toContain("выполненных задач");
    expect(html).toContain("Проекты");
    expect(cardCount(html)).toBe(2);
    expect(html).not.toContain("Создать проект");
    expect(html).not.toContain("Разделяйте большие планы на маленькие шаги.");
    expect(html).not.toContain('href="/tasks/projects/archive"');
    expect(html).not.toContain("dark:");
  });

  it("renders only the empty archive state without stats or create blocks", () => {
    const html = render({ overview: overviewOf([], []) });

    expect(html).toContain("Проекты");
    expect(html).toContain("Архив проектов пуст");
    expect(html).not.toContain("активных проекта");
    expect(html).not.toContain("выполненных задач");
    expect(html).not.toContain("Создать проект");
    expect(html).not.toContain("Разделяйте большие планы на маленькие шаги.");
    expect(html).not.toContain('href="/tasks/projects/archive"');
    expect(cardCount(html)).toBe(0);
  });

  it("renders archived card menus in the archived mode", () => {
    const archived = archivedProjects(2);
    const html = render({
      overview: overviewOf([], archived),
      openMenuProjectId: archived[0]?.id ?? null,
    });

    expect(html).toContain('role="menu"');
    expect(html).toContain("Восстановить из архива");
    expect(html).toContain("Удалить");
    expect(html).not.toContain("Перенести в архив");
  });

  it("renders the inline error between the header and the stats", () => {
    const html = render({
      overview: overviewOf([], archivedProjects(2)),
      inlineError: createElement("p", null, "Не удалось обновить проекты"),
    });

    const subtitle = html.indexOf("Тут хранятся архивы");
    const inlineError = html.indexOf("Не удалось обновить проекты");
    const stats = html.indexOf("активных проекта");

    expect(subtitle).toBeLessThan(inlineError);
    expect(inlineError).toBeLessThan(stats);
  });

  it("does not render bottom navigation", () => {
    const html = render({
      overview: overviewOf([], archivedProjects(1)),
    });

    expect(html).not.toContain("Основная навигация");
  });
});
