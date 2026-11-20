import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TaskDeleteScope } from "~/lib/tasks/types";

import {
  DELETE_TASK_SCOPE_OPTIONS,
  DeleteTaskScopeSheet,
  selectDeleteTaskScope,
  type DeleteTaskScopeSheetProps,
} from "./delete-task-scope-sheet";

const modal = vi.hoisted(() => ({
  props: undefined as Record<string, unknown> | undefined,
}));

vi.mock("~/components/ui/modal", () => ({
  Modal: (props: { children: ReactNode } & Record<string, unknown>) => {
    modal.props = props;
    return createElement("div", null, props.children);
  },
}));

function render(props: Partial<DeleteTaskScopeSheetProps> = {}): string {
  modal.props = undefined;

  return renderToStaticMarkup(
    createElement(DeleteTaskScopeSheet, {
      open: true,
      onOpenChange: () => {},
      isPending: false,
      error: null,
      onConfirm: () => {},
      ...props,
    }),
  );
}

describe("DeleteTaskScopeSheet", () => {
  it("renders the title, three scopes and cancel in a sheet", () => {
    const html = render();

    expect(html).toContain("Удалить повторяющуюся задачу?");
    expect(html).toContain("Только эту задачу");
    expect(html).toContain("Эту и следующие");
    expect(html).toContain("Все задачи");
    expect(html).toContain("Отмена");
    expect(modal.props?.labelledBy).toBe("delete-task-scope-title");
    expect(modal.props?.variant).toBe("sheet");
    expect(html).toContain("py-[15px]");
    expect(html).toContain("gap-[5px]");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("text-[16px] font-semibold");
  });

  it("renders the description for every scope", () => {
    const html = render();

    expect(html).toContain("Будет удалён только выбранный экземпляр");
    expect(html).toContain(
      "Будут удалены эта и все последующие записи серии",
    );
    expect(html).toContain(
      "Будут удалены все задачи серии, включая выполненные",
    );
    expect(DELETE_TASK_SCOPE_OPTIONS).toHaveLength(3);
  });

  it("renders the scope actions as destructive", () => {
    const html = render();

    expect(html.match(/text-app-destructive/g)?.length).toBe(3);
    expect(html).not.toContain("bg-app-destructive");
  });

  it("reports the selected scope", () => {
    const onConfirm = vi.fn();

    selectDeleteTaskScope("this", onConfirm);
    selectDeleteTaskScope("this_and_following", onConfirm);
    selectDeleteTaskScope("all", onConfirm);

    const scopes: TaskDeleteScope[] = [
      "this",
      "this_and_following",
      "all",
    ];

    for (const scope of scopes) {
      expect(onConfirm).toHaveBeenCalledWith(scope);
    }
  });

  it("disables all actions and blocks closing while pending", () => {
    const html = render({ isPending: true });

    expect(html.match(/disabled=""/g)?.length).toBe(4);
    expect(html).toContain('aria-busy="true"');
    expect(modal.props?.closeOnOverlayClick).toBe(false);
    expect(modal.props?.closeOnEscape).toBe(false);
  });

  it("renders the error inline and keeps the sheet open", () => {
    const onOpenChange = vi.fn();
    const html = render({
      error: "Не удалось удалить задачи. Попробуйте ещё раз.",
      onOpenChange,
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain(
      "Не удалось удалить задачи. Попробуйте ещё раз.",
    );
    expect(modal.props?.open).toBe(true);
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});
