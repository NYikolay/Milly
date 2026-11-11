import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectEditError } from "./project-edit-error";

describe("ProjectEditError", () => {
  it("renders the not-found state with a back action", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectEditError, {
        kind: "not-found",
        onBack: () => undefined,
        onRetry: () => undefined,
      }),
    );

    expect(html).toContain('role="alert"');
    expect(html).toContain("Проект не найден");
    expect(html).toContain("Назад");
  });

  it("renders the load error with retry", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectEditError, {
        kind: "load-error",
        onBack: () => undefined,
        onRetry: () => undefined,
      }),
    );

    expect(html).toContain("Не удалось загрузить проект");
    expect(html).toContain("Повторить");
  });
});
