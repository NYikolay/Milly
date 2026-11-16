import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { ProjectCreateView } from "~/components/tasks/projects/project-create-view";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useCreateProject } from "~/hooks/use-create-project";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { useTelegramBackButton } from "~/hooks/use-telegram-back-button";
import { useTextEntryFocus } from "~/hooks/use-text-entry-focus";
import {
  getColorPickerState,
  pickInitialColorId,
} from "~/lib/colors/color-picker";
import { colorsQueryOptions } from "~/lib/colors/colors-query";
import type { ColorResponse } from "~/lib/colors/types";
import { shouldGoBack } from "~/lib/errors/navigation";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import {
  buildProjectCreateInput,
  describeProjectCreateError,
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";
import { DEFAULT_PROJECT_ICON_KEY } from "~/lib/projects/project-icons";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-project-create";

const EMPTY_COLORS: readonly ColorResponse[] = [];

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Создание проекта — Milly" },
    { name: "description", content: "Создание проекта в Milly" },
  ];
}

export default function TaskProjectCreate() {
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const textEntryFocus = useTextEntryFocus();
  const paletteQuery = useQuery(colorsQueryOptions);
  const colors = paletteQuery.data ?? EMPTY_COLORS;
  const colorState = getColorPickerState({
    isPending: paletteQuery.isPending,
    isError: paletteQuery.isError,
    hasData: paletteQuery.data !== undefined,
    count: colors.length,
  });
  const [selectedColorId, setSelectedColorId] = useState<number | null>(null);
  const [selectedIconKey, setSelectedIconKey] = useState(
    DEFAULT_PROJECT_ICON_KEY,
  );
  const [serverNameError, setServerNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const effectiveColorId = pickInitialColorId(colors, selectedColorId);
  const isMountedRef = useRef(true);
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: { name: "", description: "" },
    mode: "onChange",
    resolver: projectCreateResolver,
  });
  const mutation = useCreateProject({
    onCreated: () => {
      if (!isMountedRef.current) return;
      void navigate("/tasks/projects", { replace: true });
    },
    onError: (error) => {
      if (!isMountedRef.current) return;

      const result = describeProjectCreateError(error);

      if (result.field === "name") {
        setServerNameError(result.message);
        return;
      }

      setFormError(result.message);
    },
  });
  useTelegramBackButton(handleBack);

  useEffect(() => {
    isMountedRef.current = true;

    return () => {
      isMountedRef.current = false;
    };
  }, []);

  function handleBack() {
    haptics.selection();

    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }

    void navigate("/tasks/projects");
  }

  function handleSelectColor(colorId: number) {
    haptics.selection();
    setSelectedColorId(colorId);
  }

  function handleSelectIcon(iconKey: string) {
    haptics.selection();
    setSelectedIconKey(iconKey);
  }

  function handleNameChange() {
    setServerNameError(null);
    setFormError(null);
  }

  function handleDescriptionChange() {
    setFormError(null);
  }

  function handleSubmit(values: ProjectCreateFormValues) {
    if (mutation.isPending) return;
    if (colorState !== "ready" || effectiveColorId === null) return;

    setServerNameError(null);
    setFormError(null);
    mutation.mutate(
      buildProjectCreateInput(values, effectiveColorId, selectedIconKey),
    );
  }

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        onBlur={textEntryFocus.onBlur}
        onFocus={textEntryFocus.onFocus}
        style={{ paddingBottom: CONTENT_BOTTOM_PADDING }}
      >
        <ProjectCreateView
          colorState={colorState}
          colors={colors}
          form={form}
          formError={formError}
          isPending={mutation.isPending}
          onDescriptionChange={handleDescriptionChange}
          onNameChange={handleNameChange}
          onRetryPalette={() => void paletteQuery.refetch()}
          onSelectColor={handleSelectColor}
          onSelectIcon={handleSelectIcon}
          onSelectSegment={onSelectSegment}
          onSubmit={form.handleSubmit(handleSubmit)}
          selectedColorId={effectiveColorId}
          selectedIconKey={selectedIconKey}
          serverNameError={serverNameError}
        />
      </div>
      <BottomNavigationDock
        active="tasks"
        hidden={textEntryFocus.isTextEntryFocused}
        onSelect={onSelectTab}
      />
    </main>
  );
}
