import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { DailyProgressCard } from "./daily-progress-card";
import type { DailyProgressCardProps } from "./daily-progress-card";

function renderCard(props: DailyProgressCardProps): string {
  return renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(DailyProgressCard, props),
    ),
  );
}

describe("DailyProgressCard", () => {
  it("renders the Figma progress card with a proportional ring", () => {
    const html = renderCard({
      completed: 10,
      total: 15,
    });

    expect(html).toContain('href="/tasks"');
    expect(html).toContain("Всё идёт по плану!");
    expect(html).toContain("10 из 15 задач на сегодня выполнено");
    expect(html).toContain('role="progressbar"');
    expect(html).toContain('aria-valuenow="10"');
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("min-h-[72px]");
    expect(html).toContain("size-[40px]");
    expect(html).toContain("size-[18px]");
  });

  it("renders the empty state with an accent dot", () => {
    const html = renderCard({
      completed: 0,
      total: 0,
    });

    expect(html).toContain("Чем займёмся?");
    expect(html).toContain("Создайте первую задачу на сегодня");
    expect(html).toContain('aria-valuenow="0"');
    expect(html).toContain("stroke-app-accent");
  });

  it("renders a loading state without progress copy or progress semantics", () => {
    const html = renderCard({
      completed: 0,
      status: "loading",
      total: 0,
    });

    expect(html).toContain('aria-busy="true"');
    expect(html).toContain("Загружаем прогресс");
    expect(html).toContain("skeleton-shimmer");
    expect(html).not.toContain("Всё идёт по плану!");
    expect(html).not.toContain("Чем займёмся?");
    expect(html).not.toContain('role="progressbar"');
    expect(html).not.toContain("stroke-app-accent");
  });

  it("renders an error state that still opens the tasks screen", () => {
    const html = renderCard({
      completed: 0,
      status: "error",
      total: 0,
    });

    expect(html).toContain("Не удалось загрузить прогресс");
    expect(html).toContain("Откройте задачи и повторите попытку");
    expect(html).toContain('href="/tasks"');
    expect(html).not.toContain("stroke-app-accent");
  });
});
