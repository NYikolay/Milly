import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import { parseTaskIdTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-edit";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Редактирование задачи — Milly" },
    { name: "description", content: "Редактирование задачи в Milly" },
  ];
}

export default function TaskEdit() {
  const { id } = useParams<{ id: string }>();

  return (
    <TaskDetailScreen
      mode="edit"
      target={parseTaskIdTarget(id)}
    />
  );
}
