import { describe, expect, it } from "vitest";

import { shouldLoadNextPage } from "./search-pagination";

describe("shouldLoadNextPage", () => {
  it("loads only when a next page exists and nothing is in flight", () => {
    expect(
      shouldLoadNextPage({
        hasNextPage: true,
        isFetchingNextPage: false,
        isFetchNextPageError: false,
        isPlaceholderData: false,
      }),
    ).toBe(true);
  });

  it("blocks stale placeholder data and errors", () => {
    const base = {
      hasNextPage: true,
      isFetchingNextPage: false,
      isFetchNextPageError: false,
      isPlaceholderData: false,
    };
    expect(shouldLoadNextPage({ ...base, isPlaceholderData: true })).toBe(false);
    expect(shouldLoadNextPage({ ...base, isFetchingNextPage: true })).toBe(false);
    expect(shouldLoadNextPage({ ...base, isFetchNextPageError: true })).toBe(false);
    expect(shouldLoadNextPage({ ...base, hasNextPage: false })).toBe(false);
  });
});
