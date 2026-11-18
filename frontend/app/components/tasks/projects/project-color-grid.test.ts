import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";

import {
  ProjectColorGrid,
  type ProjectColorGridProps,
} from "./project-color-grid";

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};
const BLUE: ColorResponse = {
  id: 1,
  slug: "blue",
  name: "Синий",
  hex: "#2563EB",
};

function render(props: Partial<ProjectColorGridProps> = {}): string {
  return renderToStaticMarkup(
    createElement(ProjectColorGrid, {
      colorState: "ready",
      colors: [RED, BLUE],
      selectedId: RED.id,
      onRetry: () => {},
      onSelect: () => {},
      ...props,
    }),
  );
}

describe("ProjectColorGrid", () => {
  it("renders a radiogroup with backend colors and a selected ring", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Цвет проекта"');
    expect(html.match(/role="radio"/g)).toHaveLength(2);
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain('aria-label="Красный"');
    expect(html).toContain('aria-label="Синий"');
    expect(html).toContain("#DC2626");
    expect(html).toContain("#2563EB");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("p-[15px]");
    expect(html).toContain("minmax(38px,1fr)");
    expect(html).toContain("border-app-text");
    expect(html).not.toContain("border-app-stroke");
  });

  it("renders the loading state", () => {
    const html = render({ colorState: "loading", colors: [] });

    expect(html).toContain("Загружаем цвета…");
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-live="polite"');
    expect(html).not.toContain('role="radiogroup"');
  });

  it("renders the error state with retry", () => {
    const html = render({ colorState: "error", colors: [] });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toContain('role="alert"');
    expect(html).not.toContain('role="radiogroup"');
  });

  it("renders the empty state", () => {
    const html = render({ colorState: "empty", colors: [] });

    expect(html).toContain("Нет доступных цветов");
    expect(html).not.toContain('role="radiogroup"');
  });

  it("disables color buttons while pending", () => {
    const html = render({ isPending: true });

    expect(html.match(/<button(?=[^>]*disabled="")[^>]*role="radio"/g)).toHaveLength(2);
  });

  it("does not render dark variants", () => {
    expect(render()).not.toContain("dark:");
  });
});
