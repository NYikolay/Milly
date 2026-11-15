export type KeyboardMotionTransition = "normal" | "catch-up";

export interface KeyboardMotionState {
  target: number;
  transition: KeyboardMotionTransition;
  intent: "open" | "close" | null;
  observedOpen: boolean;
  catchingUp: boolean;
  deadline: number;
}

export type KeyboardMotionEvent =
  | {
      type: "focus";
      inset: number;
      cachedInset: number;
      canPreannounce: boolean;
      preannounceInset: number;
      transitionMs: number;
      now: number;
    }
  | { type: "blur" }
  | { type: "measure"; inset: number; now: number }
  | { type: "reset" };

export const initialKeyboardMotion: KeyboardMotionState = {
  target: 0,
  transition: "normal",
  intent: null,
  observedOpen: false,
  catchingUp: false,
  deadline: 0,
};

export function reduceKeyboardMotion(
  state: KeyboardMotionState,
  event: KeyboardMotionEvent,
): KeyboardMotionState {
  switch (event.type) {
    case "focus": {
      const canPreannounce = event.canPreannounce && event.inset === 0;
      const catchingUp = event.cachedInset === 0;

      if (canPreannounce) {
        return {
          target:
            event.cachedInset > 0
              ? event.cachedInset
              : event.preannounceInset,
          transition: "normal",
          intent: "open",
          observedOpen: false,
          catchingUp,
          deadline: event.now + event.transitionMs,
        };
      }

      return {
        target: event.inset > 0 ? event.inset : state.target,
        transition: "normal",
        intent: "open",
        observedOpen: event.inset > 0,
        catchingUp,
        deadline: 0,
      };
    }
    case "blur":
      return {
        ...state,
        target: 0,
        transition: "normal",
        intent: "close",
        observedOpen: false,
        catchingUp: false,
        deadline: 0,
      };
    case "measure": {
      const { inset, now } = event;

      if (state.intent === "close") {
        return inset === 0
          ? { ...state, intent: null, catchingUp: false }
          : state;
      }

      if (inset === 0) {
        if (state.intent === "open" && !state.observedOpen) {
          return state;
        }

        return {
          target: 0,
          transition: "normal",
          intent: null,
          observedOpen: false,
          catchingUp: false,
          deadline: 0,
        };
      }

      if (state.target === inset) {
        return state.observedOpen ? state : { ...state, observedOpen: true };
      }

      if (
        state.intent === "open" &&
        now < state.deadline &&
        state.target > inset
      ) {
        return { ...state, observedOpen: true };
      }

      return {
        ...state,
        target: inset,
        transition: state.catchingUp ? "catch-up" : "normal",
        observedOpen: true,
      };
    }
    case "reset":
      return initialKeyboardMotion;
  }
}
