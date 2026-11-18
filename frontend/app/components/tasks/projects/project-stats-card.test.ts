import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectStatsCard } from "./project-stats-card";

describe("ProjectStatsCard", () => {
  it("renders both values, labels and a divider", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectStatsCard, {
        activeCount: 4,
        secondaryLabel: "задач в планах",
        secondaryValue: 18,
      }),
    );

    expect(html).toContain("4");
    expect(html).toContain("активных проекта");
    expect(html).toContain("18");
    expect(html).toContain("задач в планах");
    expect(html).toContain("bg-app-stroke");
    expect(html).toContain("text-app-accent");
    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("text-[13px]");
    expect(html).not.toContain("dark:");
  });
});
