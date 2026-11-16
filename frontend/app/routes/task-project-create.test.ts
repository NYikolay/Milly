import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import { ApiError, ApiNetworkError } from "~/lib/api/errors";
import type { ProjectCreateFormValues } from "~/lib/projects/project-create";
import type { ProjectResponse } from "~/lib/projects/types";

interface PaletteQueryState {
  data: ColorResponse[] | undefined;
  isPending: boolean;
  isError: boolean;
  refetch: () => void;
}

interface CreateOptions {
  onCreated: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}

interface ViewState {
  colorState: string;
  colors: readonly ColorResponse[];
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

const routeState = vi.hoisted(() => ({
  palette: undefined as PaletteQueryState | undefined,
  queryOptions: undefined as unknown,
  formValues: { name: "", description: "" } as ProjectCreateFormValues,
  formOptions: undefined as unknown,
  createOptions: undefined as CreateOptions | undefined,
  mutate: vi.fn(),
  isPending: false,
  viewProps: undefined as ViewState | undefined,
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
    useEffect: (effect: () => void | (() => void)) => {
      const cleanup = effect();

      routeState.effectCleanup =
        typeof cleanup === "function" ? cleanup : undefined;
    },
  };
});

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: (options: unknown) => {
    routeState.queryOptions = options;

    return routeState.palette;
  },
}));

vi.mock("react-hook-form", () => ({
  useForm: (options: unknown) => {
    routeState.formOptions = options;

    return {
      control: {},
      formState: { errors: {} },
      handleSubmit:
        (handler: (values: ProjectCreateFormValues) => void) => () =>
          handler(routeState.formValues),
      watch: () => routeState.formValues.name,
      reset: vi.fn(),
    };
  },
}));

vi.mock("react-router", () => ({
  useNavigate: () => routeState.navigate,
}));

vi.mock("~/lib/colors/colors-query", () => ({
  colorsQueryOptions: { queryKey: ["colors"], queryFn: vi.fn() },
}));

vi.mock("~/hooks/use-create-project", () => ({
  useCreateProject: (options: CreateOptions) => {
    routeState.createOptions = options;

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

    return createElement("div", null, "CREATE_VIEW");
  },
}));

import TaskProjectCreate, { meta } from "./task-project-create";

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

  return renderToStaticMarkup(createElement(TaskProjectCreate));
}

describe("TaskProjectCreate route", () => {
  beforeEach(() => {
    routeState.stateSlots.length = 0;
    routeState.stateCursor = 0;
    routeState.queryOptions = undefined;
    routeState.palette = {
      data: [BLUE, RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };
    routeState.formValues = { name: "", description: "" };
    routeState.formOptions = undefined;
    routeState.createOptions = undefined;
    routeState.mutate.mockClear();
    routeState.isPending = false;
    routeState.viewProps = undefined;
    routeState.navigate.mockClear();
    routeState.onSelectTab.mockClear();
    routeState.onSelectSegment.mockClear();
    routeState.selection.mockClear();
    routeState.onBackButton = undefined;
    routeState.bottomNavActive = undefined;
    routeState.bottomNavHidden = undefined;
    routeState.bottomNavSelect = undefined;
    routeState.textEntryFocused = false;
    routeState.effectCleanup = undefined;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders the create view with the first active color and default icon", () => {
    const html = renderRoute();

    expect(html).toContain("CREATE_VIEW");
    expect(routeState.viewProps?.colorState).toBe("ready");
    expect(routeState.viewProps?.colors).toEqual([BLUE, RED]);
    expect(routeState.viewProps?.selectedColorId).toBe(BLUE.id);
    expect(routeState.viewProps?.selectedIconKey).toBe("book");
    expect(routeState.viewProps?.isPending).toBe(false);
    expect(routeState.viewProps?.serverNameError).toBeNull();
    expect(routeState.viewProps?.formError).toBeNull();
    expect(routeState.viewProps?.onSelectSegment).toBe(
      routeState.onSelectSegment,
    );
    expect(routeState.queryOptions).toEqual(
      expect.objectContaining({ queryKey: ["colors"] }),
    );
  });

  it("renders the palette loading and error states", () => {
    routeState.palette = {
      data: undefined,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    };
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("loading");
    expect(routeState.viewProps?.selectedColorId).toBeNull();

    const refetch = vi.fn();
    routeState.palette = {
      data: undefined,
      isPending: false,
      isError: true,
      refetch,
    };
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("error");
    routeState.viewProps?.onRetryPalette();
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("keeps the palette ready when cached data fails to refresh", () => {
    routeState.palette = {
      data: [BLUE],
      isPending: false,
      isError: true,
      refetch: vi.fn(),
    };
    renderRoute();

    expect(routeState.viewProps?.colorState).toBe("ready");
  });

  it("selects a color and an icon with selection haptics", () => {
    renderRoute();
    routeState.viewProps?.onSelectColor(RED.id);
    renderRoute();

    expect(routeState.viewProps?.selectedColorId).toBe(RED.id);
    expect(routeState.selection).toHaveBeenCalledTimes(1);

    routeState.viewProps?.onSelectIcon("briefcase");
    renderRoute();

    expect(routeState.viewProps?.selectedIconKey).toBe("briefcase");
    expect(routeState.selection).toHaveBeenCalledTimes(2);
  });

  it("submits the trimmed values with the selected color and icon", () => {
    renderRoute();
    routeState.viewProps?.onSelectColor(RED.id);
    renderRoute();
    routeState.viewProps?.onSelectIcon("briefcase");
    renderRoute();
    routeState.formValues = { name: "  Работа  ", description: "   " };
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).toHaveBeenCalledWith({
      name: "Работа",
      description: null,
      color_id: RED.id,
      icon: "briefcase",
    });
  });

  it("does not submit without a ready color or while pending", () => {
    routeState.palette = {
      data: undefined,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    };
    renderRoute();
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).not.toHaveBeenCalled();

    routeState.palette = {
      data: [BLUE],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };
    routeState.isPending = true;
    renderRoute();
    routeState.viewProps?.onSubmit();

    expect(routeState.mutate).not.toHaveBeenCalled();
  });

  it("navigates to the projects list after success", () => {
    renderRoute();
    routeState.createOptions?.onCreated(project());

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects", {
      replace: true,
    });
  });

  it("does not force navigation after unmount", () => {
    renderRoute();
    routeState.effectCleanup?.();
    routeState.createOptions?.onCreated(project());

    expect(routeState.navigate).not.toHaveBeenCalled();
  });

  it("shows a 409 under the name field", () => {
    renderRoute();
    routeState.createOptions?.onError(
      new ApiError("Conflict", {
        status: 409,
        code: "conflict",
        requestId: "test",
      }),
    );
    renderRoute();

    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );
    expect(routeState.viewProps?.formError).toBeNull();
  });

  it("shows other errors as a general form error", () => {
    renderRoute();
    routeState.createOptions?.onError(new ApiNetworkError("Network"));
    renderRoute();

    expect(routeState.viewProps?.formError).toBe(
      "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    );
    expect(routeState.viewProps?.serverNameError).toBeNull();
  });

  it("clears the server name error when the name changes", () => {
    renderRoute();
    routeState.createOptions?.onError(
      new ApiError("Conflict", {
        status: 409,
        code: "conflict",
        requestId: "test",
      }),
    );
    renderRoute();

    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );

    routeState.viewProps?.onNameChange();
    renderRoute();

    expect(routeState.viewProps?.serverNameError).toBeNull();
    expect(routeState.viewProps?.formError).toBeNull();
  });

  it("clears the general error but keeps the name error on description change", () => {
    renderRoute();
    routeState.createOptions?.onError(
      new ApiError("Conflict", {
        status: 409,
        code: "conflict",
        requestId: "test",
      }),
    );
    renderRoute();
    routeState.createOptions?.onError(new ApiNetworkError("Network"));
    renderRoute();

    expect(routeState.viewProps?.formError).toBe(
      "Не удалось подключиться. Проверьте сеть и попробуйте ещё раз.",
    );
    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );

    routeState.viewProps?.onDescriptionChange();
    renderRoute();

    expect(routeState.viewProps?.formError).toBeNull();
    expect(routeState.viewProps?.serverNameError).toBe(
      "Проект с таким названием уже есть",
    );
  });

  it("ignores errors after unmount", () => {
    renderRoute();
    routeState.effectCleanup?.();
    routeState.createOptions?.onError(new ApiNetworkError("Network"));
    renderRoute();

    expect(routeState.viewProps?.formError).toBeNull();
    expect(routeState.viewProps?.serverNameError).toBeNull();
  });

  it("uses the tasks bottom navigation", () => {
    renderRoute();

    expect(routeState.bottomNavActive).toBe("tasks");
    expect(routeState.bottomNavHidden).toBe(false);
    expect(routeState.bottomNavSelect).toBe(routeState.onSelectTab);
  });

  it("hides the bottom navigation while a form field is focused", () => {
    routeState.textEntryFocused = true;

    renderRoute();

    expect(routeState.bottomNavHidden).toBe(true);
  });

  it("returns to the list without history", () => {
    vi.stubGlobal("window", { history: { state: {} } });

    renderRoute();
    routeState.onBackButton?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/projects");
    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("goes back through history when possible", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.onBackButton?.();

    expect(routeState.navigate).toHaveBeenCalledWith(-1);
    expect(routeState.selection).toHaveBeenCalledTimes(1);
  });

  it("returns the public meta title and description", () => {
    expect(meta({} as never)).toContainEqual({
      title: "Создание проекта — Milly",
    });
    expect(meta({} as never)).toContainEqual({
      name: "description",
      content: "Создание проекта в Milly",
    });
  });
});
