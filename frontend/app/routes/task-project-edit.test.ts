import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, ApiNetworkError } from "~/lib/api/errors";
import type { ColorResponse } from "~/lib/colors/types";
import type { ProjectCreateFormValues } from "~/lib/projects/project-create";
import type { ProjectResponse } from "~/lib/projects/types";

interface ProjectQueryState {
  isPending: boolean;
  isError: boolean;
  data: ProjectResponse | undefined;
  error?: Error | null;
  refetch?: () => void;
}

interface ProjectQueryOptions {
  enabled?: boolean;
  initialData?: ProjectResponse;
  queryKey?: readonly unknown[];
}

interface UpdateOptions {
  projectId: number;
  onUpdated: (updated: ProjectResponse) => void;
  onError: (error: Error) => void;
}

interface ViewState {
  mode?: "create" | "edit";
  colorState: string;
  colors: readonly ColorResponse[];
  form: {
    getValues: (name: keyof ProjectCreateFormValues) => string;
  };
  selectedColorId: number | null;
  selectedIconKey: string;
  isPending: boolean;
  serverNameError: string | null;
  formError: string | null;
  onSelectColor: (colorId: number) => void;
  onSelectIcon: (key: string) => void;
  onNameChange: () => void;
  onDescriptionChange: () => void;
  onRetryPalette: () => void;
  onSelectSegment: (id: string) => void;
  onSubmit: () => void;
}

interface ErrorState {
  kind: "not-found" | "load-error";
  onBack: () => void;
  onRetry?: () => void;
}

interface SkeletonState {
  mode?: "create" | "edit";
}

const routeState = vi.hoisted(() => ({
  params: { id: "10" } as Record<string, string | undefined>,
  query: undefined as ProjectQueryState | undefined,
  queryOptions: undefined as ProjectQueryOptions | undefined,
  cachedProject: undefined as ProjectResponse | undefined,
  colors: undefined as ColorResponse[] | undefined,
  colorsPending: false,
  colorsError: false,
  refetchColors: vi.fn(),
  mutation: undefined as UpdateOptions | undefined,
  mutate: vi.fn(),
  isPending: false,
  formValues: { name: "", description: "" } as ProjectCreateFormValues,
  formOptions: undefined as
    | { defaultValues?: ProjectCreateFormValues }
    | undefined,
  viewProps: undefined as ViewState | undefined,
  errorProps: undefined as ErrorState | undefined,
  skeletonProps: undefined as SkeletonState | undefined,
  navigate: vi.fn(),
  onSelectTab: vi.fn(),
  onSelectSegment: vi.fn(),
  selection: vi.fn(),
  onBackButton: undefined as (() => void) | undefined,
  bottomNavActive: undefined as string | undefined,
  bottomNavHidden: undefined as boolean | undefined,
  bottomNavSelect: undefined as ((id: string) => void) | undefined,
  textEntryFocused: false,
  stateSlots: [] as unknown[],
  stateCursor: 0,
  effectCleanup: undefined as (() => void) | undefined,
  render: undefined as (() => string) | undefined,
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
        routeState.render?.();
      }

      return [routeState.stateSlots[index], setState];
    },
    useEffect: (effect: () => void | (() => void)) => {
      const cleanup = effect();

      routeState.effectCleanup =
        typeof cleanup === "function" ? cleanup : undefined;
    },
  };
});

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: (options: { queryKey?: readonly unknown[] }) => {
    if (options.queryKey?.[0] === "colors") {
      return {
        data: routeState.colors,
        isPending: routeState.colorsPending,
        isError: routeState.colorsError,
        refetch: routeState.refetchColors,
      };
    }

    routeState.queryOptions = options;

    return routeState.query;
  },
  useQueryClient: () => ({
    getQueryData: (_queryKey: readonly unknown[]) =>
      routeState.cachedProject === undefined
        ? undefined
        : [routeState.cachedProject],
  }),
}));

vi.mock("react-hook-form", () => ({
  useForm: (options: { defaultValues?: ProjectCreateFormValues }) => {
    routeState.formOptions = options;

    return {
      control: {},
      formState: { errors: {} },
      getValues: (name: keyof ProjectCreateFormValues) =>
        options.defaultValues?.[name] ?? "",
      handleSubmit:
        (handler: (values: ProjectCreateFormValues) => void) => () =>
          handler(routeState.formValues),
      watch: (name: keyof ProjectCreateFormValues) =>
        routeState.formValues[name] ?? options.defaultValues?.[name] ?? "",
    };
  },
}));

vi.mock("react-router", () => ({
  useParams: () => routeState.params,
  useNavigate: () => routeState.navigate,
}));

vi.mock("~/lib/colors/colors-query", () => ({
  colorsQueryOptions: { queryKey: ["colors"], queryFn: vi.fn() },
}));

vi.mock("~/hooks/use-update-project", () => ({
  useUpdateProject: (options: UpdateOptions) => {
    routeState.mutation = options;

    return {
      mutate: routeState.mutate,
      isPending: routeState.isPending,
    };
  },
}));

vi.mock("~/hooks/use-bottom-navigation", () => ({
  useBottomNavigation: () => routeState.onSelectTab,
}));

vi.mock("~/hooks/use-text-entry-focus", () => ({
  useTextEntryFocus: () => ({
    isTextEntryFocused: routeState.textEntryFocused,
    onFocus: () => undefined,
    onBlur: () => undefined,
  }),
}));

vi.mock("~/hooks/use-task-segment-navigation", () => ({
  useTaskSegmentNavigation: () => routeState.onSelectSegment,
}));

vi.mock("~/hooks/use-telegram-back-button", () => ({
  useTelegramBackButton: (onBack: () => void) => {
    routeState.onBackButton = onBack;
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
    hidden,
    onSelect,
  }: {
    active?: string;
    hidden?: boolean;
    onSelect?: (id: string) => void;
  }) => {
    routeState.bottomNavActive = active;
    routeState.bottomNavHidden = hidden;
    routeState.bottomNavSelect = onSelect;

    return null;
  },
}));

vi.mock("~/components/tasks/projects/project-create-view", () => ({
  ProjectCreateView: (props: ViewState) => {
    routeState.viewProps = props;

    return createElement("div", null, "EDIT_VIEW");
  },
}));

vi.mock("~/components/tasks/projects/project-create-skeleton", () => ({
  ProjectCreateSkeleton: (props: SkeletonState) => {
    routeState.skeletonProps = props;

    return createElement("div", null, "SKELETON");
  },
}));

vi.mock("~/components/tasks/projects/project-edit-error", () => ({
  ProjectEditError: (props: ErrorState) => {
    routeState.errorProps = props;

    return createElement("div", null, `ERROR:${props.kind}`);
  },
}));

import TaskProjectEdit, { meta } from "./task-project-edit";

const BLUE: ColorResponse = {
  id: 1,
  slug: "blue",
  name: "Синий",
  hex: "#2563EB",
};
const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "Работа",
    description: null,
    icon: "briefcase",
    color: BLUE,
    progress: { total: 0, completed: 0, remaining: 0 },
    archived_at: null,
    created_at: "2026-11-10T10:00:00.000Z",
    updated_at: "2026-11-10T10:00:00.000Z",
    ...overrides,
  };
}

function renderRoute(): string {
  routeState.stateCursor = 0;
  routeState.render = renderRoute;

  return renderToStaticMarkup(createElement(TaskProjectEdit));
}

describe("TaskProjectEdit route", () => {
  beforeEach(() => {
    routeState.params = { id: "10" };
    routeState.query = {
      isPending: false,
      isError: false,
      data: project(),
      error: null,
      refetch: vi.fn(),
    };
    routeState.queryOptions = undefined;
    routeState.cachedProject = project();
    routeState.colors = [BLUE, RED];
    routeState.colorsPending = false;
    routeState.colorsError = false;
    routeState.refetchColors.mockClear();
    routeState.mutation = undefined;
    routeState.mutate.mockClear();
    routeState.isPending = false;
    routeState.formValues = { name: "", description: "" };
    routeState.formOptions = undefined;
    routeState.viewProps = undefined;
    routeState.errorProps = undefined;
    routeState.skeletonProps = undefined;
    routeState.navigate.mockClear();
    routeState.onSelectTab.mockClear();
    routeState.onSelectSegment.mockClear();
    routeState.selection.mockClear();
    routeState.onBackButton = undefined;
    routeState.bottomNavActive = undefined;
    routeState.bottomNavHidden = undefined;
    routeState.bottomNavSelect = undefined;
    routeState.textEntryFocused = false;
    routeState.stateSlots.length = 0;
    routeState.stateCursor = 0;
    routeState.effectCleanup = undefined;
    routeState.render = undefined;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the edit skeleton while the project is loading", () => {
    routeState.query = { isPending: true, isError: false, data: undefined };
    expect(renderRoute()).toContain("SKELETON");
    expect(routeState.skeletonProps?.mode).toBe("edit");
  });

  it("shows not found for an invalid id or 404", () => {
    routeState.params = { id: "abc" };
    expect(renderRoute()).toContain("ERROR:not-found");
  });

  it("renders the prefilled edit form for a loaded project", () => {
    routeState.query = {
      isPending: false,
      isError: false,
      data: project({ name: "Работа" }),
    };
    expect(renderRoute()).toContain("EDIT_VIEW");
    expect(routeState.viewProps?.mode).toBe("edit");
    expect(routeState.viewProps?.form.getValues("name")).toBe("Работа");
    expect(routeState.viewProps?.selectedIconKey).toBe("briefcase");
  });

  it("works on a direct URL without cached lists", () => {
    routeState.cachedProject = undefined;
    routeState.query = {
      isPending: false,
      isError: false,
      data: project({ id: 7, name: "Работа" }),
    };

    expect(renderRoute()).toContain("EDIT_VIEW");
    expect(routeState.queryOptions?.enabled).toBe(true);
    expect(routeState.queryOptions?.initialData).toBeUndefined();
  });

  it("falls back to the first palette color when the project color is inactive", () => {
    routeState.colors = [RED, BLUE];
    routeState.query = {
      isPending: false,
      isError: false,
      data: project({
        color: { id: 99, slug: "old", name: "Старый", hex: "#000000" },
      }),
    };

    renderRoute();

    expect(routeState.viewProps?.selectedColorId).toBe(RED.id);
  });

  it("maps a duplicate-name PATCH error to the name field", () => {
    routeState.query = {
      isPending: false,
      isError: false,
      data: project(),
    };
    renderRoute();
    routeState.mutation?.onError(
      new ApiError("Conflict", {
        status: 409,
        code: "conflict",
        requestId: "test",
      }),
    );

    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );
    expect(routeState.viewProps?.formError).toBeNull();
  });

  it("prefills the description and falls back to the default icon", () => {
    routeState.query = {
      isPending: false,
      isError: false,
      data: project({ description: "Описание", icon: null }),
    };

    renderRoute();

    expect(routeState.viewProps?.form.getValues("description")).toBe(
      "Описание",
    );
    expect(routeState.viewProps?.selectedIconKey).toBe("book");
  });

  it("enables the detail query for a valid id and disables it for an invalid id", () => {
    renderRoute();

    expect(routeState.queryOptions?.enabled).toBe(true);
    expect(routeState.queryOptions?.initialData).toEqual(project());

    routeState.params = { id: "0" };
    renderRoute();

    expect(routeState.queryOptions?.enabled).toBe(false);
    expect(routeState.queryOptions?.initialData).toBeUndefined();
  });

  it("uses the cached project as initial data", () => {
    routeState.cachedProject = project({ name: "Из кэша" });

    renderRoute();

    expect(routeState.queryOptions?.initialData).toEqual(
      project({ name: "Из кэша" }),
    );
  });

  it("shows not found for a 404 load error", () => {
    routeState.query = {
      isPending: false,
      isError: true,
      data: undefined,
      error: new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    };

    expect(renderRoute()).toContain("ERROR:not-found");
  });

  it("shows a load error for a non-404 failure and retries the query", () => {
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

    expect(renderRoute()).toContain("ERROR:load-error");

    routeState.errorProps?.onRetry?.();

    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("submits all four fields with trimmed values", () => {
    renderRoute();
    routeState.viewProps?.onSelectColor(RED.id);
    routeState.viewProps?.onSelectIcon("book");
    routeState.formValues = { name: "  Работа  ", description: "   " };
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).toHaveBeenCalledWith({
      name: "Работа",
      description: null,
      color_id: RED.id,
      icon: "book",
    });
  });

  it("does not submit while pending or without a ready palette", () => {
    routeState.isPending = true;
    renderRoute();
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).not.toHaveBeenCalled();

    routeState.isPending = false;
    routeState.colors = [];
    renderRoute();
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).not.toHaveBeenCalled();
  });

  it("retries the palette", () => {
    routeState.colorsPending = true;
    routeState.colors = undefined;
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("loading");

    routeState.viewProps?.onRetryPalette();

    expect(routeState.refetchColors).toHaveBeenCalledTimes(1);
  });

  it("goes back after success when history allows", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.mutation?.onUpdated(project({ name: "Новое название" }));

    expect(routeState.navigate).toHaveBeenCalledWith(-1);
  });

  it("falls back to the projects list after success without history", () => {
    vi.stubGlobal("window", { history: { state: {} } });

    renderRoute();
    routeState.mutation?.onUpdated(project({ name: "Новое название" }));

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects", {
      replace: true,
    });
  });

  it("does not force navigation after unmount", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.effectCleanup?.();
    routeState.mutation?.onUpdated(project({ name: "Новое название" }));

    expect(routeState.navigate).not.toHaveBeenCalled();
  });

  it("shows other PATCH errors as a general form error", () => {
    renderRoute();
    routeState.mutation?.onError(new ApiNetworkError("Network"));

    expect(routeState.viewProps?.formError).toBe(
      "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    );
    expect(routeState.viewProps?.serverNameError).toBeNull();
  });

  it("maps a 404 PATCH error to the form error", () => {
    renderRoute();
    routeState.mutation?.onError(
      new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    );

    expect(routeState.viewProps?.formError).toBe("Проект не найден");
    expect(routeState.viewProps?.serverNameError).toBeNull();
  });

  it("clears the server name error when the name changes", () => {
    renderRoute();
    routeState.mutation?.onError(
      new ApiError("Conflict", {
        status: 409,
        code: "conflict",
        requestId: "test",
      }),
    );

    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );

    routeState.viewProps?.onNameChange();

    expect(routeState.viewProps?.serverNameError).toBeNull();
    expect(routeState.viewProps?.formError).toBeNull();
  });

  it("ignores errors after unmount", () => {
    renderRoute();
    routeState.effectCleanup?.();
    routeState.mutation?.onError(new ApiNetworkError("Network"));

    expect(routeState.viewProps?.formError).toBeNull();
    expect(routeState.viewProps?.serverNameError).toBeNull();
  });

  it("uses the tasks bottom navigation and the projects segment", () => {
    renderRoute();

    expect(routeState.bottomNavActive).toBe("tasks");
    expect(routeState.bottomNavHidden).toBe(false);
    expect(routeState.bottomNavSelect).toBe(routeState.onSelectTab);
    expect(routeState.viewProps?.onSelectSegment).toBe(
      routeState.onSelectSegment,
    );
  });

  it("hides the bottom navigation while a form field is focused", () => {
    routeState.textEntryFocused = true;

    renderRoute();

    expect(routeState.bottomNavHidden).toBe(true);
  });

  it("goes back through history on the back button", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.onBackButton?.();

    expect(routeState.navigate).toHaveBeenCalledWith(-1);
    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("returns to the projects list without history", () => {
    vi.stubGlobal("window", { history: { state: {} } });

    renderRoute();
    routeState.onBackButton?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects");
    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("returns the public meta title and description", () => {
    expect(meta({} as never)).toContainEqual({
      title: "Редактирование проекта — Milly",
    });
    expect(meta({} as never)).toContainEqual({
      name: "description",
      content: "Редактирование проекта в Milly",
    });
  });
});
