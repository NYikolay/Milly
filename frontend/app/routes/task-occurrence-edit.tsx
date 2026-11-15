import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import { parseOccurrenceTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-occurrence-edit";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Редактирование задачи — Milly" },
    { name: "description", content: "Редактирование задачи в Milly" },
  ];
}

export default function TaskOccurrenceEdit() {
  const { seriesId, occurrenceOn } = useParams<{
    seriesId: string;
    occurrenceOn: string;
  }>();

  return (
    <TaskDetailScreen
      mode="edit"
      target={parseOccurrenceTarget(seriesId, occurrenceOn)}
    />
  );
}
