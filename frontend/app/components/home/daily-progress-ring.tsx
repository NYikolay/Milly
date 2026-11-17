import logoIcon from "~/assets/icons/Logo.svg";
import { cn } from "~/lib/cn";
import { normalizeCompleted } from "~/lib/tasks/today-tasks";

const RING_SIZE = 40;
const STROKE_WIDTH = 2.5;
const RADIUS = (RING_SIZE - STROKE_WIDTH) / 2;
const CENTER = RING_SIZE / 2;
const EMPTY_DOT_FRACTION = 0.025;

export interface DailyProgressRingProps {
  completed: number;
  total: number;
  showProgress?: boolean;
  className?: string;
}

function describeArc(fraction: number): string {
  const startAngle = 360 - fraction * 360;
  const startRadians = (startAngle * Math.PI) / 180;
  const startX = CENTER + RADIUS * Math.sin(startRadians);
  const startY = CENTER - RADIUS * Math.cos(startRadians);
  const largeArc = fraction > 0.5 ? 1 : 0;

  return `M ${startX} ${startY} A ${RADIUS} ${RADIUS} 0 ${largeArc} 1 ${CENTER} ${CENTER - RADIUS}`;
}

export function DailyProgressRing({
  completed,
  total,
  showProgress = true,
  className,
}: DailyProgressRingProps) {
  const safeTotal = Math.max(total, 0);
  const normalizedCompleted = normalizeCompleted(safeTotal, completed);
  const fraction = safeTotal === 0 ? 0 : normalizedCompleted / safeTotal;
  const isFull = safeTotal > 0 && fraction >= 1;
  const showAccent = showProgress && (safeTotal === 0 || fraction > 0);
  const arcFraction = safeTotal === 0 ? EMPTY_DOT_FRACTION : fraction;

  return (
    <span
      aria-hidden={showProgress ? undefined : "true"}
      aria-label={showProgress ? "Прогресс дня" : undefined}
      aria-valuemax={showProgress ? Math.max(safeTotal, 1) : undefined}
      aria-valuemin={showProgress ? 0 : undefined}
      aria-valuenow={showProgress ? normalizedCompleted : undefined}
      className={cn("relative block size-[40px] shrink-0", className)}
      role={showProgress ? "progressbar" : undefined}
    >
      <svg
        aria-hidden="true"
        className="block size-full"
        viewBox={`0 0 ${RING_SIZE} ${RING_SIZE}`}
      >
        <circle
          className="stroke-app-stroke"
          cx={CENTER}
          cy={CENTER}
          fill="none"
          r={RADIUS}
          strokeWidth={STROKE_WIDTH}
        />
        {showProgress && isFull ? (
          <circle
            className="stroke-app-accent"
            cx={CENTER}
            cy={CENTER}
            fill="none"
            r={RADIUS}
            strokeLinecap="round"
            strokeWidth={STROKE_WIDTH}
          />
        ) : null}
        {showProgress && !isFull && showAccent ? (
          <path
            className="stroke-app-accent"
            d={describeArc(arcFraction)}
            fill="none"
            strokeLinecap="round"
            strokeWidth={STROKE_WIDTH}
          />
        ) : null}
      </svg>
      <img
        alt=""
        className="absolute left-1/2 top-1/2 size-[18px] -translate-x-1/2 -translate-y-1/2"
        src={logoIcon}
      />
    </span>
  );
}
