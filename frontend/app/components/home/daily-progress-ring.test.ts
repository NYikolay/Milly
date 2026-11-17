import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import logoIcon from "~/assets/icons/Logo.svg";

import { DailyProgressRing } from "./daily-progress-ring";
import type { DailyProgressRingProps } from "./daily-progress-ring";

function render(props: DailyProgressRingProps): string {
  return renderToStaticMarkup(createElement(DailyProgressRing, props));
}

describe("DailyProgressRing", () => {
  it("renders a proportional progress arc with the Milly logo", () => {
    const html = render({ completed: 2, total: 6 });

    expect(html).toContain('role="progressbar"');
    expect(html).toContain('aria-label="Прогресс дня"');
    expect(html).toContain('aria-valuemin="0"');
    expect(html).toContain('aria-valuemax="6"');
    expect(html).toContain('aria-valuenow="2"');
    expect(html).toContain("stroke-app-stroke");
    expect(html).toContain("stroke-app-accent");
    expect(html).toContain("<path");
    expect(html).toContain('stroke-linecap="round"');
    expect(html).toContain(`src="${logoIcon}"`);
  });

  it("renders an accent dot when there are no tasks", () => {
    const html = render({ completed: 0, total: 0 });

    expect(html).toContain('aria-valuenow="0"');
    expect(html).toContain('aria-valuemax="1"');
    expect(html).toContain("<path");
    expect(html).toContain("stroke-app-accent");
  });

  it("renders no accent arc when tasks exist but none are completed", () => {
    const html = render({ completed: 0, total: 6 });

    expect(html).toContain('aria-valuenow="0"');
    expect(html).toContain("stroke-app-stroke");
    expect(html).not.toContain("stroke-app-accent");
    expect(html).not.toContain("<path");
  });

  it("renders a full accent circle when all tasks are completed", () => {
    const html = render({ completed: 6, total: 6 });

    expect(html).toContain('aria-valuenow="6"');
    expect(html).toContain("stroke-app-accent");
    expect(html).not.toContain("<path");
  });

  it("normalizes completed values outside the 0..total range", () => {
    const html = render({ completed: 10, total: 6 });

    expect(html).toContain('aria-valuenow="6"');
    expect(html).not.toContain("<path");
  });

  it("hides progress semantics while loading", () => {
    const html = render({ completed: 0, showProgress: false, total: 0 });

    expect(html).not.toContain('role="progressbar"');
    expect(html).not.toContain("stroke-app-accent");
    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain(`src="${logoIcon}"`);
  });
});
