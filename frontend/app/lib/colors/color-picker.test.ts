import { describe, expect, it } from "vitest";

import {
  getColorPickerState,
  pickInitialColorId,
} from "./color-picker";
import type { ColorResponse } from "./types";

const BLUE: ColorResponse = {
  id: 1,
  slug: "blue",
  name: "Синий",
  hex: "#2563EB",
};
const RED: ColorResponse = {
  id: 4,
  slug: "red",
  name: "Красный",
  hex: "#DC2626",
};

describe("getColorPickerState", () => {
  it("reports loading until the first palette response", () => {
    expect(
      getColorPickerState({
        isPending: true,
        isError: false,
        hasData: false,
        count: 0,
      }),
    ).toBe("loading");
  });

  it("reports error only without cached data", () => {
    expect(
      getColorPickerState({
        isPending: false,
        isError: true,
        hasData: false,
        count: 0,
      }),
    ).toBe("error");
    expect(
      getColorPickerState({
        isPending: false,
        isError: true,
        hasData: true,
        count: 2,
      }),
    ).toBe("ready");
  });

  it("reports empty and ready states", () => {
    expect(
      getColorPickerState({
        isPending: false,
        isError: false,
        hasData: true,
        count: 0,
      }),
    ).toBe("empty");
    expect(
      getColorPickerState({
        isPending: false,
        isError: false,
        hasData: true,
        count: 2,
      }),
    ).toBe("ready");
  });
});

describe("pickInitialColorId", () => {
  it("keeps a still-valid current color", () => {
    expect(pickInitialColorId([RED, BLUE], RED.id)).toBe(RED.id);
  });

  it("falls back to the first color for null or missing ids", () => {
    expect(pickInitialColorId([BLUE, RED], null)).toBe(BLUE.id);
    expect(pickInitialColorId([BLUE, RED], 99)).toBe(BLUE.id);
  });

  it("returns null for an empty palette", () => {
    expect(pickInitialColorId([], null)).toBeNull();
  });
});
