import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import {
  DeleteTaskModal,
  type DeleteTaskModalProps,
} from "./delete-task-modal";

const modal = vi.hoisted(() => ({
  props: undefined as Record<string, unknown> | undefined,
}));

vi.mock("~/components/ui/modal", () => ({
  Modal: (props: { children: ReactNode } & Record<string, unknown>) => {
    modal.props = props;
    return createElement("div", null, props.children);
  },
}));

function render(props: Partial<DeleteTaskModalProps> = {}): string {
  modal.props = undefined;

  return renderToStaticMarkup(
    createElement(DeleteTaskModal, {
      open: true,
      onOpenChange: () => {},
      isPending: false,
      error: null,
      onConfirm: () => {},
      ...props,
    }),
  );
}

describe("DeleteTaskModal", () => {
  it("renders the question and actions", () => {
    const html = render({ open: true });
    expect(html).toContain("Вы точно хотите удалить задачу?");
    expect(html).toContain("Удалить задачу");
    expect(html).toContain("Отмена");
    expect(html).toContain("text-[16px] font-normal");
    expect(html).toContain("text-[16px] font-semibold");
    expect(html).not.toContain("Удалить проект");
    expect(modal.props?.labelledBy).toBe("delete-task-title");
    expect(modal.props?.describedBy).toBeUndefined();
  });

  it("disables actions while pending and blocks overlay/escape", () => {
    const html = render({ open: true, isPending: true });
    expect(html.match(/disabled=""/g)?.length).toBe(2);
    expect(html).toContain('aria-busy="true"');
    expect(modal.props?.closeOnOverlayClick).toBe(false);
    expect(modal.props?.closeOnEscape).toBe(false);
  });

  it("renders the delete error", () => {
    const html = render({
      open: true,
      error: "Не удалось удалить задачу. Попробуйте ещё раз.",
    });
    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось удалить задачу");
  });
});
