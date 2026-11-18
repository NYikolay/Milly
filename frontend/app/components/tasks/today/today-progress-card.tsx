import categoryMyRoutinesIcon from "~/assets/icons/category_my_routines.svg?url";

import {
  getTodayProgressCopy,
  normalizeCompleted,
} from "~/lib/tasks/today-tasks";

export interface TodayProgressCardProps {
  total: number;
  completed: number;
}

export function TodayProgressCard({
  total,
  completed,
}: TodayProgressCardProps) {
  const normalized = normalizeCompleted(total, completed);
  const progressWidth = total === 0 ? "0%" : `${(normalized / total) * 100}%`;
  const { title, description } = getTodayProgressCopy(total, completed);

  return (
    <div className="flex w-full flex-col gap-[10px] rounded-[28px] bg-app-card p-[15px]">
      <div className="flex items-start">
        <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
          <p className="text-[17px] font-semibold leading-[1.4] text-app-text">
            {title}
          </p>
          <p className="text-[13px] leading-[1.4] text-app-text-secondary">
            {description}
          </p>
        </div>
        <img
          alt=""
          className="size-[35px] shrink-0"
          src={categoryMyRoutinesIcon}
        />
      </div>
      <span
        aria-label="Прогресс дня"
        aria-valuemax={Math.max(total, 1)}
        aria-valuemin={0}
        aria-valuenow={normalized}
        className="block h-[5px] w-full overflow-hidden rounded-[4px] bg-app-progress-track"
        role="progressbar"
      >
        <span
          className="block h-full rounded-[4px] bg-app-accent transition-[width] duration-300 ease-out motion-reduce:transition-none"
          style={{ width: progressWidth }}
        />
      </span>
    </div>
  );
}
