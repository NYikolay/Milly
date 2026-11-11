import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TaskSegmentId } from "~/components/tasks/task-segments";
import { ApiError } from "~/lib/api/errors";
import type { ProjectOverview } from "~/lib/projects/project-overview";
import { PROJECT_DELETE_ERROR } from "~/lib/projects/project-toasts";
import { projectsOverviewQueryOptions } from "~/lib/projects/projects-query";
import type { ProjectResponse } from "~/lib/projects/types";

interface OverviewQueryState {
  isPending: boolean;
  isError: boolean;
  data: ProjectResponse[] | undefined;
  error: Error | null;
  refetch: () => void;
}

interface MutationState {
  isPending: boolean;
  isError: boolean;
  error: Error | null;
  mutate: (projectId: number) => void;
  reset: () => void;
}

interface ProjectsViewState {
  overview: ProjectOverview;
  showAll: boolean;
  openMenuProjectId: number | null;
  inlineError: ReactNode;
  onSelectSegment: (id: TaskSegmentId) => void;
  onOpenArchive: () => void;
  onShowAll: () => void;
  onOpenMenu: (projectId: number) => void;
  onCloseMenu: () => void;
  onEdit: (projectId: number) => void;
  onArchive: (projectId: number) => void;
  onDelete: (project: ProjectResponse) => void;
}

interface ProjectsErrorViewState {
  variant: "list" | "archive";
  onRetry: () => void;
  onSelectSegment: (id: TaskSegmentId) => void;
}

interface InlineErrorState {
  onRetry: () => void;
}

interface DeleteModalState {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectName: string;
  isPending: boolean;
  error: string | null;
  onConfirm: () => void;
}

const routeState = vi.hoisted(() => ({
  queryOptions: undefined as unknown,
  query: undefined as OverviewQueryState | undefined,
  archiveMutation: undefined as MutationState | undefined,
  deleteMutation: undefined as MutationState | undefined,
  deleteOnDeleted: undefined as (() => void) | undefined,
  viewProps: undefined as ProjectsViewState | undefined,
  errorProps: undefined as ProjectsErrorViewState | undefined,
  inlineErrorProps: undefined as InlineErrorState | undefined,
  modalProps: undefined as DeleteModalState | undefined,
  fabOnClick: undefined as (() => void) | undefined,
  bottomNavActive: undefined as string | undefined,
  bottomNavSelect: undefined as ((id: string) => void) | undefined,
  onSelectTab: vi.fn(),
  onSelectSegment: vi.fn(),
  navigate: vi.fn(),
  selection: vi.fn(),
  stateSlots: [] as unknown[],
  stateCursor: 0,
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();

  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = routeState.stateCursor++;

      if (!(index in routeState.stateSlots)) {
        routeState.stateSlots[index] =
          typeof initial === "function" ? (initial as () => unknown)() : initial;
      }

      function setState(next: unknown): void {
        const previous = routeState.stateSlots[index];

        routeState.stateSlots[index] =
          typeof next === "function"
            ? (next as (previous: unknown) => unknown)(previous)
            : next;
      }

      return [routeState.stateSlots[index], setState];
    },
  };
});

vi.mock("react-router", () => ({
  useNavigate: () => routeState.navigate,
}));

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: (options: unknown) => {
    routeState.queryOptions = options;

    return routeState.query;
  },
}));

vi.mock("~/hooks/use-bottom-navigation", () => ({
  useBottomNavigation: () => routeState.onSelectTab,
}));

vi.mock("~/hooks/use-task-segment-navigation", () => ({
  useTaskSegmentNavigation: () => routeState.onSelectSegment,
}));

vi.mock("~/hooks/use-archive-project", () => ({
  useArchiveProject: () => routeState.archiveMutation,
}));

vi.mock("~/hooks/use-delete-project", () => ({
  useDeleteProject: (onDeleted: () => void) => {
    routeState.deleteOnDeleted = onDeleted;

    return routeState.deleteMutation;
  },
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      selection: routeState.selection,
      impact: () => undefined,
      notification: () => undefined,
    },
  }),
}));

vi.mock("~/components/home/bottom-navigation-dock", () => ({
  BottomNavigationDock: ({
    active,
    onSelect,
  }: {
    active?: string;
    onSelect: (id: string) => void;
  }) => {
    routeState.bottomNavActive = active;
    routeState.bottomNavSelect = onSelect;

    return null;
  },
}));

vi.mock("~/components/tasks/projects/projects-view", () => ({
  ProjectsView: (props: ProjectsViewState) => {
    routeState.viewProps = props;

    return createElement("div", null, "VIEW", props.inlineError);
  },
}));

vi.mock("~/components/tasks/projects/projects-page-skeleton", () => ({
  ProjectsPageSkeleton: () => createElement("div", null, "SKELETON"),
}));

vi.mock("~/components/tasks/projects/create-project-fab", () => ({
  CreateProjectFab: ({ onClick }: { onClick: () => void }) => {
    routeState.fabOnClick = onClick;

    return createElement("div", null, "FAB");
  },
}));

vi.mock("~/components/tasks/projects/projects-error-view", () => ({
  ProjectsErrorView: (props: ProjectsErrorViewState) => {
    routeState.errorProps = props;

    return createElement("div", null, `ERROR:${props.variant}`);
  },
}));

vi.mock("~/components/tasks/projects/projects-inline-error", () => ({
  ProjectsInlineError: (props: InlineErrorState) => {
    routeState.inlineErrorProps = props;

    return createElement("div", null, "INLINE");
  },
}));

vi.mock("~/components/tasks/projects/delete-project-modal", () => ({
  DeleteProjectModal: (props: DeleteModalState) => {
    routeState.modalProps = props;

    return createElement(
      "div",
      null,
      props.open ? "MODAL_OPEN" : "MODAL_CLOSED",
      props.error ?? "",
    );
  },
}));

import TaskProjects, { meta } from "./task-projects";

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "Работа",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Голубой", hex: "#1685FF" },
    progress: { total: 10, completed: 7, remaining: 3 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

function mutation(overrides: Partial<MutationState> = {}): MutationState {
  return {
    isPending: false,
    isError: false,
    error: null,
    mutate: vi.fn(),
    reset: vi.fn(),
    ...overrides,
  };
}

function renderRoute(): string {
  routeState.stateCursor = 0;

  return renderToStaticMarkup(createElement(TaskProjects));
}

describe("TaskProjects route", () => {
  beforeEach(() => {
    routeState.stateSlots.length = 0;
    routeState.stateCursor = 0;
    routeState.queryOptions = undefined;
    routeState.query = {
      isPending: false,
      isError: false,
      data: [],
      error: null,
      refetch: vi.fn(),
    };
    routeState.archiveMutation = mutation();
    routeState.deleteMutation = mutation();
    routeState.deleteOnDeleted = undefined;
    routeState.viewProps = undefined;
    routeState.errorProps = undefined;
    routeState.inlineErrorProps = undefined;
    routeState.modalProps = undefined;
    routeState.fabOnClick = undefined;
    routeState.bottomNavActive = undefined;
    routeState.bottomNavSelect = undefined;
    routeState.onSelectTab.mockClear();
    routeState.onSelectSegment.mockClear();
    routeState.navigate.mockClear();
    routeState.selection.mockClear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the skeleton while the overview is loading", () => {
    routeState.query = {
      isPending: true,
      isError: false,
      data: undefined,
      error: null,
      refetch: vi.fn(),
    };

    const html = renderRoute();

    expect(html).toContain("SKELETON");
    expect(html).not.toContain("VIEW");
  });

  it("shows the list error with retry when there is no cached data", () => {
    const refetch = vi.fn();

    routeState.query = {
      isPending: false,
      isError: true,
      data: undefined,
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      refetch,
    };

    const html = renderRoute();

    expect(html).toContain("ERROR:list");
    expect(routeState.errorProps?.variant).toBe("list");
    expect(routeState.errorProps?.onSelectSegment).toBe(
      routeState.onSelectSegment,
    );

    routeState.errorProps?.onRetry();

    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("renders the overview and the segment navigation", () => {
    routeState.query = {
      isPending: false,
      isError: false,
      data: [
        project({ id: 10, progress: { total: 10, completed: 7, remaining: 3 } }),
        project({ id: 11, progress: { total: 5, completed: 3, remaining: 2 } }),
        project({
          id: 12,
          archived_at: "2026-11-02T10:00:00.000Z",
          progress: { total: 9, completed: 9, remaining: 0 },
        }),
      ],
      error: null,
      refetch: vi.fn(),
    };

    const html = renderRoute();

    expect(html).toContain("VIEW");
    expect(html).toContain("calc(145px");
    expect(routeState.queryOptions).toBe(projectsOverviewQueryOptions);
    expect(routeState.viewProps?.overview.active.map((item) => item.id)).toEqual(
      [10, 11],
    );
    expect(
      routeState.viewProps?.overview.archived.map((item) => item.id),
    ).toEqual([12]);
    expect(routeState.viewProps?.overview.stats).toEqual({
      activeCount: 2,
      plannedTasks: 5,
      completedTasks: 9,
    });
    expect(routeState.viewProps?.showAll).toBe(false);
    expect(routeState.viewProps?.openMenuProjectId).toBeNull();
    expect(routeState.viewProps?.inlineError).toBeNull();
    expect(routeState.viewProps?.onSelectSegment).toBe(
      routeState.onSelectSegment,
    );
  });

  it("passes an inline error when cached data fails to refresh", () => {
    const refetch = vi.fn();

    routeState.query = {
      isPending: false,
      isError: true,
      data: [project()],
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      refetch,
    };

    const html = renderRoute();

    expect(html).toContain("VIEW");
    expect(html).toContain("INLINE");

    routeState.inlineErrorProps?.onRetry();

    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("opens project creation with a selection haptic", () => {
    renderRoute();

    routeState.fabOnClick?.();

    expect(routeState.selection).toHaveBeenCalledTimes(1);
    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects/new");
  });

  it("fires selection when opening the archive row", () => {
    renderRoute();

    routeState.viewProps?.onOpenArchive();

    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("fires selection and reveals all projects", () => {
    renderRoute();

    routeState.viewProps?.onShowAll();

    expect(routeState.selection).toHaveBeenCalledTimes(1);

    renderRoute();

    expect(routeState.viewProps?.showAll).toBe(true);
  });

  it("opens and closes the project menu", () => {
    renderRoute();

    routeState.viewProps?.onOpenMenu(10);

    renderRoute();

    expect(routeState.viewProps?.openMenuProjectId).toBe(10);

    routeState.viewProps?.onCloseMenu();

    renderRoute();

    expect(routeState.viewProps?.openMenuProjectId).toBeNull();
  });

  it("opens project editing with a selection haptic and closes the menu", () => {
    renderRoute();
    routeState.viewProps?.onOpenMenu(1);
    renderRoute();
    routeState.viewProps?.onEdit(1);

    expect(routeState.selection).toHaveBeenCalledTimes(2);
    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects/1/edit");

    renderRoute();

    expect(routeState.viewProps?.openMenuProjectId).toBeNull();
  });

  it("archives a project and closes the menu", () => {
    const archiveMutation = mutation();

    routeState.archiveMutation = archiveMutation;

    renderRoute();
    routeState.viewProps?.onOpenMenu(10);
    renderRoute();
    routeState.viewProps?.onArchive(10);

    expect(archiveMutation.mutate).toHaveBeenCalledWith(10);
    expect(routeState.selection).toHaveBeenCalledTimes(2);

    renderRoute();

    expect(routeState.viewProps?.openMenuProjectId).toBeNull();
  });

  it("opens the delete modal with the project name and confirms deletion", () => {
    const deleteMutation = mutation();

    routeState.deleteMutation = deleteMutation;

    renderRoute();
    routeState.viewProps?.onOpenMenu(10);
    renderRoute();
    routeState.viewProps?.onDelete(project({ id: 10, name: "Дом" }));

    expect(deleteMutation.reset).toHaveBeenCalledTimes(1);

    renderRoute();

    expect(routeState.viewProps?.openMenuProjectId).toBeNull();
    expect(routeState.modalProps?.open).toBe(true);
    expect(routeState.modalProps?.projectName).toBe("Дом");

    routeState.modalProps?.onConfirm();

    expect(deleteMutation.mutate).toHaveBeenCalledWith(10);
  });

  it("closes the delete modal when the project is deleted", () => {
    routeState.deleteMutation = mutation();

    renderRoute();
    routeState.viewProps?.onDelete(project());
    renderRoute();

    expect(routeState.modalProps?.open).toBe(true);

    routeState.deleteOnDeleted?.();

    renderRoute();

    expect(routeState.modalProps?.open).toBe(false);
  });

  it("resets and closes the modal when it is dismissed", () => {
    const deleteMutation = mutation();

    routeState.deleteMutation = deleteMutation;

    renderRoute();
    routeState.viewProps?.onDelete(project());
    renderRoute();
    routeState.modalProps?.onOpenChange(false);

    expect(deleteMutation.reset).toHaveBeenCalledTimes(2);

    renderRoute();

    expect(routeState.modalProps?.open).toBe(false);
  });

  it("passes the delete error for non-404 failures", () => {
    routeState.deleteMutation = mutation({
      isError: true,
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
    });

    renderRoute();

    expect(routeState.modalProps?.error).toBe(PROJECT_DELETE_ERROR);
  });

  it("does not show a delete error for a 404", () => {
    routeState.deleteMutation = mutation({
      isError: true,
      error: new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    });

    renderRoute();

    expect(routeState.modalProps?.error).toBeNull();
  });

  it("passes the delete pending state to the modal", () => {
    routeState.deleteMutation = mutation({ isPending: true });

    renderRoute();

    expect(routeState.modalProps?.isPending).toBe(true);
  });

  it("uses the tasks bottom navigation", () => {
    renderRoute();

    expect(routeState.bottomNavActive).toBe("tasks");
    expect(routeState.bottomNavSelect).toBe(routeState.onSelectTab);
  });

  it("returns the public meta title and description", () => {
    expect(meta({} as never)).toContainEqual({
      title: "Проекты — Milly",
    });
    expect(meta({} as never)).toContainEqual({
      name: "description",
      content: "Проекты в Milly",
    });
  });
});
