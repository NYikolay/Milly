import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import { createQuickTaskDefaults } from "~/lib/tasks/quick-task-schema";
import type { QuickTaskDraft } from "~/lib/tasks/quick-task-schema";

import { QuickAddForm } from "./quick-add-form";

function Harness({
  title = "",
  isPending = false,
}: {
  title?: string;
  isPending?: boolean;
}) {
  const draft = {
    ...createQuickTaskDefaults(
      new Date("2026-11-05T13:07:42Z"),
      "Europe/Moscow",
    ),
    title,
  };
  const form = useForm<QuickTaskDraft>({
    defaultValues: draft,
    values: draft,
  });

  return createElement(QuickAddForm, {
    draft,
    error: null,
    form,
    isPending,
    labels: [],
    now: new Date("2026-11-05T13:07:42Z"),
    onOpenStep: () => {},
    onSubmit: () => {},
    onTitleChange: () => {},
    onVoice: () => {},
    timeZone: "Europe/Moscow",
  });
}

describe("QuickAddForm", () => {
  it("renders the new card layout with counter, mic and icon submit", () => {
    const html = renderToStaticMarkup(createElement(Harness));

    expect(html).toContain('class="flex flex-col gap-[10px]"');
    expect(html).toContain("0/120");
    expect(html).toContain("Запись к стоматологу завтра в 10 утра");
    expect(html).toContain('aria-label="Название задачи"');
    expect(html).toContain('aria-label="Записать голосом"');
    expect(html).toContain('aria-label="Добавить задачу"');
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("border-app-stroke");
    expect(html).toContain("p-[15px]");
    expect(html).toContain("gap-[15px]");
    expect(html).toContain("has-[textarea:focus]:border-app-stroke-active");
    expect(html).toContain("field-sizing-content");
    expect(html).toContain("max-h-[84px]");
    expect(html).toContain("overflow-y-auto");
    expect(html).toContain("size-[35px]");
    expect(html).toContain("arrow_up.svg");
    expect(html).not.toContain("h-[104px]");
    expect(html).not.toContain(">Добавить задачу<");
  });

  it("shows a spinner and aria-busy while saving", () => {
    const html = renderToStaticMarkup(
      createElement(Harness, { title: "Тест", isPending: true }),
    );

    expect(html).toContain('aria-busy="true"');
    expect(html).toContain("animate-spin");
    expect(html).not.toContain("arrow_up.svg");
  });

  it("keeps the arrow icon when not saving", () => {
    const html = renderToStaticMarkup(
      createElement(Harness, { title: "Тест" }),
    );

    expect(html).not.toContain("animate-spin");
    expect(html).toContain("arrow_up.svg");
  });

  it("renders the title and counter from the draft", () => {
    const html = renderToStaticMarkup(createElement(Harness, { title: "Тест" }));

    expect(html).toContain("Тест");
    expect(html).toContain("4/120");
  });
});
