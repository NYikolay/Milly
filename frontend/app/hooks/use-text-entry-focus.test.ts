import { createElement } from "react";
import type { FocusEvent } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  slots: [] as unknown[],
  cursor: 0,
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();

  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = mocks.cursor++;

      if (!(index in mocks.slots)) {
        mocks.slots[index] =
          typeof initial === "function" ? (initial as () => unknown)() : initial;
      }

      function setState(next: unknown): void {
        const previous = mocks.slots[index];

        mocks.slots[index] =
          typeof next === "function"
            ? (next as (previous: unknown) => unknown)(previous)
            : next;
      }

      return [mocks.slots[index], setState];
    },
  };
});

import {
  useTextEntryFocus,
  type TextEntryFocus,
} from "./use-text-entry-focus";

class FakeInput {}
class FakeTextarea {}
class FakeButton {}

function focusEvent(
  target: unknown,
  relatedTarget: unknown = null,
): FocusEvent<HTMLElement> {
  return { target, relatedTarget } as unknown as FocusEvent<HTMLElement>;
}

function renderFocus(): TextEntryFocus {
  mocks.cursor = 0;
  let captured: TextEntryFocus | undefined;

  function Probe(): null {
    captured = useTextEntryFocus();
    return null;
  }

  renderToStaticMarkup(createElement(Probe));

  if (!captured) {
    throw new Error("useTextEntryFocus was not rendered");
  }

  return captured;
}

describe("useTextEntryFocus", () => {
  beforeEach(() => {
    mocks.slots.length = 0;
    mocks.cursor = 0;
    vi.stubGlobal("HTMLInputElement", FakeInput);
    vi.stubGlobal("HTMLTextAreaElement", FakeTextarea);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("activates when a text field receives focus", () => {
    renderFocus().onFocus(focusEvent(new FakeInput()));

    expect(renderFocus().isTextEntryFocused).toBe(true);
  });

  it("ignores focus on non-text controls", () => {
    renderFocus().onFocus(focusEvent(new FakeButton()));

    expect(renderFocus().isTextEntryFocused).toBe(false);
  });

  it("stays active while focus moves between text fields", () => {
    let focus = renderFocus();
    focus.onFocus(focusEvent(new FakeTextarea()));
    focus = renderFocus();
    focus.onBlur(focusEvent(new FakeTextarea(), new FakeInput()));

    expect(renderFocus().isTextEntryFocused).toBe(true);
  });

  it("deactivates when focus leaves text fields", () => {
    let focus = renderFocus();
    focus.onFocus(focusEvent(new FakeInput()));
    focus = renderFocus();
    focus.onBlur(focusEvent(new FakeInput(), new FakeButton()));

    expect(renderFocus().isTextEntryFocused).toBe(false);
  });

  it("ignores blur from a non-text target", () => {
    let focus = renderFocus();
    focus.onFocus(focusEvent(new FakeInput()));
    focus = renderFocus();
    focus.onBlur(focusEvent(new FakeButton()));

    expect(renderFocus().isTextEntryFocused).toBe(true);
  });
});
