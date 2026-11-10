import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { PROJECT_DELETE_ERROR } from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";

import type { ProjectDeleteFlow } from "./use-project-delete-flow";

interface MutationState {
  isPending: boolean;
  isError: boolean;
  error: Error | null;
  mutate: (projectId: number) => void;
  reset: () => void;
}

const flowState = vi.hoisted(() => ({
  mutation: undefined as MutationState | undefined,
  onDeleted: undefined as (() => void) | undefined,
  selection: vi.fn(),
  stateSlots: [] as unknown[],
  stateCursor: 0,
  flow: undefined as ProjectDeleteFlow | undefined,
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();

  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = flowState.stateCursor++;

      if (!(index in flowState.stateSlots)) {
        flowState.stateSlots[index] =
          typeof initial === "function" ? (initial as () => unknown)() : initial;
      }

      function setState(next: unknown): void {
        const previous = flowState.stateSlots[index];

        flowState.stateSlots[index] =
          typeof next === "function"
            ? (next as (previous: unknown) => unknown)(previous)
            : next;
      }

      return [flowState.stateSlots[index], setState];
    },
  };
});

vi.mock("~/hooks/use-delete-project", () => ({
  useDeleteProject: (onDeleted: () => void) => {
    flowState.onDeleted = onDeleted;

    return flowState.mutation;
  },
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      selection: flowState.selection,
      impact: () => undefined,
      notification: () => undefined,
    },
  }),
}));

import { useProjectDeleteFlow } from "./use-project-delete-flow";

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "Работа",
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

function Probe(): null {
  flowState.flow = useProjectDeleteFlow();

  return null;
}

function renderFlow(): ProjectDeleteFlow {
  flowState.stateCursor = 0;
  renderToStaticMarkup(createElement(Probe));

  if (!flowState.flow) {
    throw new Error("useProjectDeleteFlow was not rendered");
  }

  return flowState.flow;
}

describe("useProjectDeleteFlow", () => {
  beforeEach(() => {
    flowState.stateSlots.length = 0;
    flowState.stateCursor = 0;
    flowState.mutation = mutation();
    flowState.onDeleted = undefined;
    flowState.selection.mockClear();
    flowState.flow = undefined;
  });

  it("resets the mutation and opens the modal with the project", () => {
    const deleteMutation = mutation();

    flowState.mutation = deleteMutation;

    const initial = renderFlow();

    expect(initial.deleteTarget).toBeNull();
    expect(initial.modalProps.open).toBe(false);

    initial.openDelete(project({ id: 10, name: "Дом" }));

    expect(deleteMutation.reset).toHaveBeenCalledTimes(1);
    expect(flowState.selection).toHaveBeenCalledTimes(1);

    const opened = renderFlow();

    expect(opened.deleteTarget?.id).toBe(10);
    expect(opened.modalProps.open).toBe(true);
    expect(opened.modalProps.projectName).toBe("Дом");
  });

  it("confirms the deletion with the target id", () => {
    const deleteMutation = mutation();

    flowState.mutation = deleteMutation;

    const initial = renderFlow();

    initial.confirmDelete();

    expect(deleteMutation.mutate).not.toHaveBeenCalled();

    initial.openDelete(project({ id: 10 }));
    renderFlow().confirmDelete();

    expect(deleteMutation.mutate).toHaveBeenCalledWith(10);
  });

  it("closes and resets the flow when the modal is dismissed", () => {
    const deleteMutation = mutation();

    flowState.mutation = deleteMutation;

    const initial = renderFlow();

    initial.openDelete(project());

    expect(deleteMutation.reset).toHaveBeenCalledTimes(1);

    renderFlow().modalProps.onOpenChange(false);

    expect(deleteMutation.reset).toHaveBeenCalledTimes(2);

    expect(renderFlow().modalProps.open).toBe(false);
  });

  it("does not close while the deletion is pending", () => {
    const deleteMutation = mutation({ isPending: true });

    flowState.mutation = deleteMutation;

    const initial = renderFlow();

    initial.openDelete(project());
    renderFlow().modalProps.onOpenChange(false);

    expect(deleteMutation.reset).toHaveBeenCalledTimes(1);

    const after = renderFlow();

    expect(after.modalProps.open).toBe(true);
    expect(after.modalProps.isPending).toBe(true);
  });

  it("closes the modal after a successful or 404 deletion", () => {
    const deleteMutation = mutation();

    flowState.mutation = deleteMutation;

    const initial = renderFlow();

    initial.openDelete(project());
    renderFlow();

    flowState.onDeleted?.();

    expect(deleteMutation.reset).toHaveBeenCalledTimes(2);
    expect(renderFlow().modalProps.open).toBe(false);
  });

  it("shows the delete error for non-404 failures", () => {
    flowState.mutation = mutation({
      isError: true,
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
    });

    const flow = renderFlow();

    expect(flow.deleteError).toBe(PROJECT_DELETE_ERROR);
    expect(flow.modalProps.error).toBe(PROJECT_DELETE_ERROR);
  });

  it("suppresses the delete error for a 404", () => {
    flowState.mutation = mutation({
      isError: true,
      error: new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
    });

    const flow = renderFlow();

    expect(flow.deleteError).toBeNull();
    expect(flow.modalProps.error).toBeNull();
  });
});
