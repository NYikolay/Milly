import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { buildProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectResponse } from "~/lib/projects/types";

import type { ProjectCardProps } from "./project-card";
import { ProjectsView } from "./projects-view";
import type { ProjectsViewProps } from "./projects-view";

const cardState = vi.hoisted(() => ({
  props: [] as ProjectCardProps[],
}));

vi.mock("./project-card", () => ({
  ProjectCard: (props: ProjectCardProps) => {
    cardState.props.push(props);

    return createElement(
      "div",
      { role: "progressbar" },
      `CARD:${props.project.id}`,
    );
  },
}));

beforeEach(() => {
  cardState.props.length = 0;
});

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
        onOpenArchive: () => undefined,
        onShowAll: () => undefined,
        onOpenMenu: () => undefined,
        onCloseMenu: () => undefined,
        onEdit: () => undefined,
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
    expect(html).not.toContain("Создать проект");
    expect(html).not.toContain("Разделяйте большие планы на маленькие шаги.");
    expect(html).toContain("Архив проектов");
    expect(html).toContain(">2<");
    expect(html).toContain("Мои проекты");
    expect(cardCount(html)).toBe(4);

    const archive = html.indexOf("Архив проектов");
    const section = html.indexOf("Мои проекты");

    expect(archive).toBeLessThan(section);
  });

  it("renders the empty list in the empty-state order", () => {
    const html = render({ overview: overviewOf([], []) });

    expect(html.match(/>0</g)?.length).toBe(3);
    expect(html).toContain("Действующие проекты отсутствуют");
    expect(html).toContain("Архив проектов");
    expect(cardCount(html)).toBe(0);
    expect(html).not.toContain("Создать проект");
    expect(html).not.toContain("Разделяйте большие планы на маленькие шаги.");
    expect(html).not.toContain("Посмотреть все");

    const stats = html.indexOf("задач в планах");
    const archive = html.indexOf("Архив проектов");
    const empty = html.indexOf("Действующие проекты отсутствуют");

    expect(stats).toBeLessThan(archive);
    expect(archive).toBeLessThan(empty);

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

  it("forwards edit actions with the project id", () => {
    const onEdit = vi.fn();

    render({ overview: overviewOf(activeProjects(2), []), onEdit });

    const card = cardState.props.find((props) => props.project.id === 2);

    card?.onEdit();

    expect(onEdit).toHaveBeenCalledWith(2);
  });
});
