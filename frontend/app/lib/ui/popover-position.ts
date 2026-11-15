export interface PopoverAnchorRect {
  top: number;
  bottom: number;
  left: number;
  width: number;
}

export interface PopoverViewport {
  width: number;
  height: number;
}

export interface PopoverPositionOptions {
  width: number;
  estimatedHeight: number;
  minHeight?: number;
  gutter?: number;
  gap?: number;
}

export interface PopoverPosition {
  top: number;
  left: number;
  width: number;
  maxHeight: number;
  placement: "above" | "below";
}

export function getPopoverPosition(
  anchor: PopoverAnchorRect,
  viewport: PopoverViewport,
  options: PopoverPositionOptions,
): PopoverPosition {
  const gutter = options.gutter ?? 15;
  const gap = options.gap ?? 8;
  const width = Math.max(
    0,
    Math.min(options.width, viewport.width - gutter * 2),
  );
  const left = Math.max(
    gutter,
    Math.min(anchor.left, viewport.width - width - gutter),
  );
  const spaceBelow = viewport.height - anchor.bottom - gutter;
  const spaceAbove = anchor.top - gutter;
  const placeAbove =
    spaceBelow < options.estimatedHeight && spaceAbove > spaceBelow;
  const top = placeAbove
    ? Math.max(gutter, anchor.top - options.estimatedHeight - gap)
    : anchor.bottom + gap;
  const available = placeAbove
    ? spaceAbove - gap
    : viewport.height - top - gutter;

  return {
    top,
    left,
    width,
    maxHeight: Math.max(options.minHeight ?? 0, available),
    placement: placeAbove ? "above" : "below",
  };
}
