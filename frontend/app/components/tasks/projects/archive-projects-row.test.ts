import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { ArchiveProjectsRow } from "./archive-projects-row";

function render(count: number): string {
  return renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(ArchiveProjectsRow, {
        count,
        onOpen: () => undefined,
      }),
    ),
  );
}

describe("ArchiveProjectsRow", () => {
  it("links to the archive with its icon, label and counter", () => {
    const html = render(3);

    expect(html).toContain('href="/tasks/projects/archive"');
    expect(html).toContain("Архив проектов");
    expect(html).toContain(">3<");
    expect(html).toContain("archive.svg");
    expect(html).toContain("chevron-right.svg");
    expect(html).toContain("focus-visible:outline-app-accent");
    expect(html).toContain("rounded-[25px]");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("leading-[21px]");
    expect(html).toContain("size-[18px]");
    expect(html).toContain("transition-opacity active:opacity-70");
  });
});
