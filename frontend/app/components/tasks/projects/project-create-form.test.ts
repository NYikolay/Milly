import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import {
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";

import {
  ProjectCreateForm,
  type ProjectCreateFormProps,
} from "./project-create-form";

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

type HarnessProps = Omit<Partial<ProjectCreateFormProps>, "form"> & {
  initialName?: string;
  initialDescription?: string;
};

function Harness(props: HarnessProps) {
  const {
    initialName = "",
    initialDescription = "",
    ...rest
  } = props;
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: {
      name: initialName,
      description: initialDescription,
    },
    resolver: projectCreateResolver,
  });

  return createElement(ProjectCreateForm, {
    form,
    colorState: "ready",
    colors: [RED, BLUE],
    selectedColorId: RED.id,
    selectedIconKey: "book",
    isPending: false,
    serverNameError: null,
    formError: null,
    onSelectColor: () => {},
    onSelectIcon: () => {},
    onRetryPalette: () => {},
    onNameChange: () => {},
    onDescriptionChange: () => {},
    onSubmit: () => {},
    ...rest,
  });
}

function render(props: HarnessProps = {}): string {
  return renderToStaticMarkup(createElement(Harness, props));
}

describe("ProjectCreateForm", () => {
  it("renders the preview, fields, color grid, icon grid and submit button", () => {
    const html = render({
      initialName: "Работа",
      initialDescription: "Рабочие задачи",
    });

    expect(html).toContain("Название проекта");
    expect(html).toContain("Описание проекта");
    expect(html).toContain('placeholder="Название"');
    expect(html).toContain('placeholder="Описание"');
    expect(html).toContain('maxLength="120"');
    expect(html).toContain('maxLength="5000"');
    expect(html).toContain("size-[75px]");
    expect(html).toContain("size-[50px]");
    expect(html).toContain("#DC2626");
    expect(html).toContain("book.svg");
    expect(html).toContain('aria-label="Цвет проекта"');
    expect(html).toContain('aria-label="Иконка проекта"');
    expect(html).toContain("text-[16px]");
    expect(html).toContain(
      "flex shrink-0 flex-col items-center gap-[15px] rounded-[28px] bg-app-card px-[15px] py-3",
    );
    expect(html).toContain("h-[50px] w-full rounded-[20px]");
    expect(html).toContain("h-[100px] w-full resize-none rounded-[20px]");
    expect(html.match(/pt-\[15px\]/g)).toHaveLength(3);
    expect(html).toMatch(
      /<button(?=[^>]*type="submit")(?=[^>]*rounded-\[28px\])(?=[^>]*h-\[50px\])(?=[^>]*text-\[16px\])(?=[^>]*font-semibold)[^>]*>Создать<\/button>/,
    );
    expect(html).toContain("Создать");
  });

  it("disables submit for an empty name", () => {
    const html = render();

    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/);
  });

  it("enables submit for a non-empty name and a ready color", () => {
    const html = render({ initialName: "Работа" });

    expect(html).not.toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/,
    );
  });

  it("renders the palette loading state and keeps submit disabled", () => {
    const html = render({
      initialName: "Работа",
      colorState: "loading",
      colors: [],
      selectedColorId: null,
    });

    expect(html).toContain("Загружаем цвета…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/);
  });

  it("renders the palette error with retry and no color selection", () => {
    const html = render({
      initialName: "Работа",
      colorState: "error",
      colors: [],
      selectedColorId: null,
    });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создать<\/button>/);
  });

  it("renders the server name error", () => {
    const html = render({
      initialName: "Работа",
      serverNameError: "Проект с таким названием уже есть",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Проект с таким названием уже есть");
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain("aria-describedby");
  });

  it("renders the general submit error", () => {
    const html = render({
      initialName: "Работа",
      formError: "Не удалось создать проект. Попробуйте ещё раз.",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось создать проект. Попробуйте ещё раз.");
  });

  it("shows the pending label and disables fields, grids and submit", () => {
    const html = render({ initialName: "Работа", isPending: true });

    expect(html).toContain("Создаём…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создаём…<\/button>/);
    expect(html).toMatch(/<input(?=[^>]*disabled="")/);
    expect(html).toMatch(/<textarea(?=[^>]*disabled="")/);
    expect(
      html.match(/<button(?=[^>]*disabled="")[^>]*role="radio"/g),
    ).toHaveLength(24);
  });

  it("uses edit copy in edit mode", () => {
    const html = render({ mode: "edit" });

    expect(html).toContain('aria-label="Редактирование проекта"');
    expect(html).toContain("Сохранить");
    expect(html).not.toContain("Создать");
  });

  it("keeps create copy by default", () => {
    const html = render();

    expect(html).toContain('aria-label="Создание проекта"');
    expect(html).toContain("Создать");
  });

  it("uses app tokens and no dark variants", () => {
    const html = render({ initialName: "Работа" });

    expect(html).toContain("app-card");
    expect(html).toContain("app-track");
    expect(html).toContain("app-accent");
    expect(html).not.toContain("dark:");
  });
});
