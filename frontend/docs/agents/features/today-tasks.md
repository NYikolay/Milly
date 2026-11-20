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
  карточки — «Свернуть» по центру с отступом `15px` снизу; раскрытие и
  сворачивание — `Collapsible` (`220ms`, `easeOut`, без анимации при
  `prefers-reduced-motion`); у каждой секции `pt-[15px]`, между секциями
  `8px`, между заголовком и карточкой `8px`. Карточка группы —
  `rounded-[28px] bg-app-card` с `px-[15px] py-[5px]`; заголовок
  `16px/600`, `leading-[19px]`, `app-text-secondary`.
- Строка задачи: `min-h-[86px]`, чекбокс `35px`; название `16px/1.3` не
  больше двух строк (`line-clamp-2 break-words`), у завершённой —
  `app-input-hint` и `line-through` (цвет из макета; контраст ниже
  WCAG AA — осознанное соответствие дизайну); мета `13px/1.4` (бейдж
  проекта `28px`, время и repeat `15px`), chevron `18px`.
- Карточка прогресса: `rounded-[28px]`, иконка `category_my_routines.svg`
  `35px`, шкала высотой `4px` с радиусом `4px` на `app-progress-track`
  (в тёмной теме `#2E2E30`), заполнение `app-accent` анимируется
  `width 300ms ease-out` и отключается при `prefers-reduced-motion`.
- Пустое состояние показывает «Задач на сегодня нету 😴» без карточки
  прогресса и с `QuickAddComposer` под заголовком (`emptyContent` слота
  `TodayTasksView`); микрофон открывает `VoiceRecorderSheet` в
  `app/routes/tasks.tsx`. FAB по-прежнему ведёт на `/`.
- Строки используют `taskKey` для `key`/`pendingTaskKey`, открываются по
  `taskPath` (виртуальные — на occurrence-маршрут); all-day показывает
  «Весь день», иконка `repeat.svg` — у серии или при `repeat !== null`.
  У незавершённой задачи с `priority === "urgent_important"` справа
  показывается `flag.svg` в `app-destructive` (красный); у P2–P4 флага в
  списке нет. Завершение оптимистично и после ответа заменяет виртуальную
  строку persisted-версией; инвалидируются `["tasks"]` и `["projects"]`.
  Подробности — в `docs/agents/features/task-scheduling.md`.
