import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import {
  selectSeriesScope,
  SeriesScopeSelector,
  type SeriesScopeSelectorProps,
} from "./series-scope-selector";

function render(props: Partial<SeriesScopeSelectorProps> = {}): string {
  return renderToStaticMarkup(
    createElement(SeriesScopeSelector, {
      value: "this",
      onChange: () => undefined,
      ...props,
    }),
  );
}

describe("SeriesScopeSelector", () => {
  it("renders both scope options in a radiogroup", () => {
    const html = render();

    expect(html).toContain('role="radiogroup"');
    expect(html).toContain("Эта задача");
    expect(html).toContain("Все задачи");
    expect(html.match(/role="radio"/g)?.length).toBe(2);
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("rounded-[25px]");
    expect(html).toContain("gap-0");
    expect(html).toContain("px-[15px]");
  });

  it("marks the selected option and exposes aria-checked", () => {
    const html = render({ value: "this" });

    expect(html).toMatch(
      /<button(?=[^>]*aria-checked="true")[^>]*>.*?Эта задача/s,
    );
    expect(html).toMatch(
      /<button(?=[^>]*aria-checked="false")[^>]*>.*?Все задачи/s,
    );
    expect(html).toContain("Изменится только эта задача");
    expect(html).not.toContain(
      "Изменения применяются ко всем повторяющимся задачам серии.",
    );
  });

  it("shows the all-tasks hint and the created-date warning for all", () => {
    const html = render({ value: "all" });

    expect(html).toContain(
      "Изменения применяются ко всем повторяющимся задачам серии.",
    );
    expect(html).toContain("Даты уже созданных задач не изменятся.");
  });

  it("allows removing the hint inset inside padded sheets", () => {
    const html = render({ value: "all", hintClassName: "px-0" });

    expect(html).toContain("px-0");
  });

  it("keeps both options reachable with Tab", () => {
    const html = render();

    expect(html.match(/role="radio"/g)?.length).toBe(2);
    expect(html).not.toContain('tabindex="-1"');
  });

  it("reports scope changes", () => {
    const onChange = vi.fn();

    selectSeriesScope("all", onChange);

    expect(onChange).toHaveBeenCalledWith("all");
  });
});
