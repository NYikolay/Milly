# Структура проекта

```text
app/
  components/
    auth/                     # AuthGate и AuthScreen (loading/error/no-init-data)
    errors/                   # ErrorScreen, AppErrorPage, AppErrorBoundary
    home/                     # секции главного экрана
    layout/
      app-shell.tsx           # каркас с safe-area и max-w-md
      route-skeleton.tsx      # скелетон экрана по текущему маршруту
      swipe-back-layer.tsx    # pointer-жест от левого края, motion values,
                              #   навигация
      swipe-back-indicator.tsx # круглая плашка со стрелкой
    tasks/detail/             # экран деталей и редактирования, карточка, удаление
      task-detail-screen.tsx  # оболочка /tasks/:id и /tasks/:id/edit (включая occurrence)
      task-edit-screen.tsx    # форма редактирования названия/описания и сохранение
      task-due-sheet.tsx      # шторка «Дата и время задачи»: ScheduleStep, scope
      delete-task-scope-sheet.tsx  # выбор области удаления серии
      stop-repeating-modal.tsx     # подтверждение остановки повторения
    tasks/schedule/           # общее расписание: ScheduleStep, RepeatMenu,
                              #   RepeatSettingsStep, SeriesScopeSelector
    tasks/labels/             # экран «Выбор меток задачи»
      create-label-sheet.tsx  # шторка создания метки: шаги формы и цвета
      create-label-form.tsx   # шаг формы: название и строка цвета
      label-color-step.tsx    # шаг выбора цвета из палитры
    tasks/priority/           # экран «Приоритет задачи»
    tasks/project/            # экран «Выбор проекта»
    tasks/projects/           # экраны «Проекты», «Создание проекта», «Редактирование проекта»
                              #   и «Архив проектов»: статистика, карточки, меню, модалка
                              #   удаления, формы создания/редактирования, скелетоны, ошибки
      project-create-view.tsx     # экран создания/редактирования: сегменты и форма
      project-create-form.tsx     # предпросмотр, поля, сетки, submit
      project-color-grid.tsx      # палитра цветов, состояния и выбор
      project-icon-grid.tsx       # 22 иконки проекта и выбор
      project-create-skeleton.tsx # скелетон экрана создания
    tasks/quick-add/          # быстрое создание: форма, шаги, календарь, отправка
      quick-add-store.ts      # per-composer vanilla Zustand store черновика
      quick-add-store-provider.tsx  # context, QuickAddStoreProvider, useQuickAddStore
      use-create-quick-task.ts  # POST /tasks, инвалидация ["tasks"]/["projects"]
      project-icon-badge.tsx  # круглый бейдж проекта 28×28 с белой иконкой
    tasks/reminders/          # экран «Автоматические напоминания»
    tasks/search/             # экран «Поиск задач»
      filters/                # шторка фильтров: «Все фильтры», шаги проекта,
                              #   меток, приоритета, статуса, регулярности, даты,
                              #   общая строка и шаги мультивыбора/одиночного выбора
    tasks/task-rows-skeleton.tsx  # скелетон строк списка задач
    tasks/today/              # экран «Задачи на сегодня»
    ui/                       # примитивы, включая bottom-sheet, sheet-header, switch,
                              #   select-field, time-input, option-chip, modal,
                              #   asset-icon, search-field
    voice/                    # UI записи голоса
  hooks/
    use-archive-project.ts    # archive/unarchive проекта, оптимистичный обзор
    use-bottom-navigation.ts  # нижние вкладки «Главная» / «Задачи»
    use-create-label.ts       # POST /labels, кэш ["labels"], haptics и toast
    use-create-project.ts     # POST /projects, вставка в кэш проектов, haptics и toast
    use-delete-project.ts     # DELETE проекта, оптимистичное удаление из обзора
    use-project-delete-flow.ts  # состояние модалки удаления проекта
    use-search-tasks.ts       # данные и оптимистичное завершение задач поиска
    use-task-detail.ts        # данные, завершение и удаление задачи в деталях
    use-task-segment-navigation.ts  # навигация «Сегодня»/«Поиск задач»/«Проекты»
    use-telegram-back-button.ts  # Telegram BackButton 6.1+ с колбэком возврата
    use-today-tasks.ts        # данные и завершение задач на сегодня
    use-update-project.ts     # PATCH /projects/{id}, кэш детали и списков, haptics и toast
    use-update-task-content.ts  # PATCH названия/описания задачи, scope, кэш, haptics
    use-update-task-due.ts    # PATCH расписания/повтора, scope, кэш, haptics
    use-update-task-labels.ts  # PATCH меток, оптимистичный кэш, scope
    use-update-task-priority.ts  # PATCH приоритета, оптимистичный кэш, scope
    use-update-task-project.ts  # PATCH проекта (scope=all для серии), haptics
    use-update-task-reminders.ts  # автосохранение PATCH напоминаний, scope
    use-voice-recorder.ts
  lib/
    api/                      # config, http, auth-aware client, errors, types
    auth/                     # token-store, auth-api, bootstrap, events, failure
    boot/                     # inline SSR boot-watchdog
    colors/                   # палитра цветов (GET /color-palette), метки и создание проекта
      color-picker.ts         # состояния палитры и выбор первого активного цвета
      colors-query.ts         # ключ ["colors"] и query options
    errors/                   # классификация, копирайт, навигация, throwAppError
      async.ts                # общий isAbortError
    labels/                   # API меток (GET/POST /labels), модель создания и типы
      label-create.ts         # схема формы, шаги шторки и тексты ошибок
      label-toasts.ts         # toast «Метка создана»
      labels-query.ts         # ключ и query options меток
    projects/                 # API проектов: список, обзор, create, update, detail,
                              #   archive/unarchive/delete, помощники обзора, иконки, тосты и типы
      project-create.ts       # схема формы создания, payload, сортировка вставки, ошибки
      project-update.ts       # payload PATCH и тексты ошибок редактирования проекта
      project-overview.ts     # split active/archived, статистика и подписи карточек
      project-icons.ts        # маппинг иконок проектов и fallback file.svg
      project-toasts.ts       # success/error тосты создания, редактирования, архива и удаления
      projects-query.ts       # ключи ["projects"], ["projects","overview"], ["projects","detail",id]
    telegram/                 # client, types, bot-link
    tasks/                    # модель формы, payload, API задач/серий, date-time,
                              #   priority и временный источник данных главного экрана
      today-tasks.ts          # состояние экрана «Задачи на сегодня»
      today-tasks-cache.ts    # кэш и оптимистичное завершение задач
      task-detail.ts          # форматирование деталей: срок, повтор, дедлайн, напоминания, метки
      task-detail-cache.ts    # ключи ["tasks","detail",...], оптимистичное завершение, приоритет, проект и метки
      task-target.ts          # TaskTarget, taskKey, taskPath, occurrence-ключи и парсинг
      task-edit.ts            # схема формы, payload и ошибки редактирования названия/описания
      repeat.ts               # TaskRepeat, пресеты, summary, подсказки, until
      schedule.ts             # ScheduleDraft, валидация, payload создания и PATCH расписания
      reminders.ts            # модель, payload и опции правил напоминаний
      search-tasks-cache.ts   # кэш и оптимистичное завершение задач поиска
      search-filters.ts       # модель фильтров поиска, query и чистые помощники
      search-filters-reducer.ts  # черновик/применённые фильтры и шаг шторки
      quick-calendar.ts       # лента «сегодня + 90», anchor подписи месяца, правый fade
      completion-cache.ts     # общие поля завершения и замена задачи в списке
      task-completion.ts      # общая фабрика оптимистичной мутации
      completion-feedback.ts  # общий текст ошибки и pending id
    ui/                       # чистые помощники UI: фокус, клавиатура, поповеры,
                              #   свайп, метрики viewport
      focus-scroll.ts         # дельта прокрутки до видимости сфокусированного элемента
      keyboard-motion.ts      # reducer анимации клавиатуры: target, transition, intent
      popover-position.ts     # позиция поповера меню: above/below, gutter, maxHeight
      swipe-back.ts           # константы, проверка маршрута/оверлея, state machine
      viewport-metrics.ts     # keyboardInset/layoutInset и base height из viewport-сэмплов
    voice/                    # запись и загрузка голоса
    cn.ts                     # склейка классов
    layout.ts                 # нижние отступы контента
    text-search.ts            # общий matchesSearchQuery для клиентской фильтрации
  providers/
    app-providers.tsx         # QueryClient + TelegramProvider + AuthProvider
    auth-provider.tsx         # bootstrap, auth state, retry, auth-events
    telegram-provider.tsx     # init, тема, insets, события, haptics, useTelegram
  routes/
    _app.tsx                  # pathless layout: AppShell > AuthGate > SwipeBackLayer > Outlet
    home.tsx                  # главный экран на /
    tasks.tsx                 # экран «Задачи на сегодня» на /tasks
    task-detail.tsx           # экран деталей на /tasks/:id (persisted)
    task-edit.tsx             # экран редактирования задачи на /tasks/:id/edit
    task-labels.tsx           # экран «Выбор меток задачи» на /tasks/:id/labels
    task-reminders.tsx        # экран «Автоматические напоминания» на /tasks/:id/reminders
    task-priority.tsx         # экран «Приоритет задачи» на /tasks/:id/priority
    task-project.tsx          # экран «Выбор проекта» на /tasks/:id/project
    task-occurrence-detail.tsx    # виртуальный экземпляр: /tasks/series/:seriesId/occurrences/:occurrenceOn
    task-occurrence-edit.tsx      # его редактирование (…/edit)
    task-occurrence-labels.tsx    # …/labels
    task-occurrence-reminders.tsx # …/reminders
    task-occurrence-priority.tsx  # …/priority
    task-occurrence-project.tsx   # …/project
    task-project-create.tsx   # экран «Создание проекта» на /tasks/projects/new
    task-project-edit.tsx     # экран «Редактирование проекта» на /tasks/projects/:id/edit
    task-projects.tsx         # экран «Проекты» на /tasks/projects
    task-projects-archive.tsx # экран «Архив проектов» на /tasks/projects/archive
    task-search.tsx           # экран «Поиск задач» на /tasks/search
  app.css                     # Tailwind theme tokens и базовые стили
  entry.client.tsx            # снятие boot-watchdog перед hydrateRoot
  root.tsx                    # документ, watchdog, telegram-web-app.js, провайдеры, ErrorBoundary
  routes.ts                   # ручная конфигурация маршрутов
```

- Маршруты добавлять в `app/routes.ts`. Новые экраны по умолчанию вкладывать в `layout("routes/_app.tsx", [...])`, чтобы сохранить общий каркас. Occurrence-маршруты регистрируются до `tasks/:id`, чтобы путь `/tasks/series/...` не перехватывался как `id`.
- Route-модули используют типы из `./+types/<route>`; файлы в `.react-router/types/` не редактировать.
- Файлы — `kebab-case`, экспортируемые компоненты — `PascalCase`.
- Алиас `~/*` указывает на `app/*`; использовать его вместо относительных `../../`.
- `default export` обязателен только для route-модулей; остальные компоненты и функции экспортировать именованно.
- `root.tsx` и `routes/_app.tsx` экспортируют `ErrorBoundary`; оба рендерят общий `AppErrorBoundary`.
- Unmatched URL обрабатывает корневой boundary: HTTP-статус `404`, экран публичный (вне `AuthGate`). Отдельный catch-all route не добавлять.
- 404/429/5xx показываются только через route error boundaries; глобального перехвата ошибок React Query нет.
- Loader/action с `ApiError` бросают `throwAppError` из `app/lib/errors/route-error.ts`, чтобы сохранить статус при SSR-сериализации.
- Error-экраны рендерят нижнюю навигацию; активна вкладка «Главная». Корневой boundary не использует провайдеры (`useTelegram`, `useAuth`, React Query, haptics).
