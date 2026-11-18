import { describe, expect, it } from "vitest";

import { getThemeBootstrapScript } from "./theme";

interface FakeTelegram {
  platform?: string;
  colorScheme?: "light" | "dark";
}

function runScript(
  telegram: FakeTelegram | null,
  prefersDark: boolean,
): string | undefined {
  const dataset: Record<string, string> = {};
  const documentStub = { documentElement: { dataset } };
  const windowStub = {
    Telegram: telegram ? { WebApp: telegram } : undefined,
    matchMedia: (query: string) => ({
      matches: query.includes("prefers-color-scheme: dark") ? prefersDark : false,
    }),
  };

  new Function("window", "document", getThemeBootstrapScript())(
    windowStub,
    documentStub,
  );

  return dataset.appTheme;
}

describe("getThemeBootstrapScript", () => {
  it("takes the theme from the Telegram color scheme", () => {
    expect(runScript({ platform: "ios", colorScheme: "light" }, true)).toBe(
      "light",
    );
    expect(runScript({ platform: "ios", colorScheme: "dark" }, false)).toBe(
      "dark",
    );
  });

  it("falls back to prefers-color-scheme outside Telegram", () => {
    expect(runScript(null, true)).toBe("dark");
    expect(runScript(null, false)).toBe("light");
    expect(
      runScript({ platform: "unknown", colorScheme: "dark" }, false),
    ).toBe("light");
  });
});
