import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { deflateSync } from "node:zlib";
import { describe, expect, it } from "vitest";

const ROOT = process.cwd();
const WIDGET_PATH = resolve(ROOT, "reminder-widget.html");
const WIDGET_AVAILABLE = existsSync(WIDGET_PATH);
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

function verboseNormalizedProjectIcon(svg: string): string {
  const viewBox = /viewBox="([^"]+)"/.exec(svg)?.[1] ?? "0 0 24 24";
  const paths = [...svg.matchAll(/<path[^>]*\/>/g)]
    .map((match) => match[0])
    .join("");

  return `<svg viewBox="${viewBox}" fill="currentColor">${paths}</svg>`;
}

function widgetWithWorstProjectIcon(): string {
  return widgetHtml().replace(
    "<!--MILLY_PROJECT_ICON-->",
    normalizeProjectIcon(readFileSync(WORST_PROJECT_ICON_PATH, "utf8")),
  );
}

function widgetWithVerboseProjectIcon(): string {
  return widgetHtml().replace(
    "<!--MILLY_PROJECT_ICON-->",
    verboseNormalizedProjectIcon(readFileSync(WORST_PROJECT_ICON_PATH, "utf8")),
  );
}

describe.skipIf(!WIDGET_AVAILABLE)("reminder widget", () => {
  it("fits Bot API limits with the worst project icon", () => {
    const html = widgetWithWorstProjectIcon();
    const bytes = Buffer.from(html, "utf8");

    expect(html).not.toBe(widgetHtml());
    expect(bytes.length).toBeGreaterThan(0);
    expect(bytes.length).toBeLessThanOrEqual(32768);
    expect(deflateSync(bytes, { level: 9 }).length).toBeLessThanOrEqual(4096);
    expect(bytes.includes(0)).toBe(false);
  });

  it("keeps size margin with a verbose project icon normalizer", () => {
    const html = widgetWithVerboseProjectIcon();
    const bytes = Buffer.from(html, "utf8");

    expect(html).not.toBe(widgetHtml());
    expect(bytes.length).toBeLessThanOrEqual(32768);
    expect(deflateSync(bytes, { level: 9 }).length).toBeLessThanOrEqual(4080);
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

  it("keeps metadata row order, hidden rows and placeholder uniqueness", () => {
    const html = widgetHtml();
    const order = ["due-row", "project-row", "labels-row", "priority-row"].map(
      (id) => html.indexOf(`id="${id}"`),
    );

    expect(order.every((index) => index >= 0)).toBe(true);
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(html).toMatch(/id="labels-row"[^>]*\shidden(?:\s|>)/);
    expect(html).toMatch(/id="priority-row"[^>]*\shidden(?:\s|>)/);
    expect(html).not.toContain("project-dot");
    expect(html).not.toContain("projectDot");

    for (const placeholder of [
      "<!--MILLY_PROJECT_ICON-->",
      "<!--MILLY_LABEL_ICON-->",
      "<!--MILLY_PRIORITY_ICON-->",
    ]) {
      expect(html.split(placeholder).length - 1).toBe(1);
    }
  });

  it("has no external assets or network references", () => {
    const html = widgetHtml();

    for (const forbidden of [
      "http://",
      "https://",
      "<link",
      "src=",
      "href=",
      "url(",
      "@import",
      "//",
    ]) {
      expect(html).not.toContain(forbidden);
    }
  });
});
