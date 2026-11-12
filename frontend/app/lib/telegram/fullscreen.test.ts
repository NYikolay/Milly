import { describe, expect, it, vi } from "vitest";

import { expandIfNeeded, requestFullscreenOnLaunch } from "./fullscreen";
import type { TelegramWebApp } from "./types";

function createWebApp(overrides: Partial<TelegramWebApp> = {}) {
  const requestFullscreen = vi.fn();
  const expand = vi.fn();
  const app = {
    platform: "android",
    isExpanded: true,
    isFullscreen: false,
    isVersionAtLeast: (version: string) => version === "8.0",
    requestFullscreen,
    expand,
    ...overrides,
  } as unknown as TelegramWebApp;
  return { app, requestFullscreen, expand };
}

describe("requestFullscreenOnLaunch", () => {
  it("requests fullscreen on Bot API 8.0+ in Telegram", () => {
    const { app, requestFullscreen } = createWebApp();
    expect(requestFullscreenOnLaunch(app)).toBe(true);
    expect(requestFullscreen).toHaveBeenCalledTimes(1);
  });

  it("skips older clients", () => {
    const { app, requestFullscreen } = createWebApp({
      isVersionAtLeast: () => false,
    });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });

  it("skips non-Telegram environments", () => {
    const { app, requestFullscreen } = createWebApp({ platform: "unknown" });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });

  it("skips when already fullscreen", () => {
    const { app, requestFullscreen } = createWebApp({ isFullscreen: true });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });

  it("does not throw without the method", () => {
    const { app, requestFullscreen } = createWebApp({
      requestFullscreen: undefined,
    });
    expect(requestFullscreenOnLaunch(app)).toBe(false);
    expect(requestFullscreen).not.toHaveBeenCalled();
  });
});

describe("expandIfNeeded", () => {
  it("expands a compact app", () => {
    const { app, expand } = createWebApp({ isExpanded: false });
    expandIfNeeded(app);
    expect(expand).toHaveBeenCalledTimes(1);
  });

  it("keeps an expanded app", () => {
    const { app, expand } = createWebApp({ isExpanded: true });
    expandIfNeeded(app);
    expect(expand).not.toHaveBeenCalled();
  });
});
