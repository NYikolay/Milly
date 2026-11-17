import financeIcon from "~/assets/icons/finance.svg";
import homeIcon from "~/assets/icons/home.svg";
import laptopIcon from "~/assets/icons/laptop.svg";
import tasksIcon from "~/assets/icons/tasks.svg";

import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import type { TabId } from "./bottom-navigation-tabs";

export type { TabId } from "./bottom-navigation-tabs";

const TABS = [
  {
    id: "home",
    label: "Главная",
    iconSrc: homeIcon,
    iconClassName: "size-6",
    widthClassName: "w-[54px]",
  },
  {
    id: "tasks",
    label: "Задачи",
    iconSrc: tasksIcon,
    iconClassName: "size-6",
    widthClassName: "w-[54px]",
  },
  {
    id: "finance",
    label: "Финансы",
    iconSrc: financeIcon,
    iconClassName: "size-6",
    widthClassName: "w-[54px]",
  },
  {
    id: "workspaces",
    label: "Доступ",
    iconSrc: laptopIcon,
    iconClassName: "size-6",
    widthClassName: "w-[54px]",
  },
] as const;

interface BottomNavigationProps {
  active?: TabId;
  className?: string;
  onSelect?: (id: TabId) => void;
}

export function BottomNavigation({
  active = "home",
  className,
  onSelect,
}: BottomNavigationProps) {
  return (
    <nav
      aria-label="Основная навигация"
      className={cn(
        "nav-capsule flex h-[65px] items-center justify-around rounded-[28px] px-6 py-1 max-[359px]:px-4",
        className,
      )}
    >
      {TABS.map(({ id, label, iconSrc, iconClassName, widthClassName }) => {
        const isActive = id === active;

        return (
          <button
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "flex shrink-0 flex-col items-center justify-between text-xs font-normal leading-[1.4] tracking-normal transition-colors active:opacity-70",
              widthClassName,
              isActive ? "text-app-tab-accent" : "text-app-tab-inactive",
            )}
            key={id}
            onClick={() => onSelect?.(id)}
            type="button"
          >
            <AssetIcon className={iconClassName} src={iconSrc} />
            <span className="whitespace-nowrap">{label}</span>
          </button>
        );
      })}
    </nav>
  );
}
