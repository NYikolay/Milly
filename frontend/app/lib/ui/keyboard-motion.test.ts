import { describe, expect, it } from "vitest";

import {
  initialKeyboardMotion,
  reduceKeyboardMotion,
  type KeyboardMotionState,
} from "./keyboard-motion";

const TRANSITION_MS = 450;
const PREANNOUNCE_INSET = 200;

function focus(
  state: KeyboardMotionState,
  input: {
    inset?: number;
    cachedInset?: number;
    canPreannounce?: boolean;
    now?: number;
  } = {},
): KeyboardMotionState {
  return reduceKeyboardMotion(state, {
    type: "focus",
    inset: input.inset ?? 0,
    cachedInset: input.cachedInset ?? 0,
    canPreannounce: input.canPreannounce ?? true,
    preannounceInset: PREANNOUNCE_INSET,
    transitionMs: TRANSITION_MS,
    now: input.now ?? 1000,
  });
}

function measure(
  state: KeyboardMotionState,
  inset: number,
  now = 1100,
): KeyboardMotionState {
  return reduceKeyboardMotion(state, { type: "measure", inset, now });
}

describe("reduceKeyboardMotion", () => {
  it("pre-announces the cached keyboard height on focus", () => {
    const state = focus(initialKeyboardMotion, { cachedInset: 300 });

    expect(state).toMatchObject({
      target: 300,
      transition: "normal",
      intent: "open",
      observedOpen: false,
      catchingUp: false,
      deadline: 1000 + TRANSITION_MS,
    });
  });

  it("starts with a provisional height when no keyboard height is known", () => {
    const state = focus(initialKeyboardMotion);

    expect(state).toMatchObject({
      target: PREANNOUNCE_INSET,
      transition: "normal",
      catchingUp: true,
      deadline: 1000 + TRANSITION_MS,
    });
  });

  it("uses the measured inset when the keyboard is already open", () => {
    const state = focus(initialKeyboardMotion, { inset: 120 });

    expect(state).toMatchObject({
      target: 120,
      transition: "normal",
      observedOpen: true,
      deadline: 0,
    });
  });

  it("immediately targets zero on blur", () => {
    const state = reduceKeyboardMotion(
      focus(initialKeyboardMotion, { cachedInset: 300 }),
      { type: "blur" },
    );

    expect(state).toMatchObject({
      target: 0,
      transition: "normal",
      intent: "close",
      observedOpen: false,
      catchingUp: false,
      deadline: 0,
    });
  });

  it("ignores intermediate measurements below the pre-announced height", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });

    expect(measure(opened, 150)).toMatchObject({
      target: 300,
      observedOpen: true,
    });
  });

  it("keeps the transition when the measured height matches the target", () => {
    const opened = focus(initialKeyboardMotion);
    const state = measure(opened, PREANNOUNCE_INSET);

    expect(state).toMatchObject({
      target: PREANNOUNCE_INSET,
      transition: "normal",
      observedOpen: true,
    });
  });

  it("retargets upward when the measured keyboard is taller", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });

    expect(measure(opened, 340)).toMatchObject({
      target: 340,
      transition: "normal",
      observedOpen: true,
    });
  });

  it("accepts a shorter measurement after the pre-announce window", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });

    expect(measure(opened, 250, 1000 + TRANSITION_MS)).toMatchObject({
      target: 250,
      transition: "normal",
    });
  });

  it("uses the catch-up transition when no height was cached", () => {
    const opened = focus(initialKeyboardMotion);

    expect(measure(opened, 160)).toMatchObject({
      target: PREANNOUNCE_INSET,
      catchingUp: true,
    });

    expect(measure(opened, 300)).toMatchObject({
      target: 300,
      transition: "catch-up",
    });
  });

  it("does not lower the pre-announced target for a late partial", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });
    const partial = measure(opened, 100, 1400);

    expect(partial).toMatchObject({
      target: 300,
      observedOpen: true,
    });
  });

  it("waits for the keyboard while the input stays focused", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });

    expect(measure(opened, 0)).toEqual(opened);
  });

  it("closes after the keyboard was observed and then disappeared", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });
    const observed = measure(opened, 150);
    const closed = measure(observed, 0, 1200);

    expect(closed).toMatchObject({
      target: 0,
      intent: null,
      observedOpen: false,
      deadline: 0,
    });
  });

  it("ignores measurements while the keyboard is closing", () => {
    const blurred = reduceKeyboardMotion(
      focus(initialKeyboardMotion, { cachedInset: 300 }),
      { type: "blur" },
    );

    expect(measure(blurred, 250)).toMatchObject({
      target: 0,
      intent: "close",
      observedOpen: false,
    });

    expect(measure(blurred, 0)).toMatchObject({ target: 0, intent: null });
  });

  it("applies measurements without a focus intent", () => {
    expect(measure(initialKeyboardMotion, 300)).toMatchObject({
      target: 300,
      transition: "normal",
    });
  });

  it("resets to the initial state", () => {
    const opened = focus(initialKeyboardMotion, { cachedInset: 300 });

    expect(
      reduceKeyboardMotion(opened, { type: "reset" }),
    ).toEqual(initialKeyboardMotion);
  });
});
