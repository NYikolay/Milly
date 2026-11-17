import { Link } from "react-router";

import chevronRightIcon from "~/assets/icons/chevron-right.svg";

import { AssetIcon } from "~/components/ui/asset-icon";
import { Skeleton } from "~/components/ui/skeleton";
import { normalizeCompleted } from "~/lib/tasks/today-tasks";

import { DailyProgressRing } from "./daily-progress-ring";

export type DailyProgressCardStatus = "ready" | "loading" | "error";

export interface DailyProgressCardProps {
  completed: number;
  total: number;
  status?: DailyProgressCardStatus;
  onOpen?: () => void;
}

export function DailyProgressCard({
  completed,
  total,
  status = "ready",
  onOpen,
}: DailyProgressCardProps) {
  const safeTotal = Math.max(total, 0);
  const normalizedCompleted = normalizeCompleted(safeTotal, completed);
  const title = safeTotal === 0 ? "Чем займёмся?" : "Всё идёт по плану!";
  const description =
    safeTotal === 0
      ? "Создайте первую задачу на сегодня"
      : `${normalizedCompleted} из ${safeTotal} задач на сегодня выполнено`;

  return (
    <Link
      aria-busy={status === "loading" || undefined}
      className="flex min-h-[72px] w-full items-center gap-[10px] rounded-[28px] bg-app-card p-[15px] text-left active:opacity-70"
      onClick={onOpen}
      to="/tasks"
    >
      <DailyProgressRing
        completed={normalizedCompleted}
        showProgress={status === "ready"}
        total={safeTotal}
      />
      <span className="min-w-0 flex flex-1 flex-col gap-[5px]">
        {status === "loading" ? (
          <>
            <span className="sr-only">Загружаем прогресс</span>
            <Skeleton className="h-[19px] w-1/2 rounded-[8px]" />
            <Skeleton className="h-[18px] w-2/3 rounded-[6px]" />
          </>
        ) : status === "error" ? (
          <>
            <span className="text-[16px] font-semibold leading-[19px] text-app-text">
              Не удалось загрузить прогресс
            </span>
            <span className="text-[13px] leading-[1.4] text-app-text-secondary">
              Откройте задачи и повторите попытку
            </span>
          </>
        ) : (
          <>
            <span className="text-[16px] font-semibold leading-[19px] text-app-text">
              {title}
            </span>
            <span className="text-[13px] leading-[1.4] text-app-text-secondary">
              {description}
            </span>
          </>
        )}
      </span>
      <AssetIcon
        className="size-[18px] shrink-0 text-app-text-secondary"
        src={chevronRightIcon}
      />
    </Link>
  );
}
