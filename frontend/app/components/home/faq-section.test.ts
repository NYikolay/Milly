import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import logoIcon from "~/assets/icons/Logo.svg";

import { FaqSection } from "./faq-section";

describe("FaqSection", () => {
  it("renders the Figma FAQ card with updated radii and typography", () => {
    const html = renderToStaticMarkup(
      createElement(FaqSection, { onAction: () => {} }),
    );

    expect(html).toContain("FAQ");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("text-[13px]");
    expect(html).toContain("size-[18px]");
    expect(html).toContain(`src="${logoIcon}"`);
    expect(html).toContain("data:image/svg+xml");
    expect(html).toContain("Milly");
    expect(html).toContain("Изучите возможности приложения");
    expect(html).toContain("Экспорт данных");
    expect(html).toContain("Выгрузка данных в удобный формат");
    expect(html).toContain("border-b border-app-stroke");
  });
});
