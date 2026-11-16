import { useParams } from "react-router";

import { parseOccurrenceTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-occurrence-reminders";
import { TaskRemindersScreen } from "./task-reminders";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Напоминания — Milly" },
    { name: "description", content: "Автоматические напоминания задачи в Milly" },
  ];
}

export default function TaskOccurrenceReminders() {
  const { seriesId, occurrenceOn } = useParams<{
    seriesId: string;
    occurrenceOn: string;
  }>();

  return (
    <TaskRemindersScreen
      target={parseOccurrenceTarget(seriesId, occurrenceOn)}
    />
  );
}
