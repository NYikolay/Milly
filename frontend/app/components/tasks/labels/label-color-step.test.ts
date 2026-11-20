import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";

import {
  LabelColorStep,
  type LabelColorStepProps,
} from "./label-color-step";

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

function render(props: Partial<LabelColorStepProps> = {}): string {
  return renderToStaticMarkup(
    createElement(LabelColorStep, {
      colorState: "ready",
      colors: [RED, BLUE],
      selectedId: RED.id,
      onRetry: () => {},
      onSelect: () => {},
      onApply: () => {},
      ...props,
    }),
  );
}

describe("LabelColorStep", () => {
  it("renders a radiogroup with the backend colors", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Цвета метки"');
    expect(html.match(/role="radio"/g)).toHaveLength(2);
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain("Красный");
    expect(html).toContain("Синий");
    expect(html).toContain("#DC2626");
    expect(html).toContain("#2563EB");
    expect(html).toContain("check.svg");
    expect(html).toContain("text-[16px]");
  });

  it("renders dividers only between rows", () => {
    const html = render();

    expect(html.match(/border-b border-app-stroke/g)).toHaveLength(1);
  });

  it("renders the apply button", () => {
    const html = render();

    expect(html).toContain("Выбрать");
    expect(html).not.toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Выбрать<\/button>/,
    );
  });

  it("disables apply without a selected color", () => {
    const html = render({ selectedId: null });

    expect(html).toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Выбрать<\/button>/,
    );
  });

  it("renders the loading state", () => {
    const html = render({ colorState: "loading", colors: [] });

    expect(html).toContain("Загружаем цвета…");
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-live="polite"');
    expect(html).not.toContain('role="radiogroup"');
    expect(html).toMatch(
      /<button(?=[^>]*disabled="")[^>]*>Выбрать<\/button>/,
    );
  });

  it("renders the error state with retry", () => {
    const html = render({ colorState: "error", colors: [] });

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
    expect(html).toContain('role="alert"');
    expect(html).not.toContain('role="radiogroup"');
  });

  it("renders the empty state", () => {
    const html = render({ colorState: "empty", colors: [] });

    expect(html).toContain("Нет доступных цветов");
    expect(html).not.toContain('role="radiogroup"');
  });
});
