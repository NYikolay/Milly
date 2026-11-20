import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import {
  labelCreateResolver,
  type LabelCreateFormValues,
} from "~/lib/labels/label-create";

import {
  CreateLabelForm,
  type CreateLabelFormProps,
} from "./create-label-form";

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

type HarnessProps = Omit<Partial<CreateLabelFormProps>, "form"> & {
  initialName?: string;
};

function Harness(props: HarnessProps) {
  const { initialName = "", ...rest } = props;
  const form = useForm<LabelCreateFormValues>({
    defaultValues: { name: initialName },
    resolver: labelCreateResolver,
  });

  return createElement(CreateLabelForm, {
    form,
    colorState: "ready",
    selectedColor: RED,
    isPending: false,
    serverNameError: null,
    formError: null,
    onNameChange: () => {},
    onOpenColor: () => {},
    onRetryPalette: () => {},
    onSubmit: () => {},
    ...rest,
  });
}

function render(props: HarnessProps = {}): string {
  return renderToStaticMarkup(createElement(Harness, props));
}

describe("CreateLabelForm", () => {
  it("renders the name field, color row and submit button", () => {
    const html = render({ initialName: "Срочно" });

    expect(html).toContain("Название *");
    expect(html).toContain('placeholder="Название метки"');
    expect(html).toContain('maxLength="60"');
    expect(html).toContain('aria-required="true"');
    expect(html).toContain("Цвет");
    expect(html).toContain("Красный");
    expect(html).toContain("#DC2626");
    expect(html).toContain("chevron-right.svg");
    expect(html).toContain("pt-[15px]");
    expect(html).toContain("6/60");
    expect(html).toContain("h-[50px]");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("bg-app-stroke");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("size-[18px]");
    expect(html).toContain("Готово");
    expect(html).toMatch(
      /<form[^>]*>[\s\S]*<button[^>]*type="submit"[^>]*>Готово<\/button>[\s\S]*<\/form>/,
    );
  });

  it("disables submit for an empty name", () => {
    const html = render();

    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("enables submit for a non-empty name and a ready color", () => {
    const html = render({ initialName: "Срочно" });

    expect(html).not.toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/,
    );
  });

  it("renders the palette loading state", () => {
    const html = render({
      initialName: "Срочно",
      colorState: "loading",
      selectedColor: null,
    });

    expect(html).toContain("Загружаем цвета…");
    expect(html).not.toContain("chevron-right.svg");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the palette error with retry", () => {
    const html = render({
      colorState: "error",
      selectedColor: null,
    });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the empty palette state", () => {
    const html = render({
      colorState: "empty",
      selectedColor: null,
    });

    expect(html).toContain("Нет доступных цветов");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the server name error", () => {
    const html = render({
      serverNameError: "Метка с таким названием уже есть",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Метка с таким названием уже есть");
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain("aria-describedby");
  });

  it("renders the generic submit error", () => {
    const html = render({
      formError: "Не удалось создать метку. Попробуйте ещё раз.",
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось создать метку. Попробуйте ещё раз.");
  });

  it("shows the pending label and disables submit", () => {
    const html = render({ initialName: "Срочно", isPending: true });

    expect(html).toContain("Создаём…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Создаём…<\/button>/);
  });

  it("uses app tokens and no dark variants", () => {
    const html = render({ initialName: "Срочно" });

    expect(html).toContain("app-card");
    expect(html).toContain("app-stroke");
    expect(html).toContain("app-accent");
    expect(html).not.toContain("dark:");
  });
});
