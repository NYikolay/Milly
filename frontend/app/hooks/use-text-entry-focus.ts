import { useState } from "react";
import type { FocusEvent } from "react";

export interface TextEntryFocus {
  isTextEntryFocused: boolean;
  onFocus: (event: FocusEvent<HTMLElement>) => void;
  onBlur: (event: FocusEvent<HTMLElement>) => void;
}

function isTextEntry(target: EventTarget | null): boolean {
  return (
    (typeof HTMLInputElement !== "undefined" &&
      target instanceof HTMLInputElement) ||
    (typeof HTMLTextAreaElement !== "undefined" &&
      target instanceof HTMLTextAreaElement)
  );
}

export function useTextEntryFocus(): TextEntryFocus {
  const [isTextEntryFocused, setIsTextEntryFocused] = useState(false);

  function handleFocus(event: FocusEvent<HTMLElement>): void {
    if (isTextEntry(event.target)) {
      setIsTextEntryFocused(true);
    }
  }

  function handleBlur(event: FocusEvent<HTMLElement>): void {
    if (!isTextEntry(event.target) || isTextEntry(event.relatedTarget)) {
      return;
    }

    setIsTextEntryFocused(false);
  }

  return {
    isTextEntryFocused,
    onFocus: handleFocus,
    onBlur: handleBlur,
  };
}
