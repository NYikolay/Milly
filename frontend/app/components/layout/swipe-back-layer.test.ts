import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";

import { TelegramProvider } from "~/providers/telegram-provider";

import { SwipeBackLayer } from "./swipe-back-layer";

describe("SwipeBackLayer", () => {
  it("renders children without the indicator on the server", () => {
    const router = createMemoryRouter(
      [
        {
          path: "/tasks/:id",
          element: createElement(
            TelegramProvider,
            null,
            createElement(
              SwipeBackLayer,
              null,
              createElement("p", null, "Контент"),
            ),
          ),
        },
      ],
      { initialEntries: ["/tasks/42"] },
    );

    const html = renderToStaticMarkup(
      createElement(RouterProvider, { router }),
    );

    expect(html).toContain("Контент");
    expect(html).not.toContain("bg-app-icon-button");
  });
});
