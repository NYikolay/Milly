import { isTelegramEnvironment, supportsVersion } from "./client";
import type { TelegramWebApp } from "./types";

export function requestFullscreenOnLaunch(app: TelegramWebApp): boolean {
  if (
    !isTelegramEnvironment(app) ||
    !supportsVersion("8.0", app) ||
    app.isFullscreen ||
    !app.requestFullscreen
  ) {
    return false;
  }

  app.requestFullscreen();
  return true;
}

export function expandIfNeeded(app: TelegramWebApp): void {
  if (!app.isExpanded) {
    app.expand();
  }
}
