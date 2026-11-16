import { useCallback } from "react";
import { useLocation, useNavigate } from "react-router";

import type { TabId } from "~/components/home/bottom-navigation";
import { supportsVersion } from "~/lib/telegram/client";
import { useTelegram } from "~/providers/telegram-provider";

const TAB_PATHS: Partial<Record<TabId, string>> = {
    home: "/",
    tasks: "/tasks",
};

export function useBottomNavigation(): (id: TabId) => void {
    const navigate = useNavigate();
    const location = useLocation();
    const { haptics, webApp } = useTelegram();

    return useCallback(
        (id: TabId) => {
            haptics.selection();

            if (id === "workspaces") {
                if (supportsVersion("6.2", webApp)) {
                    webApp?.showPopup?.({
                        title: "Воркспейсы",
                        message: "Скоро будет доступно",
                    });
                }

                return;
            } else if (id == "finance") {
                if (supportsVersion("6.2", webApp)) {
                    webApp?.showPopup?.({
                        title: "Финансы",
                        message: "Скоро будет доступно",
                    });
                }

                return;
            }

            const targetPath = TAB_PATHS[id];

            if (targetPath !== undefined && location.pathname !== targetPath) {
                void navigate(targetPath);
            }
        },
        [haptics, location.pathname, navigate, webApp],
    );
}
