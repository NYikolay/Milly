import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

vi.mock("~/components/home/home-skeleton", () => ({
  HomeSkeleton: () => createElement("div", null, "HOME_SKELETON"),
}));

vi.mock("~/components/tasks/today/today-tasks-skeleton", () => ({
  TodayTasksSkeleton: () => createElement("div", null, "TASKS_SKELETON"),
}));

vi.mock("~/components/tasks/search/search-tasks-page-skeleton", () => ({
  SearchTasksPageSkeleton: () =>
    createElement("div", null, "SEARCH_SKELETON"),
}));

vi.mock("~/components/tasks/detail/task-detail-skeleton", () => ({
  TaskDetailSkeleton: ({ variant = "view" }: { variant?: "view" | "edit" }) =>
    createElement(
      "div",
      null,
      variant === "edit" ? "TASK_EDIT_SKELETON" : "DETAIL_SKELETON",
    ),
}));

vi.mock("~/components/tasks/reminders/task-reminders-skeleton", () => ({
  TaskRemindersSkeleton: () =>
    createElement("div", null, "REMINDERS_SKELETON"),
}));

vi.mock("~/components/tasks/priority/task-priority-skeleton", () => ({
  TaskPrioritySkeleton: () =>
    createElement("div", null, "PRIORITY_SKELETON"),
}));

vi.mock("~/components/tasks/project/task-project-skeleton", () => ({
  TaskProjectSkeleton: () => createElement("div", null, "PROJECT_SKELETON"),
}));

vi.mock("~/components/tasks/labels/task-labels-skeleton", () => ({
  TaskLabelsSkeleton: () => createElement("div", null, "LABELS_SKELETON"),
}));

vi.mock("~/components/tasks/projects/projects-page-skeleton", () => ({
  ProjectsPageSkeleton: () =>
    createElement("div", null, "PROJECTS_SKELETON"),
}));

vi.mock("~/components/tasks/projects/archive-projects-skeleton", () => ({
  ArchiveProjectsSkeleton: () =>
    createElement("div", null, "ARCHIVE_PROJECTS_SKELETON"),
}));

vi.mock("~/components/tasks/projects/project-create-skeleton", () => ({
  ProjectCreateSkeleton: ({
    mode = "create",
  }: {
    mode?: "create" | "edit";
  }) =>
    createElement(
      "div",
      {
        "aria-label":
          mode === "edit" ? "Загружаем проект" : "Загружаем создание проекта",
      },
      mode === "edit" ? "PROJECT_EDIT_SKELETON" : "PROJECT_CREATE_SKELETON",
    ),
}));

import { RouteSkeleton } from "./route-skeleton";

function renderAt(pathname: string): string {
  return renderToStaticMarkup(
    createElement(
      MemoryRouter,
      { initialEntries: [pathname] },
      createElement(RouteSkeleton),
    ),
  );
}

describe("RouteSkeleton", () => {
  it("renders the home skeleton on the dashboard", () => {
    expect(renderAt("/")).toContain("HOME_SKELETON");
  });

  it("renders the tasks skeleton on the tasks screen", () => {
    const html = renderAt("/tasks");

    expect(html).toContain("TASKS_SKELETON");
    expect(html).not.toContain("SEARCH_SKELETON");
  });

  it("renders the search page skeleton on the search screen", () => {
    const html = renderAt("/tasks/search");

    expect(html).toContain("SEARCH_SKELETON");
    expect(html).not.toContain("TASKS_SKELETON");
  });

  it("renders the task detail skeleton on a detail path", () => {
    const html = renderAt("/tasks/42");
    expect(html).toContain("DETAIL_SKELETON");
    expect(html).not.toContain("TASKS_SKELETON");
    expect(html).not.toContain("SEARCH_SKELETON");
  });

  it("renders the edit task skeleton on an edit path", () => {
    const html = renderAt("/tasks/42/edit");

    expect(html).toContain("TASK_EDIT_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the edit task skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/42/edit/");

    expect(html).toContain("TASK_EDIT_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the reminders skeleton on a reminders path", () => {
    const html = renderAt("/tasks/42/reminders");

    expect(html).toContain("REMINDERS_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the reminders skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/42/reminders/");

    expect(html).toContain("REMINDERS_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the priority skeleton on a priority path", () => {
    const html = renderAt("/tasks/42/priority");

    expect(html).toContain("PRIORITY_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the priority skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/42/priority/");

    expect(html).toContain("PRIORITY_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the project skeleton on a project path", () => {
    const html = renderAt("/tasks/42/project");

    expect(html).toContain("PROJECT_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the project skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/42/project/");

    expect(html).toContain("PROJECT_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the labels skeleton on a labels path", () => {
    const html = renderAt("/tasks/42/labels");

    expect(html).toContain("LABELS_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the labels skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/42/labels/");

    expect(html).toContain("LABELS_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the project edit skeleton on the project edit path", () => {
    const html = renderAt("/tasks/projects/7/edit");

    expect(html).toContain("PROJECT_EDIT_SKELETON");
    expect(html).toContain('aria-label="Загружаем проект"');
    expect(html).not.toContain("PROJECT_CREATE_SKELETON");
    expect(html).not.toContain("TASK_EDIT_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
    expect(html).not.toMatch(/>PROJECTS_SKELETON</);
  });

  it("renders the project edit skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/projects/7/edit/");

    expect(html).toContain("PROJECT_EDIT_SKELETON");
    expect(html).toContain('aria-label="Загружаем проект"');
    expect(html).not.toContain("TASK_EDIT_SKELETON");
  });

  it("renders the projects skeleton on the projects path", () => {
    const html = renderAt("/tasks/projects");

    expect(html).toMatch(/>PROJECTS_SKELETON</);
    expect(html).not.toContain("DETAIL_SKELETON");
  });

  it("renders the projects skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/projects/");

    expect(html).toContain("PROJECTS_SKELETON");
    expect(html).not.toContain("ARCHIVE_PROJECTS_SKELETON");
  });

  it("renders the archive skeleton on the projects archive path", () => {
    const html = renderAt("/tasks/projects/archive");

    expect(html).toContain("ARCHIVE_PROJECTS_SKELETON");
    expect(html).not.toMatch(/>PROJECTS_SKELETON</);
  });

  it("renders the archive skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/projects/archive/");

    expect(html).toContain("ARCHIVE_PROJECTS_SKELETON");
    expect(html).not.toMatch(/>PROJECTS_SKELETON</);
  });

  it("renders the project create skeleton on the creation path", () => {
    const html = renderAt("/tasks/projects/new");

    expect(html).toContain("PROJECT_CREATE_SKELETON");
    expect(html).toContain('aria-label="Загружаем создание проекта"');
    expect(html).not.toContain("DETAIL_SKELETON");
    expect(html).not.toMatch(/>PROJECTS_SKELETON</);
  });

  it("renders the project create skeleton with a trailing slash", () => {
    const html = renderAt("/tasks/projects/new/");

    expect(html).toContain("PROJECT_CREATE_SKELETON");
    expect(html).not.toContain("DETAIL_SKELETON");
  });
});
