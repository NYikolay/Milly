import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { deflateSync } from "node:zlib";
import { describe, expect, it } from "vitest";

const ROOT = process.cwd();
const WIDGET_PATH = resolve(ROOT, "reminder-widget.html");
const WORST_PROJECT_ICON_PATH = resolve(
  ROOT,
  "app/assets/icons/projects-icons/message-circle.svg",
);

function widgetHtml(): string {
  return readFileSync(WIDGET_PATH, "utf8");
}

function normalizeProjectIcon(svg: string): string {
  const viewBox = /viewBox="([^"]+)"/.exec(svg)?.[1] ?? "0 0 24 24";
  const paths = [...svg.matchAll(/<path[^>]*d="([^"]+)"[^>]*\/>/g)]
    .map((match) => match[1])
    .filter((path) => path !== "M0 0h24v24H0z")
    .map((path) => `<path d="${path}"/>`)
    .join("");

  return `<svg viewBox="${viewBox}" fill="currentColor">${paths}</svg>`;
}

function widgetWithWorstProjectIcon(): string {
  return widgetHtml().replace(
    "<!--MILLY_PROJECT_ICON-->",
    normalizeProjectIcon(readFileSync(WORST_PROJECT_ICON_PATH, "utf8")),
  );
}

describe("reminder widget", () => {
  it("fits Bot API limits with the worst project icon", () => {
    const html = widgetWithWorstProjectIcon();
    const bytes = Buffer.from(html, "utf8");

    expect(bytes.length).toBeGreaterThan(0);
    expect(bytes.length).toBeLessThanOrEqual(32768);
    expect(deflateSync(bytes, { level: 9 }).length).toBeLessThanOrEqual(4096);
    expect(bytes.includes(0)).toBe(false);
  });

  it("exposes backend icon slots and metadata containers", () => {
    const html = widgetHtml();

    expect(html.startsWith("<!doctype html>")).toBe(true);
    expect(html).toContain("<!--MILLY_PROJECT_ICON-->");
    expect(html).toContain("<!--MILLY_LABEL_ICON-->");
    expect(html).toContain("<!--MILLY_PRIORITY_ICON-->");

    for (const id of [
      "project-badge",
      "labels-row",
      "labels-icon",
      "labels",
      "priority-row",
      "priority-icon",
      "priority",
    ]) {
      expect(html).toContain(`id="${id}"`);
    }
  });

  it("has no external assets or network references", () => {
    const html = widgetHtml();

    expect(html).not.toContain("http://");
    expect(html).not.toContain("https://");
    expect(html).not.toContain("<link");
  });
});
