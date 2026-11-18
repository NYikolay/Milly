import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import {
  ProjectIconGrid,
  type ProjectIconGridProps,
} from "./project-icon-grid";

function render(props: Partial<ProjectIconGridProps> = {}): string {
  return renderToStaticMarkup(
    createElement(ProjectIconGrid, {
      selectedKey: "book",
      onSelect: () => {},
      ...props,
    }),
  );
}

describe("ProjectIconGrid", () => {
  it("renders all 22 icons with book and briefcase first", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Иконка проекта"');
    expect(html.match(/role="radio"/g)).toHaveLength(22);
    expect(html).toContain('aria-label="Книга"');
    expect(html).toContain('aria-label="Портфель"');
    expect(html).toContain('aria-label="Солнце"');
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain("border-app-accent");
    expect(html).toContain("bg-app-track");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("p-[15px]");
    expect(html).toContain("minmax(35px,1fr)");
    expect(html).toContain("gap-[10px]");
  });

  it("disables icon buttons while pending", () => {
    const html = render({ isPending: true });

    expect(html.match(/<button(?=[^>]*disabled="")[^>]*role="radio"/g)).toHaveLength(22);
  });

  it("does not render dark variants", () => {
    expect(render()).not.toContain("dark:");
  });
});
