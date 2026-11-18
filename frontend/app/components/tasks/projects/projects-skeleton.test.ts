import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ArchiveProjectsSkeleton } from "./archive-projects-skeleton";
import { ProjectsPageSkeleton } from "./projects-page-skeleton";

function renderListSkeleton(): string {
  return renderToStaticMarkup(createElement(ProjectsPageSkeleton));
}

function renderArchiveSkeleton(): string {
  return renderToStaticMarkup(createElement(ArchiveProjectsSkeleton));
}

describe("ProjectsPageSkeleton", () => {
  it("exposes a status region labelled for the projects screen", () => {
    const html = renderListSkeleton();

    expect(html).toContain('role="status"');
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('aria-label="Загружаем проекты"');
    expect(html.match(/role="status"/g)?.length).toBe(1);
  });

  it("mirrors the list screen geometry", () => {
    const html = renderListSkeleton();

    expect(html).toContain("h-[50px] rounded-[28px]");
    expect(html).toContain("h-[29px] w-2/3");
    expect(html).toContain("h-[18px] w-1/3");
    expect(html).toContain("h-[81px] w-full rounded-[28px]");
    expect(html).toContain("h-[50px] w-full rounded-[25px]");
    expect(html).toContain("h-[165px] rounded-[28px]");
    expect(html).toContain("gap-x-[10px] gap-y-2");
    expect(html.match(/h-\[50px\]/g)?.length).toBe(3);
    expect(html.match(/h-\[165px\]/g)?.length).toBe(4);
    expect(html).toContain("skeleton-shimmer");
  });

  it("does not expose screen copy", () => {
    const html = renderListSkeleton();

    expect(html).not.toContain("Создать проект");
    expect(html).not.toContain("Мои проекты");
    expect(html).not.toContain("Архив проектов");
  });
});

describe("ArchiveProjectsSkeleton", () => {
  it("exposes a status region labelled for the archive screen", () => {
    const html = renderArchiveSkeleton();

    expect(html).toContain('role="status"');
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('aria-label="Загружаем архив проектов"');
    expect(html.match(/role="status"/g)?.length).toBe(1);
  });

  it("mirrors the archive screen geometry without the create blocks", () => {
    const html = renderArchiveSkeleton();

    expect(html).toContain("h-[50px] rounded-[28px]");
    expect(html).toContain("h-[29px] w-2/3");
    expect(html).toContain("h-[18px] w-full");
    expect(html).toContain("h-[18px] w-2/3");
    expect(html).toContain("h-[81px] w-full rounded-[28px]");
    expect(html).toContain("h-[165px] rounded-[28px]");
    expect(html).toContain("gap-x-[10px] gap-y-2");
    expect(html).toMatch(/<section[^>]*class="[^"]*pt-\[15px\][^"]*"/);
    expect(html.match(/h-\[50px\]/g)?.length).toBe(1);
    expect(html.match(/h-\[165px\]/g)?.length).toBe(4);
    expect(html).toContain("skeleton-shimmer");
  });

  it("does not expose screen copy", () => {
    const html = renderArchiveSkeleton();

    expect(html).not.toContain("Создать проект");
    expect(html).not.toContain("Архив проектов пуст");
    expect(html).not.toContain("Архив проектов");
  });
});
