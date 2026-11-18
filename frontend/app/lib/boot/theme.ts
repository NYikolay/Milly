export function getThemeBootstrapScript(): string {
  return `(() => {
  try {
    const app = window.Telegram && window.Telegram.WebApp;
    const inTelegram = Boolean(app && app.platform && app.platform !== "unknown");
    const scheme = inTelegram
      ? app.colorScheme
      : window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
    document.documentElement.dataset.appTheme = scheme;
  } catch {
    document.documentElement.dataset.appTheme = "light";
  }
})();`;
}
