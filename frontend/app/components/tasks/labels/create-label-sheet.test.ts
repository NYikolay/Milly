import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ColorResponse } from "~/lib/colors/types";
import type { LabelResponse } from "~/lib/labels/types";

import {
  CreateLabelSheet,
  type CreateLabelSheetProps,
} from "./create-label-sheet";

const sheet = vi.hoisted(() => ({
  open: false,
  title: "",
  onBack: undefined as (() => void) | undefined,
  expanded: false,
  showCloseButton: false,
  swipeToClose: false,
  panelAnimateLayout: false,
  bodyClassName: "",
  enabled: undefined as boolean | undefined,
  mutate: vi.fn(),
  isPending: false,
  createOptions: undefined as
    | {
        onCreated: (created: LabelResponse) => void;
        onError: (error: Error) => void;
      }
    | undefined,
}));

const palette = vi.hoisted(() => ({
  state: undefined as
    | {
        data: ColorResponse[] | undefined;
        isPending: boolean;
        isError: boolean;
        refetch: () => void;
      }
    | undefined,
}));

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: (options: { enabled: boolean }) => {
    sheet.enabled = options.enabled;
    return palette.state;
  },
}));

vi.mock("~/hooks/use-create-label", () => ({
  useCreateLabel: (options: {
    onCreated: (created: LabelResponse) => void;
    onError: (error: Error) => void;
  }) => {
    sheet.createOptions = options;
    return { mutate: sheet.mutate, isPending: sheet.isPending };
  },
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      impact: () => {},
      notification: () => {},
      selection: () => {},
    },
  }),
}));

vi.mock("~/components/ui/bottom-sheet", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/ui/bottom-sheet")
  >();

  return {
    ...actual,
    BottomSheet: (props: {
      open: boolean;
      title: string;
      onBack?: () => void;
      expanded?: boolean;
      showCloseButton?: boolean;
      swipeToClose?: boolean;
      panelAnimateLayout?: boolean;
      bodyClassName?: string;
      children: ReactNode;
    }) => {
      sheet.open = props.open;
      sheet.title = props.title;
      sheet.onBack = props.onBack;
      sheet.expanded = props.expanded === true;
      sheet.showCloseButton = props.showCloseButton === true;
      sheet.swipeToClose = props.swipeToClose === true;
      sheet.panelAnimateLayout = props.panelAnimateLayout === true;
      sheet.bodyClassName = props.bodyClassName ?? "";

      return createElement("div", null, props.children);
    },
  };
});

const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

function render(props: Partial<CreateLabelSheetProps> = {}): string {
  return renderToStaticMarkup(
    createElement(CreateLabelSheet, {
      open: true,
      onOpenChange: () => {},
      ...props,
    }),
  );
}

describe("CreateLabelSheet", () => {
  it("configures the form step as an expanded swipeable sheet", () => {
    palette.state = {
      data: [RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };

    const html = render();

    expect(sheet.open).toBe(true);
    expect(sheet.title).toBe("Создание метки");
    expect(sheet.onBack).toBeUndefined();
    expect(sheet.expanded).toBe(true);
    expect(sheet.showCloseButton).toBe(true);
    expect(sheet.swipeToClose).toBe(true);
    expect(sheet.panelAnimateLayout).toBe(true);
    expect(sheet.bodyClassName).toBe("px-[15px] pt-[15px]");
    expect(sheet.enabled).toBe(true);
    expect(sheet.createOptions).toBeDefined();
    expect(html).toContain("Название *");
    expect(html).toContain("Красный");
    expect(html).toContain("Готово");
  });

  it("keeps the palette query disabled while closed", () => {
    palette.state = {
      data: [RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };

    render({ open: false });

    expect(sheet.open).toBe(false);
    expect(sheet.enabled).toBe(false);
  });

  it("renders the palette loading state", () => {
    palette.state = {
      data: undefined,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    };

    const html = render();

    expect(html).toContain("Загружаем цвета…");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });

  it("renders the palette error state", () => {
    palette.state = {
      data: undefined,
      isPending: false,
      isError: true,
      refetch: vi.fn(),
    };

    const html = render();

    expect(html).toContain("Не удалось загрузить цвета");
    expect(html).toContain("Повторить");
  });

  it("passes the created callback and error callback to the mutation", () => {
    palette.state = {
      data: [RED],
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    };

    render();

    expect(sheet.createOptions?.onCreated).toBeTypeOf("function");
    expect(sheet.createOptions?.onError).toBeTypeOf("function");
  });
});
