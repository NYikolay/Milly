import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import type { Route } from "./+types/task-edit";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Редактирование задачи — Milly" },
    { name: "description", content: "Редактирование задачи в Milly" },
  ];
}

export default function TaskEdit() {
  const { id } = useParams<{ id: string }>();
  const parsedId = Number(id);
  const isValidId = Number.isSafeInteger(parsedId) && parsedId > 0;

  return (
    <TaskDetailScreen
      isValidId={isValidId}
      mode="edit"
      taskId={isValidId ? parsedId : 0}
    />
  );
}
