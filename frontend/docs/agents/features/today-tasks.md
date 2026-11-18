# Экран «Задачи на сегодня» (`/tasks`)

- `/tasks` использует `GET /tasks?date=<today>&status=all&limit=100`,
  `GET /tasks/today/progress`, `POST /tasks/{id}/complete`,
  `POST /tasks/{id}/uncomplete`; виртуальные экземпляры завершаются через
  `POST /task-series/{id}/occurrences/{on}/complete`. Данные загружаются
  React Query после `AuthGate`, не в loader. Нижние вкладки
  «Главная»/«Задачи» навигируют на `/` и `/tasks`. Кнопка добавления
  задачи закреплена над нижней навигацией справа (fixed, как navbar) и
  ведёт на `/` к быстрому созданию; блоков «Голосом»/«Интерактивно» на
  `/tasks` больше нет.
- Группы «В планах»/«Выполнено» показывают
  `PLANNED_PREVIEW_LIMIT`/`COMPLETED_PREVIEW_LIMIT` (4) задач; при большем
  числе справа от заголовка — «Посмотреть все (N)», после раскрытия внизу
  карточки — «Свернуть» с отступом `15px` сверху; раскрытие/сворачивание —
  `Collapsible` (`220ms`, `easeOut`, без анимации при
  `prefers-reduced-motion`); между группами — `gap-[15px]`, отступ от
  прогресса до первой группы — `pt-4`.
- Строки используют `taskKey` для `key`/`pendingTaskKey`, открываются по
  `taskPath` (виртуальные — на occurrence-маршрут); all-day показывает
  «Весь день», иконка `repeat.svg` — у серии или при `repeat !== null`.
  У незавершённой задачи с `priority === "urgent_important"` справа
  показывается `flag.svg` в `app-destructive` (красный); у P2–P4 флага в
  списке нет. Завершение оптимистично и после ответа заменяет виртуальную
  строку persisted-версией; инвалидируются `["tasks"]` и `["projects"]`.
  Подробности — в `docs/agents/features/task-scheduling.md`.
