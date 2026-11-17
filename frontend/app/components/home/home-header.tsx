import logoIcon from "~/assets/icons/Logo.svg";
import settingsIcon from "~/assets/icons/settings.svg";

import { AssetIcon } from "~/components/ui/asset-icon";

export interface HomeHeaderProps {
  greeting: string;
  photoUrl?: string | null;
  onSettings?: () => void;
}

export function HomeHeader({
  greeting,
  photoUrl,
  onSettings,
}: HomeHeaderProps) {
  return (
    <header className="flex items-center justify-between gap-[5px] py-[15px]">
      <div className="flex min-w-0 items-center gap-[15px]">
        {photoUrl ? (
          <img
            alt=""
            className="size-[45px] shrink-0 rounded-full border border-app-accent-soft object-cover"
            src={photoUrl}
          />
        ) : (
          <span className="flex size-[45px] shrink-0 items-center justify-center rounded-full border border-app-accent-soft bg-app-card">
            <img alt="" className="size-[24px]" src={logoIcon} />
          </span>
        )}
        <h1 className="min-w-0 break-words text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
          {greeting}
        </h1>
      </div>
      <button
        aria-label="Настройки"
        className="flex size-[45px] shrink-0 items-center justify-center rounded-full border border-app-stroke bg-app-card text-app-text transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
        onClick={onSettings}
        type="button"
      >
        <AssetIcon className="size-[24px]" src={settingsIcon} />
      </button>
    </header>
  );
}
