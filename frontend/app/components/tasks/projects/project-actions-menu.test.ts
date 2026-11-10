import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectActionsMenu } from "./project-actions-menu";

describe("ProjectActionsMenu", () => {
  it("renders active project actions with a disabled edit item", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectActionsMenu, {
        mode: "active",
        open: true,
        triggerRef: { current: null },
        onClose: () => undefined,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    );

    expect(html).toContain('role="menu"');
    expect(html).toContain("Редактировать");
    expect(html).toContain("Перенести в архив");
    expect(html).toContain("Удалить");
    expect(html).toContain('aria-disabled="true"');
    expect(html).toContain("text-app-destructive");
    expect(html).toContain("focus-visible:outline-app-accent");
  });

  it("renders the unarchive action for archived projects", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectActionsMenu, {
        mode: "archived",
        open: true,
        triggerRef: { current: null },
        onClose: () => undefined,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    );

    expect(html).toContain("Восстановить из архива");
    expect(html).not.toContain("Перенести в архив");
  });

  it("renders nothing when closed", () => {
    expect(
      renderToStaticMarkup(
        createElement(ProjectActionsMenu, {
          mode: "active",
          open: false,
          triggerRef: { current: null },
          onClose: () => undefined,
          onArchive: () => undefined,
          onUnarchive: () => undefined,
          onDelete: () => undefined,
        }),
      ),
    ).toBe("");
  });
});
