import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { useNavigate, useParams } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import type { TaskSegmentId } from "~/components/tasks/task-segments";
import { ProjectCreateSkeleton } from "~/components/tasks/projects/project-create-skeleton";
import { ProjectCreateView } from "~/components/tasks/projects/project-create-view";
import { ProjectEditError } from "~/components/tasks/projects/project-edit-error";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { useTelegramBackButton } from "~/hooks/use-telegram-back-button";
import { useTextEntryFocus } from "~/hooks/use-text-entry-focus";
import { useUpdateProject } from "~/hooks/use-update-project";
import { ApiError } from "~/lib/api/errors";
import {
  getColorPickerState,
  pickInitialColorId,
} from "~/lib/colors/color-picker";
import { colorsQueryOptions } from "~/lib/colors/colors-query";
import type { ColorResponse } from "~/lib/colors/types";
import { shouldGoBack } from "~/lib/errors/navigation";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import {
  projectCreateResolver,
  type ProjectCreateFormValues,
} from "~/lib/projects/project-create";
import { DEFAULT_PROJECT_ICON_KEY } from "~/lib/projects/project-icons";
import {
  PROJECT_OVERVIEW_QUERY_KEY,
  PROJECTS_QUERY_KEY,
  projectDetailQueryOptions,
} from "~/lib/projects/projects-query";
import {
  buildProjectUpdateInput,
  describeProjectUpdateError,
} from "~/lib/projects/project-update";
import type { ProjectResponse } from "~/lib/projects/types";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-project-edit";

const EMPTY_COLORS: readonly ColorResponse[] = [];

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Редактирование проекта — Milly" },
    { name: "description", content: "Редактирование проекта в Milly" },
  ];
}

export default function TaskProjectEdit() {
  const { id } = useParams<{ id: string }>();
  const parsedId = Number(id);
  const isValidId = Number.isSafeInteger(parsedId) && parsedId > 0;
  const projectId = isValidId ? parsedId : 0;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const textEntryFocus = useTextEntryFocus();
  const { haptics } = useTelegram();
  const cachedProject = isValidId
    ? queryClient
        .getQueryData<ProjectResponse[]>(PROJECT_OVERVIEW_QUERY_KEY)
        ?.find((project) => project.id === projectId) ??
      queryClient
        .getQueryData<ProjectResponse[]>(PROJECTS_QUERY_KEY)
        ?.find((project) => project.id === projectId)
    : undefined;
  const query = useQuery({
    ...projectDetailQueryOptions(projectId),
    enabled: isValidId,
    initialData: cachedProject,
  });
  useTelegramBackButton(handleBack);

  function handleBack() {
    haptics.selection();

    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }

    void navigate("/tasks/projects");
  }

  const isNotFound =
    query.isError &&
    query.error instanceof ApiError &&
    query.error.status === 404;

  let content: ReactNode;

  if (!isValidId || isNotFound) {
    content = <ProjectEditError kind="not-found" onBack={handleBack} />;
  } else if (query.isPending) {
    content = <ProjectCreateSkeleton mode="edit" />;
  } else if (query.data === undefined) {
    content = (
      <ProjectEditError
        kind="load-error"
        onBack={handleBack}
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    content = (
      <TaskProjectEditContent
        onSelectSegment={onSelectSegment}
        project={query.data}
        projectId={projectId}
      />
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
        {content}
      </div>
      <BottomNavigationDock
        active="tasks"
        hidden={textEntryFocus.isTextEntryFocused}
        onSelect={onSelectTab}
      />
    </main>
  );
}

interface TaskProjectEditContentProps {
  project: ProjectResponse;
  projectId: number;
  onSelectSegment: (id: TaskSegmentId) => void;
}

function TaskProjectEditContent({
  project,
  projectId,
  onSelectSegment,
}: TaskProjectEditContentProps) {
  const navigate = useNavigate();
  const { haptics } = useTelegram();
  const paletteQuery = useQuery(colorsQueryOptions);
  const colors = paletteQuery.data ?? EMPTY_COLORS;
  const colorState = getColorPickerState({
    isPending: paletteQuery.isPending,
    isError: paletteQuery.isError,
    hasData: paletteQuery.data !== undefined,
    count: colors.length,
  });
  const [selectedColorId, setSelectedColorId] = useState(project.color.id);
  const [selectedIconKey, setSelectedIconKey] = useState(
    project.icon ?? DEFAULT_PROJECT_ICON_KEY,
  );
  const [serverNameError, setServerNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const effectiveColorId = pickInitialColorId(colors, selectedColorId);
  const isMountedRef = useRef(true);
  const form = useForm<ProjectCreateFormValues>({
    defaultValues: {
      name: project.name,
      description: project.description ?? "",
    },
    mode: "onChange",
    resolver: projectCreateResolver,
  });
  const mutation = useUpdateProject({
    projectId,
    onUpdated: () => {
      if (!isMountedRef.current) return;

      if (shouldGoBack(window.history.state)) {
        void navigate(-1);
        return;
      }

      void navigate("/tasks/projects", { replace: true });
    },
    onError: (error) => {
      if (!isMountedRef.current) return;

      const result = describeProjectUpdateError(error);

      if (result.field === "name") {
        setServerNameError(result.message);
        return;
      }

      setFormError(result.message);
    },
  });

  useEffect(() => {
    isMountedRef.current = true;

    return () => {
      isMountedRef.current = false;
    };
  }, []);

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
      buildProjectUpdateInput(values, effectiveColorId, selectedIconKey),
    );
  }

  return (
    <ProjectCreateView
      colorState={colorState}
      colors={colors}
      form={form}
      formError={formError}
      isPending={mutation.isPending}
      mode="edit"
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
  );
}
