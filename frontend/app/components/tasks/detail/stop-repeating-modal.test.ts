import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import {
  StopRepeatingModal,
  type StopRepeatingModalProps,
} from "./stop-repeating-modal";

const modal = vi.hoisted(() => ({
  props: undefined as Record<string, unknown> | undefined,
}));

vi.mock("~/components/ui/modal", () => ({
  Modal: (props: { children: ReactNode } & Record<string, unknown>) => {
    modal.props = props;
    return createElement("div", null, props.children);
  },
}));

function render(props: Partial<StopRepeatingModalProps> = {}): string {
  modal.props = undefined;

  return renderToStaticMarkup(
    createElement(StopRepeatingModal, {
      open: true,
      isPending: false,
      error: null,
      onConfirm: () => {},
      onOpenChange: () => {},
      ...props,
    }),
  );
}

describe("StopRepeatingModal", () => {
  it("renders the confirmation title, description and actions", () => {
    const html = render();

    expect(html).toContain("Остановить повторение?");
    expect(html).toContain(
      "Все задачи серии станут разовыми. Это действие нельзя отменить.",
    );
    expect(html).toContain("Остановить");
    expect(html).toContain("Отмена");
    expect(modal.props?.labelledBy).toBe("stop-repeating-title");
    expect(modal.props?.describedBy).toBe("stop-repeating-description");
  });

  it("disables both actions and blocks closing while pending", () => {
    const html = render({ isPending: true });

    expect(html.match(/disabled=""/g)?.length).toBe(2);
    expect(html).toContain('aria-busy="true"');
    expect(modal.props?.closeOnOverlayClick).toBe(false);
    expect(modal.props?.closeOnEscape).toBe(false);
  });

  it("renders the update error and keeps the values", () => {
    const html = render({
      error: "Не удалось изменить срок. Попробуйте ещё раз.",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось изменить срок. Попробуйте ещё раз.");
  });
});
