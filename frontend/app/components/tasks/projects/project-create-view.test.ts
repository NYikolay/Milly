import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import {
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";

import {
  ProjectCreateView,
  type ProjectCreateViewProps,
} from "./project-create-view";

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

type HarnessProps = Omit<Partial<ProjectCreateViewProps>, "form">;

function Harness(props: HarnessProps) {
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: { name: "Работа", description: "" },
    resolver: projectCreateResolver,
  });

  return createElement(ProjectCreateView, {
    form,
    colorState: "ready",
    colors: [RED],
    selectedColorId: RED.id,
    selectedIconKey: "book",
    isPending: false,
    serverNameError: null,
    formError: null,
    onSelectSegment: () => {},
    onSelectColor: () => {},
    onSelectIcon: () => {},
    onRetryPalette: () => {},
    onNameChange: () => {},
    onDescriptionChange: () => {},
    onSubmit: () => {},
    ...props,
  });
}

function render(props: HarnessProps = {}): string {
  return renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(Harness, props),
    ),
  );
}

describe("ProjectCreateView", () => {
  it("renders the projects segment, hidden title and the form", () => {
    const html = render();

    expect(html).toContain('aria-label="Разделы задач"');
    expect(html).toContain(">Проекты<");
    expect(html).toContain(">Создание проекта</h1>");
    expect(html).toContain('placeholder="Название"');
    expect(html).toContain("Создать");
  });

  it("renders the edit title in edit mode", () => {
    const html = render({ mode: "edit" });

    expect(html).toContain(">Редактирование проекта</h1>");
    expect(html).not.toContain(">Создание проекта</h1>");
    expect(html).toContain('aria-label="Редактирование проекта"');
  });

  it("does not render bottom navigation or dark variants", () => {
    const html = render();

    expect(html).not.toContain("Основная навигация");
    expect(html).not.toContain("dark:");
  });
});
