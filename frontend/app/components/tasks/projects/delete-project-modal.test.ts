import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import {
  DeleteProjectModal,
  type DeleteProjectModalProps,
} from "./delete-project-modal";

const modal = vi.hoisted(() => ({
  props: undefined as Record<string, unknown> | undefined,
}));

vi.mock("~/components/ui/modal", () => ({
  Modal: (props: { children: ReactNode } & Record<string, unknown>) => {
    modal.props = props;
    return createElement("div", null, props.children);
  },
}));

function render(props: Partial<DeleteProjectModalProps> = {}): string {
  return renderToStaticMarkup(
    createElement(DeleteProjectModal, {
      open: true,
      onOpenChange: () => undefined,
      projectName: "Дом",
      isPending: false,
      error: null,
      onConfirm: () => undefined,
      ...props,
    }),
  );
}

describe("DeleteProjectModal", () => {
  it("renders the title, warning and actions", () => {
    const html = render({ open: true, projectName: "Дом" });

    expect(modal.props?.open).toBe(true);
    expect(modal.props?.labelledBy).toBe("delete-project-title");
    expect(modal.props?.describedBy).toBe("delete-project-description");
    expect(html).toContain("Вы точно хотите удалить проект");
    expect(html).toContain(">Дом<");
    expect(html).toContain("Все задачи проекта также будут удалены");
    expect(html).toContain("Удалить проект");
    expect(html).toContain("Отмена");
    expect(html).toContain("focus-visible:outline-app-accent");
    expect(html).toContain("pt-[22px]");
    expect(html).toContain("pb-[16px]");
    expect(html).toContain("mt-[3px]");
    expect(html).toContain("break-words");
    expect(html).toMatch(
      /<h2(?=[^>]*text-\[16px\])(?=[^>]*break-words)[^>]*id="delete-project-title"/,
    );
    expect(html).toMatch(
      /<button(?=[^>]*h-\[56px\])(?=[^>]*pb-\[7px\])(?=[^>]*text-\[16px\])[^>]*>Удалить проект<\/button>/,
    );
    expect(html).toMatch(
      /<button(?=[^>]*text-\[16px\])[^>]*>Отмена<\/button>/,
    );
  });

  it("renders the delete error", () => {
    const html = render({
      error: "Не удалось удалить проект. Попробуйте ещё раз.",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось удалить проект");
  });

  it("disables actions while pending and blocks overlay/escape", () => {
    const html = render({ isPending: true });

    expect(html.match(/disabled=""/g)?.length).toBe(2);
    expect(html).toContain('aria-busy="true"');
    expect(modal.props?.closeOnOverlayClick).toBe(false);
    expect(modal.props?.closeOnEscape).toBe(false);
  });
});
