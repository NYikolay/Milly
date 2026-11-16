import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { SearchLoadMore } from "./search-load-more";

describe("SearchLoadMore", () => {
  it("renders a skeleton while the next page is loading", () => {
    const html = renderToStaticMarkup(
      createElement(SearchLoadMore, {
        hasNextPage: true,
        isFetchingNextPage: true,
        isFetchNextPageError: false,
        onRetry: vi.fn(),
      }),
    );

    expect(html).toContain("skeleton-shimmer");
  });

  it("renders a retry action for a failed next page", () => {
    const html = renderToStaticMarkup(
      createElement(SearchLoadMore, {
        hasNextPage: true,
        isFetchingNextPage: false,
        isFetchNextPageError: true,
        onRetry: vi.fn(),
      }),
    );

    expect(html).toContain("Не удалось загрузить ещё задачи");
    expect(html).toContain("Повторить");
    expect(html).toContain('role="alert"');
  });

  it("renders nothing at the end of the list", () => {
    expect(
      renderToStaticMarkup(
        createElement(SearchLoadMore, {
          hasNextPage: false,
          isFetchingNextPage: false,
          isFetchNextPageError: false,
          onRetry: vi.fn(),
        }),
      ),
    ).toBe("");
  });
});
