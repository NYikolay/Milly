import { useEffect, useRef, useState } from "react";
import type { ReactElement, RefObject } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import checkIcon from "~/assets/icons/check.svg";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import { getRepeatPreset } from "~/lib/tasks/repeat";
import type { RepeatPeriod, TaskRepeat } from "~/lib/tasks/types";
import { getPopoverPosition } from "~/lib/ui/popover-position";
import type { PopoverPosition } from "~/lib/ui/popover-position";

interface RepeatMenuOption {
  key: string;
  label: string;
  period: RepeatPeriod | null;
}

const REPEAT_MENU_OPTIONS: RepeatMenuOption[] = [
  { key: "none", label: "Не повторяется", period: null },
  { key: "day", label: "Каждый день", period: "day" },
  { key: "week", label: "Каждую неделю", period: "week" },
  { key: "month", label: "Каждый месяц", period: "month" },
  { key: "year", label: "Каждый год", period: "year" },
];

const CUSTOM_OPTION_INDEX = REPEAT_MENU_OPTIONS.length;
const OPTION_COUNT = REPEAT_MENU_OPTIONS.length + 1;

const OPTION_CLASSES =
  "flex min-h-[53px] w-full items-center justify-between gap-[10px] text-left text-[16px] transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export interface RepeatMenuContentProps {
  repeat: TaskRepeat | null;
  onSelectPreset: (period: RepeatPeriod | null) => void;
  onCustom: () => void;
  onClose: () => void;
  optionRefs?: RefObject<Array<HTMLButtonElement | null>>;
  tabbableIndex?: number;
  onOptionFocus?: (index: number) => void;
}

export interface RepeatMenuProps extends RepeatMenuContentProps {
  open: boolean;
  anchorRef: RefObject<HTMLButtonElement | null>;
}

export interface RepeatMenuKeyEvent {
  key: string;
  preventDefault: () => void;
  stopPropagation: () => void;
}

function getActiveOptionIndex(repeat: TaskRepeat | null): number {
  const preset = getRepeatPreset(repeat);

  switch (preset) {
    case "none":
      return 0;
    case "day":
      return 1;
    case "week":
      return 2;
    case "month":
      return 3;
    case "year":
      return 4;
    case "custom":
      return CUSTOM_OPTION_INDEX;
  }
}

export function getNextRepeatMenuIndex(
  currentIndex: number,
  delta: number,
): number {
  if (currentIndex < 0) {
    return delta > 0 ? 0 : OPTION_COUNT - 1;
  }

  return (currentIndex + delta + OPTION_COUNT) % OPTION_COUNT;
}

export function handleRepeatMenuKeyDown(
  event: RepeatMenuKeyEvent,
  currentIndex: number,
  onClose: () => void,
): number | null {
  if (event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    onClose();
    return null;
  }

  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") {
    return null;
  }

  event.preventDefault();
  event.stopPropagation();

  return getNextRepeatMenuIndex(
    currentIndex,
    event.key === "ArrowDown" ? 1 : -1,
  );
}

function isOptionActive(
  optionPeriod: RepeatPeriod | null,
  preset: ReturnType<typeof getRepeatPreset>,
): boolean {
  return optionPeriod === null ? preset === "none" : preset === optionPeriod;
}

export function RepeatMenuContent({
  repeat,
  onSelectPreset,
  onCustom,
  onClose,
  optionRefs,
  tabbableIndex,
  onOptionFocus,
}: RepeatMenuContentProps): ReactElement {
  const preset = getRepeatPreset(repeat);
  const focusIndex = tabbableIndex ?? getActiveOptionIndex(repeat);

  function handlePreset(period: RepeatPeriod | null) {
    onSelectPreset(period);
    onClose();
  }

  function handleCustom() {
    onCustom();
    onClose();
  }

  return (
    <div aria-label="Повтор задачи" className="w-full" role="listbox">
      {REPEAT_MENU_OPTIONS.map((option, index) => {
        const isActive = isOptionActive(option.period, preset);

        return (
          <button
            aria-selected={isActive}
            className={cn(
              OPTION_CLASSES,
              "border-b border-app-stroke text-app-text",
            )}
            key={option.key}
            onClick={() => handlePreset(option.period)}
            onFocus={() => onOptionFocus?.(index)}
            ref={(element) => {
              if (optionRefs) {
                optionRefs.current[index] = element;
              }
            }}
            role="option"
            tabIndex={index === focusIndex ? 0 : -1}
            type="button"
          >
            <span className="truncate">{option.label}</span>
            {isActive ? (
              <AssetIcon
                className="size-6 shrink-0 text-app-accent"
                src={checkIcon}
              />
            ) : (
              <span aria-hidden="true" className="size-6 shrink-0" />
            )}
          </button>
        );
      })}
      <button
        aria-selected={preset === "custom"}
        className={cn(OPTION_CLASSES, "text-app-accent")}
        onClick={handleCustom}
        onFocus={() => onOptionFocus?.(CUSTOM_OPTION_INDEX)}
        ref={(element) => {
          if (optionRefs) {
            optionRefs.current[CUSTOM_OPTION_INDEX] = element;
          }
        }}
        role="option"
        tabIndex={CUSTOM_OPTION_INDEX === focusIndex ? 0 : -1}
        type="button"
      >
        <span className="truncate">Настроить...</span>
        {preset === "custom" ? (
          <AssetIcon
            className="size-6 shrink-0 text-app-accent"
            src={checkIcon}
          />
        ) : (
          <span aria-hidden="true" className="size-6 shrink-0" />
        )}
      </button>
    </div>
  );
}

export function RepeatMenu(props: RepeatMenuProps): ReactElement {
  const { anchorRef, open } = props;
  const initialIndex = getActiveOptionIndex(props.repeat);
  const [mounted, setMounted] = useState(false);
  const [position, setPosition] = useState<PopoverPosition | null>(null);
  const [focusedIndex, setFocusedIndex] = useState(initialIndex);
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const listRef = useRef<HTMLDivElement>(null);
  const previouslyFocusedRef = useRef<HTMLElement | null>(null);
  const focusedIndexRef = useRef(initialIndex);
  const onCloseRef = useRef(props.onClose);
  const shouldReduceMotion = useReducedMotion();

  function setFocus(index: number) {
    focusedIndexRef.current = index;
    setFocusedIndex(index);
  }

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    onCloseRef.current = props.onClose;
  }, [props.onClose]);

  useEffect(() => {
    if (!open) {
      return;
    }

    const anchor = anchorRef.current;

    if (!anchor) {
      return;
    }

    const rect = anchor.getBoundingClientRect();

    setPosition(
      getPopoverPosition(
        {
          top: rect.top,
          bottom: rect.bottom,
          left: rect.left,
          width: rect.width,
        },
        { width: window.innerWidth, height: window.innerHeight },
        { width: rect.width, estimatedHeight: 348, minHeight: 53 },
      ),
    );

    const activeIndex = getActiveOptionIndex(props.repeat);
    focusedIndexRef.current = activeIndex;
    setFocusedIndex(activeIndex);

    if (previouslyFocusedRef.current === null) {
      previouslyFocusedRef.current =
        document.activeElement instanceof HTMLElement
          ? document.activeElement
          : null;
    }

    function handlePointerDown(event: PointerEvent) {
      const target = event.target;

      if (!(target instanceof Node)) {
        return;
      }

      if (
        anchorRef.current?.contains(target) ||
        listRef.current?.contains(target)
      ) {
        return;
      }

      onCloseRef.current();
    }

    function handleScroll(event: Event) {
      const target = event.target;

      if (target instanceof Node && listRef.current?.contains(target)) {
        return;
      }

      onCloseRef.current();
    }

    function handleResize() {
      onCloseRef.current();
    }

    document.addEventListener("pointerdown", handlePointerDown);
    window.addEventListener("scroll", handleScroll, true);
    window.addEventListener("resize", handleResize);

    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      window.removeEventListener("scroll", handleScroll, true);
      window.removeEventListener("resize", handleResize);
    };
  }, [anchorRef, open, props.repeat]);

  useEffect(() => {
    if (!open || !position) {
      return;
    }

    const frame = requestAnimationFrame(() => {
      optionRefs.current[focusedIndexRef.current]?.focus({
        preventScroll: true,
      });
    });

    return () => cancelAnimationFrame(frame);
  }, [open, position]);

  useEffect(() => {
    if (!open) {
      setPosition(null);

      const previouslyFocused = previouslyFocusedRef.current;
      previouslyFocusedRef.current = null;

      if (previouslyFocused && document.contains(previouslyFocused)) {
        previouslyFocused.focus({ preventScroll: true });
      }
    }
  }, [open]);

  useEffect(() => {
    if (!open) {
      return;
    }

    function handleDocumentKeyDown(event: KeyboardEvent) {
      const nextIndex = handleRepeatMenuKeyDown(
        event,
        optionRefs.current.findIndex(
          (element) => element === document.activeElement,
        ),
        onCloseRef.current,
      );

      if (nextIndex === null) {
        return;
      }

      setFocus(nextIndex);
      optionRefs.current[nextIndex]?.focus({ preventScroll: true });
    }

    document.addEventListener("keydown", handleDocumentKeyDown, true);

    return () =>
      document.removeEventListener("keydown", handleDocumentKeyDown, true);
  }, [open]);

  if (!mounted) {
    return <></>;
  }

  return createPortal(
    <AnimatePresence>
      {open && position ? (
        <motion.div
          ref={listRef}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          className="fixed z-[60] overflow-y-auto overscroll-contain rounded-[28px] border border-app-stroke bg-app-card p-[15px]"
          exit={{
            opacity: 0,
            scale: shouldReduceMotion ? 1 : 0.96,
            y: shouldReduceMotion
              ? 0
              : position.placement === "above"
                ? 4
                : -4,
          }}
          initial={{
            opacity: 0,
            scale: shouldReduceMotion ? 1 : 0.96,
            y: shouldReduceMotion
              ? 0
              : position.placement === "above"
                ? 4
                : -4,
          }}
          style={{
            top: position.top,
            left: position.left,
            width: position.width,
            maxHeight: position.maxHeight,
            transformOrigin:
              position.placement === "above" ? "bottom" : "top",
            boxShadow: "0 12px 40px rgba(0, 0, 0, 0.25)",
          }}
          transition={{
            duration: shouldReduceMotion ? 0 : 0.16,
            ease: "easeOut",
          }}
        >
          <RepeatMenuContent
            onClose={props.onClose}
            onCustom={props.onCustom}
            onOptionFocus={setFocus}
            onSelectPreset={props.onSelectPreset}
            optionRefs={optionRefs}
            repeat={props.repeat}
            tabbableIndex={focusedIndex}
          />
        </motion.div>
      ) : null}
    </AnimatePresence>,
    document.body,
  );
}
