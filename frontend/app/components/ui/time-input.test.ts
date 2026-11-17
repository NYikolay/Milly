import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { TimeInput } from "./time-input";

describe("TimeInput", () => {
  it("renders the default due-step pill", () => {
    const html = renderToStaticMarkup(
      createElement(TimeInput, {
        value: "16:00",
        onChange: () => {},
        ariaLabel: "Время",
      }),
    );

    expect(html).toContain("rounded-[15px]");
    expect(html).toContain("text-[17px]");
    expect(html).toContain("focus-visible:outline-solid");
  });

  it("forwards the minimum time to the native input", () => {
    const html = renderToStaticMarkup(
      createElement(TimeInput, {
        value: "20:00",
        min: "20:00",
        onChange: () => {},
      }),
    );

    expect(html).toContain('min="20:00"');
  });

  it("renders the large schedule pill", () => {
    const html = renderToStaticMarkup(
      createElement(TimeInput, {
        value: "16:00",
        onChange: () => {},
        size: "large",
      }),
    );

    expect(html).toContain("h-[51px]");
    expect(html).toContain("text-[16px]");
  });

  it("renders the compact reminders pill", () => {
    const html = renderToStaticMarkup(
      createElement(TimeInput, {
        value: "14:00",
        onChange: () => {},
        ariaLabel: "Время",
        size: "compact",
      }),
    );

    expect(html).toContain("rounded-[15px]");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("focus-visible:outline-solid");
    expect(html).not.toContain("rounded-xl");
  });
});
