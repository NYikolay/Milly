import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { LabelResponse } from "~/lib/labels/types";
import type { ProjectResponse } from "~/lib/projects/types";
import { createPresetRepeat } from "~/lib/tasks/repeat";

import { QuickAddChips } from "./quick-add-chips";
import type { QuickAddChipsProps } from "./quick-add-chips";

const projectFixture: ProjectResponse = {
  id: 10,
  name: "Личное",
  description: null,
  icon: "book",
  color: { id: 4, slug: "green", name: "Зелёный", hex: "#16A34A" },
  progress: { total: 0, completed: 0, remaining: 0 },
  archived_at: null,
  created_at: "2026-11-06T09:00:00Z",
  updated_at: "2026-11-06T09:00:00Z",
};

const labelFixture: LabelResponse = {
  id: 3,
  name: "Личное",
  color: { id: 4, slug: "green", name: "Зелёный", hex: "#16A34A" },
  created_at: "2026-11-05T09:00:00Z",
  updated_at: "2026-11-05T09:00:00Z",
};

function render(overrides: Partial<QuickAddChipsProps> = {}) {
  return renderToStaticMarkup(
    createElement(QuickAddChips, {
      labels: [],
      now: new Date("2026-11-05T13:07:42Z"),
      timeZone: "Europe/Moscow",
      selectedLabelIds: [],
      priority: "important_not_urgent",
      dueDate: "2026-11-05",
      dueTime: "16:00",
      allDay: false,
      repeat: null,
      remindersEnabled: false,
      beforeDueEnabled: false,
      scheduledEnabled: false,
      onOpenStep: () => {},
      ...overrides,
    }),
  );
}

describe("QuickAddChips", () => {
  it("renders date, reminder, priority, project and labels chips in Figma order", () => {
    const html = render();

    const due = html.indexOf("Дата и время задачи");
    const reminder = html.indexOf("Автонапоминания");
    const priority = html.indexOf("Приоритет задачи");
    const project = html.indexOf("Выбрать проект");
    const labels = html.indexOf("Выбрать метки");

    expect(due).toBeGreaterThanOrEqual(0);
    expect(due).toBeLessThan(reminder);
    expect(reminder).toBeLessThan(priority);
    expect(priority).toBeLessThan(project);
    expect(project).toBeLessThan(labels);
  });

  it("keeps the reminder chip neutral when reminders are configured", () => {
    const configured = render({
      remindersEnabled: true,
      beforeDueEnabled: true,
    });
    const inactive = render({ remindersEnabled: false });
    const reminderClass = (html: string) =>
      html.match(/<button[^>]*aria-label="Автонапоминания"[^>]*>/)?.[0] ??
      "";

    const configuredClass =
      reminderClass(configured).match(/class="([^"]*)"/)?.[1] ?? "";
    const inactiveClass =
      reminderClass(inactive).match(/class="([^"]*)"/)?.[1] ?? "";

    expect(configuredClass.split(" ")).toContain("border-app-stroke");
    expect(configuredClass.split(" ")).not.toContain(
      "border-app-stroke-active",
    );
    expect(inactiveClass.split(" ")).toContain("border-app-stroke");
    expect(inactiveClass.split(" ")).not.toContain(
      "border-app-stroke-active",
    );
  });

  it("uses a tight icon gap only on the date chip", () => {
    const html = render();
    const dueChip =
      html.match(/<button[^>]*aria-label="Дата и время задачи"[^>]*>/)?.[0] ??
      "";

    expect(dueChip).toContain("gap-[2px]");
    expect(dueChip).not.toContain("gap-[5px]");
  });

  it("uses compact wrapping chips without horizontal scrolling", () => {
    const html = render();

    expect(html).toContain("flex flex-wrap");
    expect(html).toContain("gap-[5px]");
    expect(html).toContain("h-[30px]");
    expect(html).toContain("rounded-[25px]");
    expect(html).not.toContain("overflow-x-auto");
    expect(html).not.toContain("touch-pan-x");
    expect(html).not.toContain("border-app-accent");
    expect(html).not.toContain("text-app-accent");
  });

  it("renders the no-project chip with a plain icon", () => {
    const html = render();

    expect(html).toContain("Без проекта");
    expect(html).toContain("no-project.svg");
    expect(html).toContain("size-[18px]");
    expect(html).toContain("text-app-text-secondary");
    expect(html).not.toContain("file.svg");
  });

  it("renders the selected project name and plain icon", () => {
    const html = render({ project: projectFixture });

    expect(html).toContain("Личное");
    expect(html).toContain('aria-label="Проект: Личное"');
    expect(html).toContain("book.svg");
    expect(html).toContain("size-[18px]");
    expect(html).toContain("color:#16A34A");
    expect(html).not.toContain("Без проекта");
  });

  it("keeps the existing tag icon in the selected labels chip", () => {
    const html = render({
      labels: [labelFixture],
      selectedLabelIds: [3],
    });

    expect(html).toContain("tag.svg");
    expect(html).not.toContain("tag-raw.svg");
  });

  it("renders bell and flag icons for reminder and priority chips", () => {
    const html = render();

    expect(html).toContain("bell.svg");
    expect(html).toContain("flag.svg");
    expect(html).toContain("P2");
    expect(html).toContain("font-semibold");
    expect(html).toContain("size-[18px]");
  });

  it.each([
    ["urgent_important", "text-app-destructive"],
    ["important_not_urgent", "text-app-warning"],
    ["urgent_not_important", "text-app-success"],
  ] as const)("colors the %s priority flag", (priority, expected) => {
    const html = render({ priority });
    const priorityChip =
      html.match(
        /<button[^>]*aria-label="Приоритет задачи"[\s\S]*?<\/button>/,
      )?.[0] ?? "";

    expect(priorityChip).toContain("flag.svg");
    expect(priorityChip).toContain(expected);
  });

  it("does not render extra calendar or repeat icons without a repeat", () => {
    const html = render();

    expect(html).toContain("calendar.svg");
    expect(html).not.toContain("repeat.svg");
    expect(html).not.toContain("clock.svg");
  });

  it("caps long chip labels and truncates them", () => {
    const html = render({
      project: { ...projectFixture, name: "Очень длинное название проекта" },
    });

    expect(html).toContain("max-w-full");
    expect(html).toContain("truncate");
  });

  it("uses the compact repeat icon when a repeat is set", () => {
    const html = render({ repeat: createPresetRepeat("week") });

    expect(html).toContain("repeat.svg");
    expect(html).toContain("size-[15px]");
  });

  it("renders the all-day label without the time", () => {
    const html = render({ allDay: true, dueTime: "16:00" });

    expect(html).toContain("Сегодня");
    expect(html).not.toContain("16:00");
  });
});
