export interface ProjectMenuPosition {
  top: number;
  left: number;
}

export function getProjectMenuPosition(
  trigger: DOMRect,
  viewport: { width: number; height: number },
  menu: { width: number; height: number },
  margin = 16,
): ProjectMenuPosition {
  const preferredTop = trigger.bottom + 4;
  const top =
    preferredTop + menu.height <= viewport.height - margin
      ? preferredTop
      : Math.max(margin, trigger.top - menu.height - 4);
  const preferredLeft = trigger.right - menu.width;
  const left = Math.min(
    Math.max(margin, preferredLeft),
    Math.max(margin, viewport.width - menu.width - margin),
  );

  return { top, left };
}
