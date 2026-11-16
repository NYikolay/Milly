import {
  Links,
  Meta,
  Outlet,
  Scripts,
  ScrollRestoration,
} from "react-router";

import type { Route } from "./+types/root";
import { AppErrorBoundary } from "./components/errors/app-error-boundary";
import { AppToaster } from "./components/ui/app-toaster";
import { getBootWatchdogScript } from "./lib/boot/watchdog";
import { FORCED_APP_THEME } from "./lib/theme";
import { AppProviders } from "./providers/app-providers";
import "./app.css";

export const links: Route.LinksFunction = () => [];

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" data-app-theme={FORCED_APP_THEME}>
      <head>
        <meta charSet="utf-8" />
        <meta
          name="viewport"
          content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-visual"
        />
        <script
          dangerouslySetInnerHTML={{
            __html: getBootWatchdogScript(),
          }}
        />
        <script src="https://telegram.org/js/telegram-web-app.js" />
        <Meta />
        <Links />
        <script
          dangerouslySetInnerHTML={{
            __html: `(() => {
              try {
                const app = window.Telegram && window.Telegram.WebApp;
                const inTelegram = Boolean(app && app.platform && app.platform !== "unknown");
                const scheme = inTelegram
                  ? app.colorScheme
                  : window.matchMedia("(prefers-color-scheme: dark)").matches
                    ? "dark"
                    : "light";
                document.documentElement.dataset.appTheme =
                  scheme === "light" ? "${FORCED_APP_THEME}" : scheme;
              } catch {
                document.documentElement.dataset.appTheme = "${FORCED_APP_THEME}";
              }
            })();`,
          }}
        />
      </head>
      <body>
        {children}
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

export default function App() {
  return (
    <AppProviders>
      <Outlet />
      <AppToaster />
    </AppProviders>
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  return <AppErrorBoundary error={error} />;
}
