import { createElement, createRef, isValidElement } from "react";
import type { ReactElement, ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createPresetRepeat } from "~/lib/tasks/repeat";
import type { TaskRepeat } from "~/lib/tasks/types";

import {
  getNextRepeatMenuIndex,
  handleRepeatMenuKeyDown,
  RepeatMenu,
  RepeatMenuContent,
} from "./repeat-menu";
import type { RepeatMenuContentProps } from "./repeat-menu";

function render(
  repeat: TaskRepeat | null = null,
  props: Partial<RepeatMenuContentProps> = {},
): string {
  return renderToStaticMarkup(
    createElement(RepeatMenuContent, {
      repeat,
      onSelectPreset: () => {},
      onCustom: () => {},
      onClose: () => {},
      ...props,
    }),
  );
}

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") {
    return String(node);
  }

  if (Array.isArray(node)) {
    return node.map(textOf).join("");
  }

  if (isValidElement<{ children?: ReactNode }>(node)) {
    return textOf(node.props.children);
  }

  return "";
}

type FoundButton = ReactElement<{
  onClick: () => void;
  className?: string;
}>;

function findButton(node: ReactNode, label: string): FoundButton | null {
  if (Array.isArray(node)) {
    for (const child of node) {
      const found = findButton(child, label);

      if (found) {
        return found;
      }
    }

    return null;
  }

  if (!isValidElement<{ children?: ReactNode; onClick?: () => void }>(node)) {
    return null;
  }

  if (node.type === "button" && textOf(node.props.children).trim() === label) {
    return node as FoundButton;
  }

  const children = node.props.children;

  if (Array.isArray(children)) {
    for (const child of children) {
      const found = findButton(child, label);

      if (found) {
        return found;
      }
    }

    return null;
  }

  return findButton(children, label);
}

function optionSelected(html: string, label: string): boolean {
  return new RegExp(
    `<button(?=[^>]*aria-selected="true")[^>]*>(?:(?!</button>).)*${label}`,
    "s",
  ).test(html);
}

describe("RepeatMenu", () => {
  it("renders six options including the off preset", () => {
    const html = render();

    expect(html.match(/role="option"/g)).toHaveLength(6);
    expect(html).toContain("Не повторяется");
    expect(html).toContain("Каждый день");
    expect(html).toContain("Каждую неделю");
    expect(html).toContain("Каждый месяц");
    expect(html).toContain("Каждый год");
    expect(html).toContain("Настроить...");
  });

  it("uses 16px option text", () => {
    const html = render();

    expect(html).toContain("text-[16px]");
  });

  it("marks the off preset when there is no repeat", () => {
    const html = render(null);

    expect(optionSelected(html, "Не повторяется")).toBe(true);
    expect(html.match(/aria-selected="true"/g)).toHaveLength(1);
  });

  it("marks the active preset", () => {
    const html = render(createPresetRepeat("week"));

    expect(optionSelected(html, "Каждую неделю")).toBe(true);
    expect(optionSelected(html, "Не повторяется")).toBe(false);
    expect(html.match(/aria-selected="true"/g)).toHaveLength(1);
  });

  it("marks the custom option for a non-preset repeat", () => {
    const html = render({
      period: "day",
      interval: 14,
      end: { type: "never" },
    });

    expect(optionSelected(html, "Настроить...")).toBe(true);
    expect(html).toMatch(
      /<button(?=[^>]*aria-selected="true")[^>]*>(?:(?!<\/button>).)*text-app-accent/s,
    );
  });

  it("uses the listbox role without handling keys locally", () => {
    const element = RepeatMenuContent({
      repeat: null,
      onSelectPreset: () => {},
      onCustom: () => {},
      onClose: () => {},
    }) as ReactElement<{
      role: string;
      onKeyDown?: unknown;
    }>;

    expect(element.props.role).toBe("listbox");
    expect(element.props.onKeyDown).toBeUndefined();
  });

  it("handles Escape before focus moves from the repeat trigger", () => {
    const onClose = vi.fn();
    const preventDefault = vi.fn();
    const stopPropagation = vi.fn();

    const nextIndex = handleRepeatMenuKeyDown(
      { key: "Escape", preventDefault, stopPropagation },
      -1,
      onClose,
    );

    expect(nextIndex).toBeNull();
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(preventDefault).toHaveBeenCalledTimes(1);
    expect(stopPropagation).toHaveBeenCalledTimes(1);
  });

  it("moves the roving focus with arrow keys", () => {
    expect(getNextRepeatMenuIndex(0, 1)).toBe(1);
    expect(getNextRepeatMenuIndex(0, -1)).toBe(5);
    expect(getNextRepeatMenuIndex(-1, 1)).toBe(0);
    expect(getNextRepeatMenuIndex(-1, -1)).toBe(5);
  });

  it("exposes a single tab stop for the active option", () => {
    const html = render(createPresetRepeat("week"));

    expect(html.match(/tabindex="0"/g)).toHaveLength(1);
    expect(html.match(/tabindex="-1"/g)).toHaveLength(5);
  });

  it("selects the off preset through onSelectPreset(null)", () => {
    const onSelectPreset = vi.fn();
    const onClose = vi.fn();
    const element = RepeatMenuContent({
      repeat: createPresetRepeat("day"),
      onSelectPreset,
      onCustom: () => {},
      onClose,
    });

    findButton(element, "Не повторяется")?.props.onClick();

    expect(onSelectPreset).toHaveBeenCalledWith(null);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("selects a preset through onSelectPreset(period)", () => {
    const onSelectPreset = vi.fn();
    const element = RepeatMenuContent({
      repeat: null,
      onSelectPreset,
      onCustom: () => {},
      onClose: () => {},
    });

    findButton(element, "Каждый месяц")?.props.onClick();

    expect(onSelectPreset).toHaveBeenCalledWith("month");
  });

  it("opens the custom step", () => {
    const onCustom = vi.fn();
    const onClose = vi.fn();
    const element = RepeatMenuContent({
      repeat: null,
      onSelectPreset: () => {},
      onCustom,
      onClose,
    });

    findButton(element, "Настроить...")?.props.onClick();

    expect(onCustom).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("separates every preset including the last one", () => {
    const element = RepeatMenuContent({
      repeat: null,
      onSelectPreset: () => {},
      onCustom: () => {},
      onClose: () => {},
    });

    for (const label of [
      "Не повторяется",
      "Каждый день",
      "Каждую неделю",
      "Каждый месяц",
      "Каждый год",
    ]) {
      const button = findButton(element, label);

      expect(button?.props.className).toContain("border-b");
      expect(button?.props.className).toContain("border-app-stroke");
    }
  });

  it("keeps the custom option accent-colored and without a bottom border", () => {
    const element = RepeatMenuContent({
      repeat: null,
      onSelectPreset: () => {},
      onCustom: () => {},
      onClose: () => {},
    });
    const button = findButton(element, "Настроить...");

    expect(button?.props.className).toContain("text-app-accent");
    expect(button?.props.className).not.toContain("text-app-text");
    expect(button?.props.className).not.toContain("border-b");
  });

  it("does not render the portal during SSR", () => {
    const anchorRef = createRef<HTMLButtonElement | null>();
    const html = renderToStaticMarkup(
      createElement(RepeatMenu, {
        open: true,
        anchorRef,
        repeat: null,
        onSelectPreset: () => {},
        onCustom: () => {},
        onClose: () => {},
      }),
    );

    expect(html).toBe("");
  });
});
