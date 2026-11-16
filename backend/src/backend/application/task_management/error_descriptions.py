"""Client-facing Russian descriptions for lazy recurring-task errors."""

from __future__ import annotations

ALL_DAY_WITH_TIME_DESCRIPTION = "Для задачи на весь день нельзя указывать время."
TIMED_WITHOUT_TIME_DESCRIPTION = "Укажите время задачи или отметьте её как задачу на весь день."
RECURRING_WITH_DEADLINE_DESCRIPTION = "У повторяющихся задач не может быть дедлайна."
DEADLINE_BEFORE_DUE_DESCRIPTION = "Дедлайн не может быть раньше срока задачи."
EDIT_SCOPE_REQUIRED_DESCRIPTION = "Укажите область изменения повторяющейся задачи."
RECURRENCE_ALL_ONLY_DESCRIPTION = "Повторение задачи меняется для всех задач серии."
PROJECT_ALL_ONLY_DESCRIPTION = "Проект задачи меняется для всех задач серии."
TIMEZONE_ALL_ONLY_DESCRIPTION = "Часовой пояс задачи меняется для всех задач серии."
RECURRENCE_LOCKED_DESCRIPTION = "Эту задачу нельзя снова сделать повторяющейся."
DELETION_SCOPE_REQUIRED_DESCRIPTION = "Укажите область удаления повторяющейся задачи."
GRID_ERROR_DESCRIPTION = "Эту дату нельзя использовать для усечения серии."
OCCURRENCE_NOT_FOUND_DESCRIPTION = "Экземпляр повторяющейся задачи не найден."
