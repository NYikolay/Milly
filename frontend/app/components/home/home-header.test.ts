import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import logoIcon from "~/assets/icons/Logo.svg";

import { HomeHeader } from "./home-header";

describe("HomeHeader", () => {
  it("renders the user photo, greeting and settings button", () => {
    const html = renderToStaticMarkup(
      createElement(HomeHeader, {
        greeting: "Привет, Николай!",
        photoUrl: "https://t.me/i/userpic/320/user.jpg",
      }),
    );

    expect(html).toContain('src="https://t.me/i/userpic/320/user.jpg"');
    expect(html).toContain("size-[45px]");
    expect(html).toContain("rounded-full");
    expect(html).toContain("object-cover");
    expect(html).toContain("border-app-accent-soft");
    expect(html).toContain("Привет, Николай!");
    expect(html).toContain("text-[24px]");
    expect(html).toContain("font-bold");
    expect(html).toContain('aria-label="Настройки"');
    expect(html).toContain("size-[24px]");
  });

  it("falls back to the Milly logo when there is no photo", () => {
    const html = renderToStaticMarkup(
      createElement(HomeHeader, {
        greeting: "Привет!",
        photoUrl: null,
      }),
    );

    expect(html).toContain(`src="${logoIcon}"`);
    expect(html).not.toContain("https://t.me/i/userpic");
    expect(html).toContain("Привет!");
  });
});
