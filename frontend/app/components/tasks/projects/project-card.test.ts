import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ProjectResponse } from "~/lib/projects/types";

import type { ProjectActionsMenuProps } from "./project-actions-menu";
import { ProjectCard } from "./project-card";

const menuState = vi.hoisted(() => ({
  props: undefined as ProjectActionsMenuProps | undefined,
}));

vi.mock("./project-actions-menu", () => ({
  ProjectActionsMenu: (props: ProjectActionsMenuProps) => {
    menuState.props = props;

    return createElement("div", null, "MENU");
  },
}));

beforeEach(() => {
  menuState.props = undefined;
});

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
        onEdit: () => undefined,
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
    expect(html).toContain("h-[165px]");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("size-[25px]");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("leading-[19px]");
    expect(html).toContain("text-[13px]");
    expect(html).toContain("h-[5px]");
    expect(html).toContain("gap-[7px]");
    expect(html).toContain("text-[12px]");
    expect(html).toContain("min-w-0 truncate");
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
        onEdit: () => undefined,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    );

    expect(html).toContain("Задач нет");
    expect(html).toContain("width:4px");
  });

  it("forwards the edit handler to the actions menu", () => {
    const onEdit = vi.fn();
    const html = renderToStaticMarkup(
      createElement(ProjectCard, {
        project: project(),
        menuMode: "active",
        menuOpen: true,
        onOpenMenu: () => undefined,
        onCloseMenu: () => undefined,
        onEdit,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    );

    expect(html).toContain("MENU");
    expect(menuState.props?.onEdit).toBe(onEdit);
  });
});
