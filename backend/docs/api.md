# Milly API — подробное руководство для frontend-агента

> **Источник истины по схемам, типам и параметрам — `GET /openapi.json`.**
> Этот документ объясняет то, чего нет в OpenAPI: смысл эндпоинтов, связи
> сущностей, побочные эффекты, порядок вызовов и типичные сценарии фронтенда.
> При расхождении доверяйте `openapi.json` и коду, а этот файл используйте как
> карту поведения.

---

## 0. TL;DR для агента

1. Базовый префикс API — `/api/v1` (настраивается через `API_V1_STR`).
   Health-проверки лежат вне префикса: `/health/live`, `/health/ready`.
2. Все бизнес-эндпоинты требуют `Authorization: Bearer <access_token>`.
   Access-токен живёт около 15 минут и хранится только в памяти фронтенда.
3. Refresh-токен — HttpOnly-cookie. Для `POST /api/v1/auth/telegram`,
   `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout` нужен
   `credentials: "include"` (или `withCredentials: true`).
4. Ошибки всегда приходят в едином конверте
   `{error, code, message, description, details?, request_id}`. Показывайте
   пользователю `description`, логируйте `code` и `request_id`.
5. Все ID — целые положительные числа. Пользователь видит только свои
   проекты, метки, задачи и серии. Чужой ID возвращает `404 not_found`, а не
   `403`.
6. Списки `GET /projects` и `GET /tasks` пагинируются курсором:
   `{items, next_cursor}`. Курсор непрозрачный, привязан к пользователю и
   фильтрам. Передавайте его обратно вместе с теми же фильтрами.
7. У задачи всегда есть локальная `due_date` (`YYYY-MM-DD`). Для timed-задачи
   обязателен `due_time` (локальное время без зоны); для all-day задачи
   `due_time = null`. `due_at` — вычисленный абсолютный момент с часовым
   поясом.
8. `POST /tasks` создаёт разовую задачу или шаблон повторяющейся. У
   повторяющейся задачи в ответе `id = null`, `is_virtual = true`,
   `occurrence_on = due_date`; строки `tasks` при создании нет.
9. Повторяющаяся задача — это шаблон `task-series` плюс виртуальные
   экземпляры. Будущее вычисляется на 90 локальных дней вперёд; строка
   `tasks` появляется только при завершении, просрочке, окне напоминания или
   правке `This task`.
10. `PATCH` и `DELETE` экземпляра серии требуют query-параметр `scope`:
    `this`/`all` для правки и `this`/`this_and_following`/`all` для удаления.
    Редактирования `This and following` нет — только удаление.

---

## 1. Подключение и OpenAPI

### 1.1. Где взять OpenAPI

При `ENABLE_DOCS=true` (в dev обычно включено) доступны:

| Что | URL |
| --- | --- |
| OpenAPI JSON | `GET /openapi.json` |
| Swagger UI | `GET /docs` |
| ReDoc | `GET /redoc` |

В production docs обычно отключены, и эти маршруты отвечают `404 not_found`.
Для генерации клиента или проверки схем используйте `openapi.json`.

В OpenAPI каждая операция документирует единый `ErrorResponse` для `400`,
`404`, `422`, `500` и `503`, а также специфичные для операции статусы
(`401`, `403`, `409` и т.п.).

```bash
curl -fsS http://localhost:8000/openapi.json -o openapi.json
```

### 1.2. Operation ID

В OpenAPI у каждой операции стабильный `operationId` вида
`<tag>-<имя_функции>`. По нему удобно искать операцию в сгенерированном
клиенте.

| operationId | Метод и путь |
| --- | --- |
| `auth-telegram_login` | `POST /api/v1/auth/telegram` |
| `auth-refresh_tokens` | `POST /api/v1/auth/refresh` |
| `auth-logout` | `POST /api/v1/auth/logout` |
| `auth-read_current_user` | `GET /api/v1/auth/me` |
| `auth-update_timezone` | `PATCH /api/v1/auth/me/timezone` |
| `bot-register_telegram_user` | `POST /api/v1/bot/registrations` |
| `color-palette-read_color_palette` | `GET /api/v1/color-palette` |
| `projects-list_projects` | `GET /api/v1/projects` |
| `projects-create_project` | `POST /api/v1/projects` |
| `projects-read_project` | `GET /api/v1/projects/{project_id}` |
| `projects-update_project` | `PATCH /api/v1/projects/{project_id}` |
| `projects-archive_project` | `POST /api/v1/projects/{project_id}/archive` |
| `projects-unarchive_project` | `POST /api/v1/projects/{project_id}/unarchive` |
| `projects-delete_project` | `DELETE /api/v1/projects/{project_id}` |
| `labels-list_labels` | `GET /api/v1/labels` |
| `labels-create_label` | `POST /api/v1/labels` |
| `labels-update_label` | `PATCH /api/v1/labels/{label_id}` |
| `labels-delete_label` | `DELETE /api/v1/labels/{label_id}` |
| `tasks-list_tasks` | `GET /api/v1/tasks` |
| `tasks-create_task` | `POST /api/v1/tasks` |
| `tasks-read_task` | `GET /api/v1/tasks/{task_id}` |
| `tasks-update_task` | `PATCH /api/v1/tasks/{task_id}` |
| `tasks-complete_task` | `POST /api/v1/tasks/{task_id}/complete` |
| `tasks-uncomplete_task` | `POST /api/v1/tasks/{task_id}/uncomplete` |
| `tasks-delete_task` | `DELETE /api/v1/tasks/{task_id}` |
| `tasks-read_today_progress` | `GET /api/v1/tasks/today/progress` |
| `task-series-list_series` | `GET /api/v1/task-series` |
| `task-series-read_series` | `GET /api/v1/task-series/{series_id}` |
| `task-series-update_series` | `PATCH /api/v1/task-series/{series_id}` |
| `task-series-delete_series` | `DELETE /api/v1/task-series/{series_id}` |
| `task-series-read_occurrence` | `GET /api/v1/task-series/{series_id}/occurrences/{occurrence_on}` |
| `task-series-complete_occurrence` | `POST /api/v1/task-series/{series_id}/occurrences/{occurrence_on}/complete` |
| `task-series-update_occurrence` | `PATCH /api/v1/task-series/{series_id}/occurrences/{occurrence_on}` |
| `task-series-delete_occurrence` | `DELETE /api/v1/task-series/{series_id}/occurrences/{occurrence_on}` |
| `topics-list_topics` | `GET /api/v1/topics` |
| `topics-create_topic` | `POST /api/v1/topics` |
| `health-live` | `GET /health/live` |
| `health-ready` | `GET /health/ready` |

### 1.3. Общие заголовки

| Заголовок | Назначение |
| --- | --- |
| `Authorization: Bearer <access_token>` | Доступ к бизнес-эндпоинтам |
| `Content-Type: application/json` | Тела `POST`/`PATCH` |
| `X-Request-ID` | Необязательный клиентский ID запроса. Если он соответствует `^[A-Za-z0-9._-]{1,64}$`, сервер сохранит его; иначе сгенерирует новый. Всегда возвращается в ответе |
| `Origin` | Проверяется на `POST /auth/telegram`, `POST /auth/refresh`, `POST /auth/logout` |

### 1.4. Cookie refresh-сессии

| Параметр | Значение |
| --- | --- |
| Имя | `milly_refresh` (настраивается `AUTH_REFRESH_COOKIE_NAME`) |
| `HttpOnly` | Да, JavaScript не может прочитать значение |
| `Secure` | `AUTH_REFRESH_COOKIE_SECURE`, в production — `true` |
| `SameSite` | `Lax` по умолчанию (`AUTH_REFRESH_COOKIE_SAMESITE`) |
| `Path` | `/api/v1/auth` |
| `Max-Age` | 30 дней по умолчанию (`AUTH_REFRESH_TTL_SECONDS`) |

Cookie автоматически отправляется только на `/api/v1/auth/*`. На остальные
эндпоинты её передавать не нужно и нельзя прочитать из JS.

### 1.5. CORS и браузерные ограничения

- `CORS_ORIGINS` должен содержать origin фронтенда.
- Разрешены credentials, все методы и заголовки; `X-Request-ID` выставлен
  наружу.
- Отклонённый CORS preflight — документированное исключение: plain-text `400`
  от Starlette, без JSON-конверта. Прикладной JS это тело не читает.
- `Origin` на auth-маршрутах должен совпадать с origin самого API или быть в
  `CORS_ORIGINS`. Запрос без `Origin` (не-браузерный клиент) разрешён.
- Если TLS завершается на reverse proxy, публичный origin фронтенда/API должен
  быть явно добавлен в `CORS_ORIGINS`.

### 1.6. Лимиты

- Тело запроса — до 1 МиБ по умолчанию (`MAX_REQUEST_BODY_BYTES`). Превышение
  даёт `413 payload_too_large`.
- Rate limit — 60 запросов за 60 секунд на клиентский IP по умолчанию.
  Превышение даёт `429 rate_limited` и заголовок `Retry-After` (секунды).
- Счётчики rate limit живут в памяти процесса и не разделяются между
  воркерами.

---

## 2. Форматы данных

| Тип | Формат | Пример |
| --- | --- | --- |
| `datetime` | ISO 8601 / RFC 3339 с обязательным offset | `2026-11-05T12:00:00Z`, `2026-11-05T15:00:00+03:00` |
| `date` | `YYYY-MM-DD` | `2026-11-05` |
| `time` | Локальное время без зоны | `09:00:00` |
| ID | Целое > 0 | `42` |
| Цвет | Объект `{id, slug, name, hex}` | `{"id":1,"slug":"blue","name":"Синий","hex":"#2563EB"}` |

Границы дат и времени:

- `due_date` должен попадать в диапазон `2025-01-01 … 2100-12-31`
  включительно; это локальная дата задачи.
- `due_time` — локальное время без зоны, `00:00:00 … 23:59:59.999999`;
  у all-day задачи поле отсутствует.
- `deadline_at` — timezone-aware момент в диапазоне
  `2025-01-01T00:00:00Z … 2100-12-31T23:59:59.999999Z` включительно.
- `timezone` — валидная IANA-зона.
- Наивный `deadline_at` (без зоны) — `422 validation_error`.
- `due_time` с зоной — `422 validation_error`.
- `repeat.end.until` — дата не раньше `due_date`.

Строки, которые обрезаются сервером:

- `Project.name`, `Label.name`, `Task.title`, `Series.title` обрезаются по
  краям. Строка только из пробелов отклоняется.
- `Task.description`, `Project.description`, `Series.description` не
  обрезаются.

---

## 3. Модель данных и связи

```mermaid
erDiagram
    USER ||--|| TELEGRAM_PROFILE : has
    USER ||--o{ PROJECT : owns
    USER ||--o{ LABEL : owns
    USER ||--o{ TASK : owns
    USER ||--o{ TASK_SERIES : owns
    PROJECT ||--o{ TASK : groups
    PROJECT ||--o{ TASK_SERIES : groups
    TASK_SERIES ||--o{ TASK : materializes
    TASK }o--o{ LABEL : tagged
    TASK_SERIES }o--o{ LABEL : tagged
    COLOR_PALETTE ||--o{ PROJECT : colors
    COLOR_PALETTE ||--o{ LABEL : colors
    TASK ||--o{ TASK_REMINDER : has
    TASK_SERIES ||--o{ TASK_REMINDER : template
```

Ключевые правила:

- **Пользователь** — корень владения. Проекты, метки, задачи и серии всегда
  принадлежат одному пользователю. Палитра цветов — глобальная.
- **Проект** объединяет задачи и серии. У проекта есть цвет из палитры и
  вычисляемый прогресс.
- **Метка** — пользовательская сущность с цветом. Метки назначаются задачам и
  сериям. В ответах задач и серий метка представлена только `{id, name}`;
  цвет берите из `GET /labels`.
- **Серия** — шаблон повторяющейся задачи: контент, расписание, часовой пояс,
  метки и шаблонные напоминания. Шаблон не содержит строк `tasks` для будущих
  дат; из него проецируются **виртуальные экземпляры**.
- **Задача** может быть разовой (`series_id = null`) или материализованным
  экземпляром серии (`series_id != null`). Виртуальный экземпляр имеет
  `id = null`, `series_id`, `occurrence_on` и `is_virtual = true`.
- **Повторение** задаётся объектом `repeat` (`period`, `interval`, `end`);
  вычисляемого поля `recurrence` больше нет.
- **`occurrence_on`** — исходная дата экземпляра на сетке повторения. Она не
  меняется при переносе задачи через `This task`, поэтому является стабильным
  идентификатором экземпляра.
- **Напоминания** есть у задач и у серий. У серии это шаблоны с
  `next_run_at = null`; экземпляры получают одноразовые копии правил с
  вычисленным `next_run_at`. `interval_days` остаётся полем
  `scheduled`-напоминания.
- **Прогресс проекта** считается по всем неудалённым материализованным
  задачам проекта, включая экземпляры серий: `total`, `completed`,
  `remaining = total - completed`. Виртуальные экземпляры в прогресс не
  входят, пока не материализованы.
- **Soft-delete**: удалённые сущности исчезают из чтения и возвращают `404`.
  Исключение — `DELETE /labels/{id}`: он идемпотентен и всегда отвечает `204`.

### 3.1. Что вложено в ответы, а что нет

| Ответ | Вложенные данные | Чего нет |
| --- | --- | --- |
| `ProjectResponse` | `color`, `progress` | Списка задач |
| `LabelResponse` | `color` | Задач с этой меткой |
| `TaskResponse` | `labels` (`id`, `name`), `reminders`, `project_id`, `series_id`, `occurrence_on`, `repeat` | Объекта проекта, цвета меток, объекта серии |
| `SeriesResponse` | `project_id`, `labels`, шаблонные `reminders`, `repeat`, `truncated_before` | Списка сгенерированных задач |

Если фронтенду нужен цвет метки задачи — загрузите `GET /labels` и сопоставьте
по `id`. Если нужен проект задачи — используйте `project_id` и список
проектов. Если нужны экземпляры серии — запросите `GET /tasks` (например, с
фильтром по дате) или occurrence-эндпоинты из раздела 10.

---

## 4. Ошибки API

Все ошибки (кроме отклонённого CORS preflight) имеют вид:

```json
{
  "error": true,
  "code": "validation_error",
  "message": "Request validation failed",
  "description": "Проверьте правильность заполнения полей",
  "details": {
    "fields": [
      {
        "field": "body.title",
        "code": "required",
        "description": "Обязательное поле"
      }
    ]
  },
  "request_id": "5f0c2b4e8a9d4c1f"
}
```

Правила:

- `error` всегда `true`.
- `code` — стабильный машинный код; используйте его в логике.
- `message` — технический английский текст для логов.
- `description` — русский текст для пользователя.
- `details` отсутствует, если деталей нет.
- `request_id` совпадает с заголовком `X-Request-ID`.
- `401 unauthorized` сопровождается заголовком `WWW-Authenticate: Bearer`.
- В production у `500` нет `details`. В debug там могут быть тип и текст
  исключения. Для поддержки используйте `request_id`.

### 4.1. Коды ошибок

| `code` | HTTP | Когда возникает |
| --- | --- | --- |
| `bad_request` | 400 | Некорректный JSON, невалидный курсор, недопустимое доменное значение, архивный проект, неверная область правки/удаления, просроченный `uncomplete`, нарушение правил all-day/deadline/repeat |
| `validation_error` | 422 | Ошибка схемы: отсутствует поле, неверный тип/формат, нарушены `min`/`max`, неизвестный enum, невалидная IANA-зона, `repeat.until < due_date`, дубликат вида напоминания, `this_and_following` для правки |
| `unauthorized` | 401 | Нет/невалиден access-токен; refresh-cookie отсутствует, истёк, отозван или переиспользован |
| `forbidden` | 403 | `Origin` auth-запроса не разрешён |
| `auth_not_configured` | 503 | Не заданы `TELEGRAM_BOT_TOKEN` или `AUTH_JWT_SECRET` |
| `not_found` | 404 | Ресурс не существует, удалён или принадлежит другому пользователю |
| `method_not_allowed` | 405 | Метод не поддерживается маршрутом |
| `conflict` | 409 | Дубликат имени проекта/метки, конфликт при unarchive, последний активный цвет палитры (админка) |
| `payload_too_large` | 413 | Тело больше лимита |
| `unsupported_media_type` | 415 | Неподдерживаемый `Content-Type` |
| `rate_limited` | 429 | Превышен rate limit; смотрите `Retry-After` |
| `internal_error` | 500 | Непредвиденная ошибка сервера |
| `not_implemented` | 501 | Функция не реализована |
| `service_unavailable` | 503 | Временная недоступность сервиса |
| `database_unavailable` | 503 | Недоступна БД (readiness) |
| `task_enqueue_failed` | 503 | Не удалось поставить фоновую задачу в очередь |

### 4.2. Коды ошибок полей

В `details.fields[].code` используются:

`required`, `invalid_type`, `invalid_format`, `too_short`, `too_long`,
`out_of_range`, `invalid_value`, `invalid_json`.

`field` — путь с точками: `body.title`, `body.reminders.0.kind`,
`query.limit`, `path.task_id`. Значения полей и внутренние сообщения Pydantic
в ответ не попадают.

### 4.3. Как обрабатывать ошибки на фронтенде

1. `401 unauthorized` — попробуйте `POST /auth/refresh`. Если refresh тоже
   вернул `401`, очистите сессию и покажите повторный вход через Telegram.
2. `422 validation_error` — разберите `details.fields` и подсветьте поля формы.
3. `429 rate_limited` — подождите `Retry-After` секунд.
4. `409 conflict` — покажите пользователю конфликт имени/состояния.
5. `5xx` — покажите общий текст и `request_id` для поддержки.

### 4.4. Точные ошибки повторяющихся задач

`message` стабилен; ориентируйтесь на него и на HTTP-статус. `description` —
готовый русский текст для пользователя.

| HTTP | `message` | `description` |
| --- | --- | --- |
| 400 | `All-day tasks must not include due_time` | Для задачи на весь день нельзя указывать время. |
| 400 | `Timed tasks require due_time` | Укажите время задачи или отметьте её как задачу на весь день. |
| 400 | `Recurring tasks do not accept a deadline` | У повторяющихся задач не может быть дедлайна. |
| 400 | `Deadline must not be before the task due time` | Дедлайн не может быть раньше срока задачи. |
| 400 | `Edit scope is required for recurring task occurrences` | Укажите область изменения повторяющейся задачи. |
| 400 | `Recurrence can only be changed for all tasks` | Повторение задачи меняется для всех задач серии. |
| 400 | `Project can only be changed for all tasks` | Проект задачи меняется для всех задач серии. |
| 400 | `Timezone can only be changed for all tasks` | Часовой пояс задачи меняется для всех задач серии. |
| 400 | `This task cannot be made recurring again` | Эту задачу нельзя снова сделать повторяющейся. |
| 400 | `Deletion scope is required for recurring task occurrences` | Укажите область удаления повторяющейся задачи. |
| 400 | `Series occurrence date is not on the recurrence grid` | Эту дату нельзя использовать для усечения серии. |
| 400 | `Task due date is in the past` | Нельзя вернуть в работу задачу с прошедшей датой. Сначала измените дату задачи. |
| 404 | `Task occurrence not found` | Экземпляр повторяющейся задачи не найден. |

Области (`scope`) — только query-параметры, не поля тела:

| Операция | Допустимые `scope` | Обязателен |
| --- | --- | --- |
| `PATCH /tasks/{id}` разовой задачи | отсутствует | нет |
| `PATCH /tasks/{id}` экземпляра серии | `this`, `all` | да |
| `PATCH /tasks/{series_id}/occurrences/{occurrence_on}` | `this`, `all` | да |
| `DELETE /tasks/{id}` разовой задачи | отсутствует или `this` | нет |
| `DELETE /tasks/{id}` экземпляра серии | `this`, `this_and_following`, `all` | да |
| `DELETE /tasks/{series_id}/occurrences/{occurrence_on}` | `this`, `this_and_following`, `all` | да |

`this_and_following` в `PATCH` — `422 validation_error`: редактирования
«This and following» нет. Отсутствие обязательного `scope` — `400` с
`Edit scope is required for recurring task occurrences` или
`Deletion scope is required for recurring task occurrences`.

---

## 5. Аутентификация

### 5.1. Жизненный цикл токенов

```text
Telegram.WebApp.initData
        │
        ▼
POST /api/v1/auth/telegram ──► access_token (в память) + refresh cookie
        │
        ├─ Authorization: Bearer <access_token> ──► бизнес-эндпоинты
        │
        └─ access истёк (~15 мин)
                │
                ▼
        POST /api/v1/auth/refresh ──► новый access_token + ротация cookie
                │
                └─ 401 ──► повторный вход через Telegram
```

- Access-токен: JWT HS256, TTL 900 секунд плюс 30 секунд leeway при проверке.
- Refresh-токен: непрозрачная строка, в БД хранится только SHA-256 хеш.
- Refresh строго ротируется. Повтор старого токена вне 30-секундного
  grace-окна отзывает всё семейство.
- Ошибка refresh не очищает cookie. Logout очищает.
- Access-токен после logout не отзывается мгновенно и живёт до `exp`
  (около 15 минут).

### 5.2. `POST /api/v1/auth/telegram`

**operationId:** `auth-telegram_login`
**Auth:** нет
**Назначение:** вход по подписанным данным запуска Telegram Mini App.

Тело:

```json
{
  "init_data": "query_id=...&user=...&auth_date=...&hash=...",
  "bot_api_version": "8.0"
}
```

| Поле | Тип | Обязательно | Ограничения |
| --- | --- | --- | --- |
| `init_data` | string | Да | 1…8192 символа; сырая строка `Telegram.WebApp.initData` |
| `bot_api_version` | string | Нет | 1…16 символов; значение `Telegram.WebApp.version`; не участвует в проверке `initData` |

Ответ `200`:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": 1,
    "timezone": "UTC",
    "created_at": "2026-11-05T09:00:00Z",
    "telegram_profile": {
      "telegram_id": 123456789,
      "is_bot": false,
      "first_name": "Иван",
      "last_name": null,
      "username": "ivan",
      "language_code": "ru",
      "is_premium": false,
      "added_to_attachment_menu": null,
      "allows_write_to_pm": null,
      "photo_url": null,
      "bot_api_version": "8.0"
    }
  }
}
```

Ответ также ставит HttpOnly-cookie refresh-токена.

Поведение:

- Проверяется HMAC-SHA256 с секретом, производным от bot token.
- `auth_date` должен быть не старше 3600 секунд и не более чем на 60 секунд
  в будущем.
- Пользователи с `is_bot=true` отклоняются.
- `initDataUnsafe` не принимается.
- Пустой или неподписанный `init_data` авторизовать нельзя.
- При каждом логине создаётся новое семейство refresh-сессий.
- При обновлении профиля `bot_api_version` без поля сохраняет ранее
  записанное значение, а переданное значение перезаписывает его.
- Сырые init data и токены не логируются.

Ошибки:

- `401 unauthorized` — init data невалидна, просрочена или принадлежит боту.
- `403 forbidden` — `Origin` не разрешён.
- `422 validation_error` — отсутствует/пустой/слишком длинный `init_data`.
- `503 auth_not_configured` — не настроены bot token или JWT secret.

### 5.3. `POST /api/v1/bot/registrations`

**operationId:** `bot-register_telegram_user`
**Auth:** HMAC-заголовки бота
**Назначение:** регистрация пользователя по первому `/start` внешнего бота.

Заголовки:

| Заголовок | Значение |
| --- | --- |
| `X-Bot-Telegram-Id` | Telegram ID пользователя |
| `X-Bot-Timestamp` | Unix seconds |
| `X-Bot-Nonce` | Одноразовый `[A-Za-z0-9_-]{16,64}` |
| `X-Bot-Signature` | `v1=<HMAC-SHA256 hex>` |

Каноническая строка и проверка подписи описаны в разделе
[«Аутентификация запросов бота»](../README.md#аутентификация-запросов-бота).

Тело:

```json
{
  "first_name": "Иван",
  "last_name": "Петров",
  "username": "ivan",
  "language_code": "ru",
  "is_premium": false,
  "is_bot": false,
  "added_to_attachment_menu": null,
  "allows_write_to_pm": null,
  "photo_url": null
}
```

| Поле | Тип | Обязательно | Ограничения |
| --- | --- | --- | --- |
| `first_name` | string | Да | 1…64 символа |
| `last_name` | string \| null | Нет | до 64 символов |
| `username` | string \| null | Нет | до 32 символов |
| `language_code` | string \| null | Нет | до 16 символов |
| `is_premium` | boolean | Нет | по умолчанию `false` |
| `is_bot` | boolean \| null | Нет | по умолчанию `null`; `true` запрещён |
| `added_to_attachment_menu` | boolean \| null | Нет | без дополнительных ограничений |
| `allows_write_to_pm` | boolean \| null | Нет | бот может не знать значение |
| `photo_url` | string \| null | Нет | бот может не знать значение |

Лишние поля запрещены: `telegram_id`, `timezone`, `bot_api_version` и любые
другие поля отклоняются с `422 validation_error`.

Ответ `200`:

```json
{
  "is_new": true,
  "user": {
    "id": 42,
    "timezone": "UTC",
    "created_at": "2026-11-16T10:00:00Z",
    "telegram_profile": {
      "telegram_id": 123456789,
      "is_bot": false,
      "first_name": "Иван",
      "last_name": "Петров",
      "username": "ivan",
      "language_code": "ru",
      "is_premium": false,
      "added_to_attachment_menu": null,
      "allows_write_to_pm": null,
      "photo_url": null,
      "bot_api_version": null
    }
  }
}
```

Поведение:

- `telegram_id` берётся только из проверенного заголовка
  `X-Bot-Telegram-Id`; тело не может его переопределить.
- `is_bot=true` отклоняется.
- Для нового пользователя `timezone` = `UTC`, `bot_api_version` = `null`.
- Существующий профиль не обновляется; повторный запрос возвращает
  `is_new=false` без создания дубля.
- Ответ всегда `200` для нового и существующего пользователя; их различает
  только `is_new`.
- Токены, refresh-cookie и auth-сессии не создаются.
- Сырые подписи, тела запросов, nonce и `BOT_HMAC_SECRET` не логируются.

Ошибки:

| Статус | Код | Когда |
| --- | --- | --- |
| `401` | `unauthorized` | HMAC-заголовки отсутствуют, неполные, неверные, просроченные или повторные |
| `422` | `validation_error` | невалидное тело, `is_bot=true` или лишние поля |
| `503` | `auth_not_configured` | `BOT_HMAC_SECRET` не настроен |
| `503` | `service_unavailable` | недоступен nonce-store (Redis) |
| `500` | `internal_error` | непредвиденная ошибка |

### 5.4. `POST /api/v1/auth/refresh`

**operationId:** `auth-refresh_tokens`
**Auth:** refresh-cookie
**Тело:** нет.

Ответ `200`:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 900
}
```

Cookie refresh-токена ротируется и перезаписывается.

Поведение:

- Читает refresh из cookie `milly_refresh`.
- Не требует `Authorization`.
- Ошибки refresh не очищают существующую cookie.
- Повтор старого токена вне grace-окна (30 секунд) отзывает всё семейство.

Ошибки:

- `401 unauthorized` — cookie отсутствует, токен неизвестен, истёк, отозван
  или переиспользован.
- `403 forbidden` — `Origin` не разрешён.
- `503 auth_not_configured` — не настроен JWT secret.

### 5.5. `POST /api/v1/auth/logout`

**operationId:** `auth-logout`
**Auth:** refresh-cookie (необязательно)
**Тело:** нет.
**Ответ:** `204 No Content`.

Поведение:

- Отзывает всё семейство refresh-токенов.
- Очищает cookie.
- Идемпотентен: отсутствие или неизвестность cookie не является ошибкой.
- Не требует access-токен.

Ошибки:

- `403 forbidden` — `Origin` не разрешён.

### 5.6. `GET /api/v1/auth/me`

**operationId:** `auth-read_current_user`
**Auth:** Bearer
**Ответ `200`:** `UserResponse` (как `user` из логина).

Ошибки:

- `401 unauthorized` — токен отсутствует/невалиден, пользователь удалён или у
  него нет Telegram-профиля.
- `503 auth_not_configured` — не настроен JWT secret.

### 5.7. `PATCH /api/v1/auth/me/timezone`

**operationId:** `auth-update_timezone`
**Auth:** Bearer
**Назначение:** сохранить IANA-часовой пояс пользователя.

Тело:

```json
{
  "timezone": "Europe/Moscow"
}
```

| Поле | Тип | Обязательно | Ограничения |
| --- | --- | --- | --- |
| `timezone` | string | Да | 1…64 символа, валидная IANA-зона |

Ответ `200` — обновлённый `UserResponse`.

Зачем это фронтенду:

- Часовой пояс влияет на фильтр `date` в `GET /tasks`.
- Он используется для локальных слотов `scheduled`-напоминаний разовых задач.
- После смены пояса перезапросите список задач и отображение дат.

Ошибки:

- `401 unauthorized` — нет/невалиден токен или пользователь удалён.
- `422 validation_error` — неизвестная IANA-зона.
- `503 auth_not_configured` — не настроен JWT secret.

---

## 6. Палитра цветов

### 6.1. `GET /api/v1/color-palette`

**operationId:** `color-palette-read_color_palette`
**Auth:** Bearer
**Назначение:** список активных цветов для выбора проекта/метки.

Ответ `200`:

```json
{
  "items": [
    {
      "id": 1,
      "slug": "blue",
      "name": "Синий",
      "hex": "#2563EB"
    },
    {
      "id": 2,
      "slug": "green",
      "name": "Зелёный",
      "hex": "#16A34A"
    }
  ]
}
```

Поведение:

- Возвращаются только активные цвета.
- Порядок — `(sort_order, id)`.
- Публичных эндпоинтов создания/редактирования палитры нет; это админка.
- Проект или метка могут хранить уже деактивированный цвет. Тогда
  `GET /color-palette` его не вернёт, но в ответе проекта/метки цвет всё равно
  будет.
- При создании проекта/метки без `color_id` выбирается первый активный цвет.
  Если активных цветов нет — `400 bad_request`.

Ошибки:

- `401 unauthorized`.

---

## 7. Проекты

### 7.1. Модель проекта

```json
{
  "id": 10,
  "name": "Работа",
  "description": "Рабочие задачи",
  "icon": "briefcase",
  "color": {
    "id": 1,
    "slug": "blue",
    "name": "Синий",
    "hex": "#2563EB"
  },
  "progress": {
    "total": 12,
    "completed": 5,
    "remaining": 7
  },
  "archived_at": null,
  "created_at": "2026-11-01T10:00:00Z",
  "updated_at": "2026-11-05T09:30:00Z"
}
```

- `progress.total` — все неудалённые задачи проекта, включая экземпляры серий.
- `progress.completed` — задачи с `completed_at != null`.
- `progress.remaining` — `total - completed`.
- `archived_at != null` — проект в архиве.
- `icon` — свободная строка до 32 символов; сервер её не интерпретирует.

### 7.2. `GET /api/v1/projects`

**operationId:** `projects-list_projects`
**Auth:** Bearer
**Назначение:** страница проектов с прогрессом и цветом.

Query-параметры:

| Параметр | Тип | По умолчанию | Описание |
| --- | --- | --- | --- |
| `include_archived` | bool | `false` | Включить архивные проекты |
| `limit` | int | `50` | Размер страницы, 1…100 |
| `cursor` | string | — | Непрозрачный курсор следующей страницы |

Ответ `200`:

```json
{
  "items": [
    {
      "id": 10,
      "name": "Работа",
      "description": null,
      "icon": null,
      "color": {
        "id": 1,
        "slug": "blue",
        "name": "Синий",
        "hex": "#2563EB"
      },
      "progress": {
        "total": 3,
        "completed": 1,
        "remaining": 2
      },
      "archived_at": null,
      "created_at": "2026-11-01T10:00:00Z",
      "updated_at": "2026-11-01T10:00:00Z"
    }
  ],
  "next_cursor": null
}
```

Поведение:

- Порядок: сначала активные, затем архивные; внутри — `lower(name)`, затем
  `id`. То есть `(is_archived, lower(name), id)`.
- `include_archived=false` — только активные.
- `include_archived=true` — активные и архивные, активные идут первыми.
- Курсор привязан к пользователю и к `include_archived`. При следующей
  странице передавайте тот же `include_archived`.
- `limit` не входит в привязку курсора, но для предсказуемости передавайте
  тот же размер страницы.
- Невалидный, слишком длинный или чужой курсор — `400 bad_request`
  (`"Invalid pagination cursor"`).

Ошибки:

- `400 bad_request` — невалидный курсор.
- `401 unauthorized`.
- `404 not_found` — проект ссылается на отсутствующий цвет (аномалия данных).

### 7.3. `POST /api/v1/projects`

**operationId:** `projects-create_project`
**Auth:** Bearer
**Ответ:** `201 Created`, `ProjectResponse`.

Тело:

```json
{
  "name": "Работа",
  "description": "Рабочие задачи",
  "color_id": 1,
  "icon": "briefcase"
}
```

| Поле | Тип | Обязательно | Ограничения |
| --- | --- | --- | --- |
| `name` | string | Да | 1…120, обрезается; уникально среди активных проектов без учёта регистра |
| `description` | string \| null | Нет | До 5000 |
| `color_id` | int \| null | Нет | > 0; должен быть активным. `null`/отсутствие — первый активный цвет |
| `icon` | string \| null | Нет | До 32 |

Поведение:

- Имя проверяется на уникальность среди неудалённых и неархивных проектов,
  без учёта регистра.
- Архивный проект может иметь имя, совпадающее с активным; при unarchive
  возникнет `409`.
- Ответ содержит нулевой прогресс.

Ошибки:

- `400 bad_request` — невалидный/неактивный цвет, нет активных цветов.
- `401 unauthorized`.
- `409 conflict` — активный проект с таким именем уже есть.
- `422 validation_error` — пустое имя после trim, превышение длины,
  `color_id <= 0`.

### 7.4. `GET /api/v1/projects/{project_id}`

**operationId:** `projects-read_project`
**Auth:** Bearer
**Ответ:** `200`, `ProjectResponse`.

Ошибки:

- `401 unauthorized`.
- `404 not_found` — проект не существует, удалён или принадлежит другому
  пользователю.

### 7.5. `PATCH /api/v1/projects/{project_id}`

**operationId:** `projects-update_project`
**Auth:** Bearer
**Ответ:** `200`, `ProjectResponse`.

Тело — любое подмножество полей:

```json
{
  "name": "Работа и карьера",
  "description": null,
  "color_id": 2,
  "icon": null
}
```

Поведение:

- Отсутствующее поле не меняется.
- Явный `null` для `description` или `icon` очищает поле.
- Явный `null` для `name` или `color_id` игнорируется (значение не меняется).
- Смена имени проверяет уникальность среди активных проектов.
- Смена цвета требует активный цвет.

Ошибки:

- `400 bad_request` — невалидный/неактивный цвет.
- `401 unauthorized`.
- `404 not_found` — проект не найден.
- `409 conflict` — активный проект с таким именем уже есть.
- `422 validation_error` — пустое имя после trim, превышение длины,
  `color_id <= 0`.

### 7.6. `POST /api/v1/projects/{project_id}/archive`

**operationId:** `projects-archive_project`
**Auth:** Bearer
**Тело:** нет.
**Ответ:** `200`, `ProjectResponse` с `archived_at != null`.

Поведение:

- Проект скрывается из списков по умолчанию.
- Генерация его серий и доставка напоминаний останавливаются: слоты
  напоминаний очищаются, активные доставки отменяются.
- Задачи проекта не удаляются, но `GET /tasks` по умолчанию их скрывает
  (`include_archived_projects=false`).
- Повторная архивация сохраняет исходный `archived_at`.
- Unarchive пересчитывает будущие слоты от текущего времени без догоняющих
  отправок.

Ошибки:

- `401 unauthorized`.
- `404 not_found`.

### 7.7. `POST /api/v1/projects/{project_id}/unarchive`

**operationId:** `projects-unarchive_project`
**Auth:** Bearer
**Тело:** нет.
**Ответ:** `200`, `ProjectResponse` с `archived_at = null`.

Поведение:

- Возвращает проект в активные списки.
- Если проект уже активен — ничего не меняет.
- Если имя проекта уже занято другим активным проектом — `409 conflict`.
- Будущие напоминания пересчитываются от текущего времени; пропущенные слоты
  не догоняются.

Ошибки:

- `401 unauthorized`.
- `404 not_found`.
- `409 conflict` — имя занято активным проектом.

### 7.8. `DELETE /api/v1/projects/{project_id}`

**operationId:** `projects-delete_project`
**Auth:** Bearer
**Ответ:** `204 No Content`.

Поведение:

- Soft-delete проекта.
- Все неудалённые серии и задачи проекта также помечаются удалёнными.
- Активные доставки напоминаний отменяются.
- После удаления проект, его задачи и серии недоступны (`404`).
- Повторный вызов — `404`.

Ошибки:

- `401 unauthorized`.
- `404 not_found`.

---

## 8. Метки

### 8.1. Модель метки

```json
{
  "id": 3,
  "name": "Срочно",
  "color": {
    "id": 4,
    "slug": "red",
    "name": "Красный",
    "hex": "#DC2626"
  },
  "created_at": "2026-11-01T10:00:00Z",
  "updated_at": "2026-11-01T10:00:00Z"
}
```

- Метки принадлежат пользователю.
- Имя уникально среди неудалённых меток без учёта регистра.
- В ответах задач и серий метка представлена только `{id, name}`.

### 8.2. `GET /api/v1/labels`

**operationId:** `labels-list_labels`
**Auth:** Bearer
**Ответ:** `200`.

```json
{
  "items": [
    {
      "id": 3,
      "name": "Срочно",
      "color": {
        "id": 4,
        "slug": "red",
        "name": "Красный",
        "hex": "#DC2626"
      },
      "created_at": "2026-11-01T10:00:00Z",
      "updated_at": "2026-11-01T10:00:00Z"
    }
  ]
}
```

Поведение:

- Пагинации нет.
- Порядок — `lower(name)`, затем `id`.
- Возвращаются только неудалённые метки.

Ошибки:

- `401 unauthorized`.
- `404 not_found` — метка ссылается на отсутствующий цвет (аномалия данных).

### 8.3. `POST /api/v1/labels`

**operationId:** `labels-create_label`
**Auth:** Bearer
**Ответ:** `201 Created`, `LabelResponse`.

Тело:

```json
{
  "name": "Срочно",
  "color_id": 4
}
```

| Поле | Тип | Обязательно | Ограничения |
| --- | --- | --- | --- |
| `name` | string | Да | 1…60, обрезается; уникально среди неудалённых меток без учёта регистра |
| `color_id` | int \| null | Нет | > 0; активный цвет. `null`/отсутствие — первый активный цвет |

Ошибки:

- `400 bad_request` — невалидный/неактивный цвет.
- `401 unauthorized`.
- `409 conflict` — метка с таким именем уже есть.
- `422 validation_error` — пустое имя после trim, превышение длины,
  `color_id <= 0`.

### 8.4. `PATCH /api/v1/labels/{label_id}`

**operationId:** `labels-update_label`
**Auth:** Bearer
**Ответ:** `200`, `LabelResponse`.

Тело — любое подмножество:

```json
{
  "name": "Очень срочно",
  "color_id": 5
}
```

Поведение:

- Отсутствующее поле не меняется.
- Явный `null` для `name` или `color_id` игнорируется.
- Смена имени проверяет уникальность.
- Смена цвета требует активный цвет.

Ошибки:

- `400 bad_request` — невалидный/неактивный цвет.
- `401 unauthorized`.
- `404 not_found` — метка не найдена.
- `409 conflict` — метка с таким именем уже есть.
- `422 validation_error` — пустое имя после trim, превышение длины,
  `color_id <= 0`.

### 8.5. `DELETE /api/v1/labels/{label_id}`

**operationId:** `labels-delete_label`
**Auth:** Bearer
**Ответ:** `204 No Content`.

Поведение:

- Soft-delete метки.
- Идемпотентно: отсутствующая, уже удалённая или чужая метка всё равно даёт
  `204`.
- Назначения метки на задачах и сериях сохраняются в БД, но удалённая метка
  исчезает из ответов задач и серий.
- Восстановления метки нет.

Ошибки:

- `401 unauthorized`.

---

## 9. Задачи

### 9.1. Модель задачи

```json
{
  "id": 100,
  "series_id": null,
  "occurrence_on": null,
  "is_virtual": false,
  "is_exception": false,
  "project_id": 10,
  "title": "Подготовить отчёт",
  "description": "К понедельнику",
  "priority": "urgent_important",
  "due_date": "2026-11-06",
  "due_time": "15:00:00",
  "all_day": false,
  "timezone": "Europe/Moscow",
  "due_at": "2026-11-06T12:00:00Z",
  "deadline_at": "2026-11-07T15:00:00Z",
  "completed_at": null,
  "reminders_enabled": true,
  "recurrence_locked": false,
  "repeat": null,
  "labels": [
    {
      "id": 3,
      "name": "Срочно"
    }
  ],
  "reminders": [
    {
      "id": 50,
      "kind": "before_due",
      "enabled": true,
      "offset_minutes": 30,
      "interval_days": null,
      "time_of_day": null,
      "timezone": null,
      "next_run_at": "2026-11-06T11:30:00Z"
    }
  ],
  "created_at": "2026-11-05T09:00:00Z",
  "updated_at": "2026-11-05T09:00:00Z"
}
```

Поля:

- `id` — `null` только у виртуального экземпляра серии; у persisted-задачи
  всегда число.
- `series_id` — `null` для разовой задачи; иначе ID серии.
- `occurrence_on` — исходная дата экземпляра на сетке повторения. Для
  persisted-экземпляра серии равна `original_occurrence_on` и не меняется при
  переносе `due_date`. Для разовой задачи — `null`.
- `is_virtual` — `true`, пока для экземпляра нет строки `tasks`.
- `is_exception` — `true`, если у persisted-экземпляра есть локальные
  изменения (`overridden_fields` не пуст).
- `project_id` — `null`, если задача без проекта.
- `priority` — `urgent_important`, `important_not_urgent`,
  `urgent_not_important`, `neither`.
- `due_date` — локальная дата задачи. `due_time` — локальное время без зоны;
  для all-day задачи `null`.
- `timezone` — IANA-зона, в которой считается `due_date`/`due_time`.
- `due_at` — вычисленный абсолютный момент: для timed-задачи — точное время,
  для all-day — конец локального дня.
- `deadline_at` — только у разовой задачи; у повторяющейся всегда `null`.
- `completed_at` — `null`, пока задача не завершена. `outdated` не означает
  `completed`: завершение всегда явное.
- `recurrence_locked` — `true` у задач, отсоединённых от серии через
  «Stop repeating»; повторение у них включить нельзя.
- `repeat` — правило серии (`period`, `interval`, `end`); для разовой задачи
  `null`. Виртуальные экземпляры читают `repeat` из шаблона.
- `labels` — только `id` и `name`; цвета берите из `GET /labels`.
- `reminders` — правила и ближайший слот `next_run_at`. У завершённой задачи
  слоты очищаются (`next_run_at = null`), но правила остаются.
  `interval_days` — поле `scheduled`-напоминания, не расписания задачи.
- `reminders_enabled` — мастер-выключатель доставки.

Виртуальные экземпляры существуют только в ответе: `id = null`,
`is_virtual = true`, `is_exception = false`, `created_at`/`updated_at`
берутся у шаблона. У серии может быть несколько non-deleted задач с одинаковой
`due_date`; дубли на дату разрешены.

### 9.2. `GET /api/v1/tasks`

**operationId:** `tasks-list_tasks`
**Auth:** Bearer
**Назначение:** страница задач с фильтрами, метками и напоминаниями.

Query-параметры:

| Параметр | Тип | По умолчанию | Описание |
| --- | --- | --- | --- |
| `date` | date | — | Локальная дата (`YYYY-MM-DD`); для неё проецируются виртуальные экземпляры |
| `project_ids` | int, повторяемый | — | Ограничить проектами: `?project_ids=1&project_ids=2` |
| `priorities` | enum, повторяемый | — | `?priorities=urgent_important&priorities=neither` |
| `status` | enum | `all` | `all`, `open`, `completed`, `overdue` |
| `recurrence` | enum | `all` | `all`, `one_off`, `recurring` |
| `repeat_period` | enum | — | `day`, `week`, `month`, `year`; фильтр по шаблону |
| `q` | string | — | Поиск подстроки без учёта регистра по `title` и `description` |
| `include_archived_projects` | bool | `false` | Включить задачи архивных проектов |
| `limit` | int | `50` | 1…100 |
| `cursor` | string | — | Курсор следующей страницы |

Ответ `200`:

```json
{
  "items": [
    {
      "id": null,
      "series_id": 7,
      "occurrence_on": "2026-11-06",
      "is_virtual": true,
      "is_exception": false,
      "project_id": 10,
      "title": "Тренировка",
      "description": null,
      "priority": "neither",
      "due_date": "2026-11-06",
      "due_time": "07:30:00",
      "all_day": false,
      "timezone": "Europe/Moscow",
      "due_at": "2026-11-06T04:30:00Z",
      "deadline_at": null,
      "completed_at": null,
      "reminders_enabled": false,
      "recurrence_locked": false,
      "repeat": {
        "period": "week",
        "interval": 1,
        "end": {"type": "never"}
      },
      "labels": [],
      "reminders": [],
      "created_at": "2026-11-05T09:00:00Z",
      "updated_at": "2026-11-05T09:00:00Z"
    }
  ],
  "next_cursor": null
}
```

Семантика фильтров:

- `date` — локальная дата. Возвращаются persisted-задачи с `due_date = date`
  (включая перенесённые через `This task`) и виртуальные экземпляры на эту
  дату, включая прошлые и будущие даты в поддерживаемом диапазоне.
- Без `date` возвращаются persisted-задачи и виртуальные экземпляры на
  горизонте `[today, today + 90]` локальных дней. Горизонт только вычисляется
  и ничего не записывает в БД.
- Завершённые и просроченные экземпляры уже persisted и не дублируются
  виртуальными.
- Исключённые даты и даты, для которых уже есть non-deleted задача серии по
  `original_occurrence_on`, не порождают виртуальный экземпляр.
- Серии архивных/удалённых проектов не порождают виртуальные экземпляры.
- Несколько persisted-задач могут иметь одинаковую `due_date`; это допустимо.
- `project_ids` — OR внутри списка. Несуществующие ID просто ничего не
  находят.
- `priorities` — OR внутри списка.
- `status=open` — `completed_at IS NULL`; включает просроченные задачи.
- `status=completed` — только persisted-задачи с `completed_at IS NOT NULL`.
- `status=overdue` — persisted-задачи
  `completed_at IS NULL AND due_at < now` (строгое `<`) плюс ещё не
  материализованные виртуальные просроченные экземпляры.
- `recurrence=one_off` — `series_id IS NULL`, включая отсоединённые
  locked-задачи; `recurrence=recurring` — `series_id IS NOT NULL` и
  виртуальные экземпляры.
- `repeat_period` — фильтр по шаблону серии; для разовых задач не совпадает.
- `q` — `ILIKE %q%` по `title` или `description`. Пустая строка игнорируется.
  Пробелы и регистр в запросе не нормализуются.
- `include_archived_projects=false` — скрывает задачи, у которых проект в
  архиве. Задачи без проекта при этом видны.
- Порядок: `(due_date, all-day сначала, due_time, source_key)`, где
  `source_key` — `task:{id}` для persisted и `series:{series_id}` для
  виртуального.

Пагинация:

- Курсор привязан к пользователю и к отпечатку фильтров: `date`,
  `include_archived_projects`, отсортированные `priorities`,
  отсортированные `project_ids`, `q`, `recurrence`, `repeat_period`,
  `status`.
- `limit` в отпечаток не входит, но передавайте тот же размер страницы.
- Если изменить фильтры и передать старый курсор — `400 bad_request`
  (`"Invalid pagination cursor"`).
- Курсор длиннее 512 символов или невалидный — `400 bad_request`.
- `next_cursor = null` означает последнюю страницу.

Ошибки:

- `400 bad_request` — невалидный курсор или невалидный сохранённый часовой
  пояс пользователя.
- `401 unauthorized`.

### 9.3. `POST /api/v1/tasks`

**operationId:** `tasks-create_task`
**Auth:** Bearer
**Назначение:** создать разовую задачу или шаблон повторяющейся задачи.
**Ответ:** `201 Created`, `TaskResponse`.

Тело:

```json
{
  "title": "Сдать отчёт",
  "description": "Квартальный",
  "priority": "urgent_important",
  "due_date": "2026-11-15",
  "due_time": "18:00:00",
  "all_day": false,
  "timezone": "Europe/Moscow",
  "deadline_at": "2026-11-16T18:00:00+03:00",
  "project_id": 10,
  "label_ids": [3, 4],
  "reminders_enabled": true,
  "reminders": [
    {
      "kind": "before_due",
      "enabled": true,
      "offset_minutes": 60
    },
    {
      "kind": "scheduled",
      "enabled": true,
      "interval_days": 1,
      "time_of_day": "09:00:00"
    }
  ],
  "repeat": {
    "period": "day",
    "interval": 5,
    "end": {"type": "until", "date": "2026-12-20"}
  }
}
```

| Поле | Тип | Обязательно | Ограничения |
| --- | --- | --- | --- |
| `title` | string | Да | 1…120, обрезается; пустое после trim — `400` |
| `description` | string \| null | Нет | До 5000 |
| `priority` | enum | Нет | По умолчанию `neither` |
| `due_date` | date | Да | В допустимом диапазоне |
| `due_time` | time \| null | Зависит | Обязателен при `all_day=false`; должен отсутствовать при `all_day=true` |
| `all_day` | bool | Нет | По умолчанию `false` |
| `timezone` | string \| null | Нет | IANA-зона; по умолчанию `users.timezone` |
| `deadline_at` | datetime \| null | Нет | Только для разовой задачи; `>= due_at` (для all-day — `>=` начала `due_date`) |
| `project_id` | int \| null | Нет | > 0; проект должен существовать и не быть архивным |
| `label_ids` | int[] | Нет | До 100; все метки должны существовать; дубликаты удаляются |
| `reminders_enabled` | bool | Нет | По умолчанию `false` |
| `reminders` | ReminderInput[] | Нет | Не более одного правила каждого вида |
| `repeat` | object \| null | Нет | Правило повторения; `null`/отсутствие — разовая задача |

Правила `repeat`:

```json
{
  "period": "day | week | month | year",
  "interval": 1,
  "end": {"type": "never"}
}
```

- `period`: `day`, `week`, `month`, `year`. Пресеты — `interval = 1`.
- `interval`: целое `1..99`.
- `end` — один из вариантов:
  - `{"type": "never"}` (по умолчанию, если `end` не передан);
  - `{"type": "after_count", "count": 1..99}` — общее число экземпляров,
    включая первый; `count=1` означает отсутствие будущих экземпляров;
  - `{"type": "until", "date": "YYYY-MM-DD"}` — дата включительно,
    `date >= due_date`.
- Месяцы и годы считаются от якоря `due_date` с прижатием к последнему дню
  месяца; 29 февраля в невисокосный год становится 28 февраля. Прижатие не
  накапливается.

Правила напоминаний:

- `before_due`:
  - обязателен `offset_minutes` (0…525600);
  - `interval_days` и `time_of_day` запрещены;
  - слот = `due_at - offset_minutes`; для all-day — от начала локального дня;
  - если слот уже в прошлом, правило не создаётся (в ответе его не будет).
- `scheduled`:
  - обязательны `interval_days` (1…32767) и `time_of_day` (без зоны);
  - `offset_minutes` запрещён;
  - первое срабатывание — ближайший `time_of_day` после текущего момента; оно
    может быть раньше `due_at` задачи;
  - у экземпляра серии правило одноразовое: после доставки
    `next_run_at = null`, а не сдвигается на следующий интервал;
  - часовой пояс — часовой пояс задачи/серии.
- Доставка идёт в топик `reminder` пользователя; если топик не
  зарегистрирован — в личный чат Telegram-профиля.
- Дубликат `kind` — `422 validation_error`.

Поведение:

- Разовая задача: создаётся строка `tasks`, ответ содержит `id`,
  `series_id = null`, `occurrence_on = null`, `is_virtual = false`,
  `repeat = null`.
- Повторяющаяся задача: создаётся только шаблон `task-series`; строка `tasks`
  не создаётся. Ответ содержит `id = null`, `series_id`,
  `occurrence_on = due_date`, `is_virtual = true`, `is_exception = false`,
  `repeat = {...}`.
- `deadline_at` запрещён при непустом `repeat`.
- `all_day = true` без `due_time` создаёт задачу на весь локальный день;
  `due_at` в ответе — конец этого дня.
- `due_date` может быть в прошлом.
- `reminders_enabled=false` — мастер-выключатель; правила можно сохранить, но
  доставка выполняться не будет.
- Проект в архиве — `400 bad_request`.
- Ответ содержит вычисленные `reminders` с `next_run_at`.

Ошибки:

- `400 bad_request` — пустой `title` после trim, архивный проект,
  `All-day tasks must not include due_time`, `Timed tasks require due_time`,
  `Recurring tasks do not accept a deadline`,
  `Deadline must not be before the task due time`.
- `401 unauthorized`.
- `404 not_found` — проект или метка не найдены.
- `422 validation_error` — нарушения схемы, `due_time` с зоной,
  `deadline_at` без зоны или вне диапазона, `repeat.interval`/`count` вне
  `1..99`, `repeat.end.until < due_date`, невалидные или дублирующиеся
  правила напоминаний, `project_id <= 0`, превышение длины полей.

### 9.4. `GET /api/v1/tasks/{task_id}`

**operationId:** `tasks-read_task`
**Auth:** Bearer
**Ответ:** `200`, `TaskResponse`.

Ошибки:

- `401 unauthorized`.
- `404 not_found` — задача не существует, удалена или принадлежит другому
  пользователю.

### 9.5. `PATCH /api/v1/tasks/{task_id}`

**operationId:** `tasks-update_task`
**Auth:** Bearer
**Назначение:** частичное обновление разовой задачи или экземпляра серии.
**Ответ:** `200`, `TaskResponse`.

Query-параметр `scope`:

- разовая задача (`series_id = null`) — `scope` не нужен;
- экземпляр активной серии — `scope` обязателен: `this` или `all`;
  отсутствие — `400 Edit scope is required for recurring task occurrences`;
  `this_and_following` — `422 validation_error`.

Тело — любое подмножество полей:

```json
{
  "title": "Подготовить квартальный отчёт",
  "description": null,
  "priority": "important_not_urgent",
  "due_date": "2026-11-07",
  "due_time": "10:00:00",
  "all_day": false,
  "timezone": "Europe/Moscow",
  "project_id": null,
  "label_ids": [3],
  "reminders_enabled": true,
  "reminders": [],
  "repeat": null
}
```

| Поле | Тип | Ограничения и поведение |
| --- | --- | --- |
| `title` | string \| null | 1…120; `null`/отсутствие — не менять |
| `description` | string \| null | До 5000; отсутствие — не менять; явный `null` — очистить |
| `priority` | enum \| null | `null`/отсутствие — не менять |
| `due_date` | date \| null | В допустимом диапазоне; `null`/отсутствие — не менять |
| `due_time` | time \| null | Без зоны; `null` допустим только для all-day; отсутствие — не менять |
| `all_day` | bool \| null | `null`/отсутствие — не менять |
| `timezone` | string \| null | Только `scope=all`; у разовой задачи и `this` — `400 Timezone can only be changed for all tasks` |
| `deadline_at` | datetime \| null | Только у разовой задачи; у серии — `400 Recurring tasks do not accept a deadline` |
| `project_id` | int \| null | Отсутствие — не менять; явный `null` — убрать проект; у серии только `scope=all`, иначе `400 Project can only be changed for all tasks` |
| `label_ids` | int[] \| null | Полная замена набора; `null`/отсутствие — не менять; `[]` — очистить; до 100; неизвестная метка — `404` |
| `reminders_enabled` | bool \| null | `null`/отсутствие — не менять |
| `reminders` | ReminderInput[] \| null | Полная замена правил; `null`/отсутствие — не менять; `[]` — очистить; дубликат `kind` — `422` |
| `repeat` | object \| null | Отсутствие — режим не меняется; `null` — Stop repeating (`scope=all`); объект — смена правила |

Важно: явный `null` для `reminders` или `label_ids` означает «не менять», а не
«очистить». Для очистки передавайте `[]`.

`This task` (`scope=this`):

- меняет только выбранную задачу;
- каждое переданное поле записывается в `overridden_fields`;
- шаблон, другие экземпляры и будущие виртуальные задачи не меняются;
- контентные поля: `title`, `description`, `priority`, `label_ids`,
  `reminders_enabled`, `reminders`;
- дату/время (`due_date`, `due_time`, `all_day`) можно менять у любого
  экземпляра, включая будущий, завершённый и просроченный;
- `original_occurrence_on` не меняется, поэтому экземпляр остаётся привязан к
  исходной дате;
- `due_date` может совпадать с датой другой задачи серии — это не конфликт;
- `project_id`, `timezone`, `repeat` и `deadline_at` запрещены (`400`);
- у открытой задачи при смене даты/времени reminder-слоты пересобираются по
  новому `due_at`; прошедшие `before_due` не создаются;
- у завершённой задачи активных доставок не появляется.

`All tasks` (`scope=all`, включая `PATCH /task-series/{id}`):

- обновляет шаблон и применяет каждое изменённое контентное поле ко всем
  non-deleted материализованным задачам серии, включая завершённые и
  просроченные, **кроме** полей из `overridden_fields` этих задач;
- будущие виртуальные экземпляры читают обновлённый шаблон;
- завершённые задачи получают новый контент, но остаются завершёнными;
- `due_date` (якорь сетки повторения), `due_time`, `all_day`, `timezone`,
  `repeat` и `project_id` меняют шаблон и будущие виртуальные экземпляры;
- уже материализованные задачи сохраняют свои даты/время/all-day/timezone и
  абсолютный `due_at`; их даты не пересчитываются. Для локального переноса
  используйте `This task`;
- `materialized_through` сбрасывается в `now`, чтобы не материализовать
  прошлое по новому расписанию;
- если новый `due_date >= truncated_before`, cutoff прижимается к `due_date`;
- смена `timezone` влияет только на будущие виртуальные экземпляры и слоты
  шаблонных напоминаний; материализованные задачи не пересчитываются.

Stop repeating (`scope=all` + `"repeat": null`):

- выбранный виртуальный экземпляр сначала материализуется;
- все non-deleted задачи серии отсоединяются: `series_id = null`,
  `occurrence_on = null`, `overridden_fields = []`,
  `recurrence_locked = true`;
- шаблон soft-delete, шаблонные напоминания отменяются, будущие экземпляры
  больше не генерируются;
- ответ содержит выбранную задачу с `series_id = null`, `repeat = null`,
  `recurrence_locked = true`;
- повторно включить повторение у такой задачи нельзя —
  `400 This task cannot be made recurring again`.

One-off → recurring:

- `repeat` с непустым объектом у разовой задачи создаёт шаблон из снимка
  задачи; задача становится первым материализованным экземпляром;
- `recurrence_locked = true` запрещает преобразование;
- если у задачи остаётся `deadline_at`, возвращается `400`.

Ошибки:

- `400 bad_request` — пустой `title` после trim, архивный проект, отсутствие
  `scope` у экземпляра серии, `timezone`/`project_id`/`repeat` при `this`,
  дедлайн у серии, `All-day tasks must not include due_time`,
  `Timed tasks require due_time`,
  `This task cannot be made recurring again`.
- `401 unauthorized`.
- `404 not_found` — задача, проект, метка или серия не найдены.
- `422 validation_error` — нарушения схемы, `due_time` с зоной,
  `deadline_at` без зоны или вне диапазона, `this_and_following` для правки,
  `repeat.interval`/`count` вне `1..99`, `repeat.end.until < due_date`,
  невалидные или дублирующиеся правила напоминаний, `project_id <= 0`,
  превышение длины полей.

### 9.6. `POST /api/v1/tasks/{task_id}/complete`

**operationId:** `tasks-complete_task`
**Auth:** Bearer
**Тело:** нет.
**Ответ:** `200`, `TaskResponse` с `completed_at != null`.

Поведение:

- Для материализованного экземпляра серии завершение идёт через
  материализатор: строка серии блокируется, повторный вызов идемпотентен.
- Для разовой задачи ставится `completed_at = now`.
- Отменяет `pending`, `failed` и `sending` доставки напоминаний этой задачи.
- Очищает слоты напоминаний (`next_run_at = null`), правила остаются.
- Завершение экземпляра серии не завершает серию.
- Повторное завершение уже завершённой задачи — no-op, дубль не создаётся.
- Завершение не меняет `occurrence_on`, `overridden_fields` или правило
  серии.

Ошибки:

- `401 unauthorized`.
- `404 not_found`.

### 9.7. `POST /api/v1/tasks/{task_id}/uncomplete`

**operationId:** `tasks-uncomplete_task`
**Auth:** Bearer
**Тело:** нет.
**Ответ:** `200`, `TaskResponse` с `completed_at = null`.

Поведение:

- Снимает завершение.
- Пересчитывает слоты напоминаний от текущего времени.
- Пропущенные слоты не догоняются.
- `before_due`, момент которого уже прошёл, остаётся без слота.
- Для завершённой задачи `due_at` сравнивается с текущим моментом: если момент
  срока наступил или уже прошёл, возвращается `400 bad_request`: `message` —
  `Task due date is in the past`, `description` —
  `Нельзя вернуть в работу задачу с прошедшей датой. Сначала измените дату задачи.`
  Правило действует независимо от серии. Будущий момент срока проходит проверку.
- Soft-deleted серия не воссоздаётся: задача остаётся исторической, будущие
  экземпляры не появляются.
- Если задача была отсоединена через Stop repeating, она остаётся разовой и
  сохраняет `recurrence_locked = true`.
- Если задача не была завершена, проверка даты не выполняется.

Ошибки:

- `400 bad_request` — завершённая задача с наступившим или прошедшим моментом
  срока.
- `401 unauthorized`.
- `404 not_found`.

### 9.8. `DELETE /api/v1/tasks/{task_id}`

**operationId:** `tasks-delete_task`
**Auth:** Bearer
**Ответ:** `204 No Content`.

Query-параметр `scope`:

- разовая задача — `scope` отсутствует или `this`; `this_and_following`/`all`
  дают `422 validation_error`;
- экземпляр активной серии — `scope` обязателен:
  `this | this_and_following | all`; отсутствие —
  `400 Deletion scope is required for recurring task occurrences`.

Матрица поведения:

| Scope | Материализованный экземпляр | Виртуальный экземпляр |
| --- | --- | --- |
| `this` | Soft-delete строки, отмена напоминаний/доставок, исключение исходной даты | Исключение даты, строка не создаётся |
| `this_and_following` | Soft-delete выбранной и всех последующих задач по исходной дате; `truncated_before` уменьшается до выбранной даты | `truncated_before` уменьшается до выбранной даты |
| `all` | Soft-delete всех материализованных задач серии и шаблона | Soft-delete шаблона |

Детали:

- `this` использует `original_occurrence_on`, а не текущую `due_date`:
  удаление перенесённой задачи не скрывает обычный экземпляр на новой дате.
- `this_and_following` на первом экземпляре эквивалентен `all`.
- `truncated_before` — постоянная эксклюзивная граница; смена `repeat` её не
  сбрасывает. Если исходная дата не на текущей сетке и не является сохранённой
  историей — `400 Series occurrence date is not on the recurrence grid`.
- `all` скрывает всю историю, включая завершённые и просроченные задачи;
  шаблон остаётся soft-deleted для аудита.
- Для виртуального экземпляра `all` работает и для даты вне сетки, после
  `repeat.end`, после cutoff или исключённой даты.

Ошибки:

- `400 bad_request` — отсутствие `scope` у экземпляра серии или дата усечения
  не на сетке.
- `401 unauthorized`.
- `404 not_found` — задача или её серия не найдены.
- `422 validation_error` — неизвестный `scope` или `this_and_following`/`all`
  для разовой задачи.

### 9.9. `GET /api/v1/tasks/today/progress`

**operationId:** `tasks-read_today_progress`
**Auth:** Bearer
**Назначение:** количество задач на сегодня и выполненных из них.

Ответ `200`:

```json
{
  "total": 5,
  "completed": 2,
  "remaining": 3
}
```

Семантика:

- `total` — persisted-задачи, у которых `due_at` попадает в локальные
  границы дня пользователя (`[начало, конец)` локальной даты), плюс ещё не
  материализованные открытые виртуальные экземпляры на эту локальную дату
  (они считаются по `due_date`).
- `completed` — только persisted-задачи с `completed_at != null`;
  виртуальные экземпляры по определению открыты.
- `remaining` — `total - completed`.
- Если часовой пояс пользователя не задан, используется UTC.
- Soft-deleted задачи не учитываются.

Ошибки:

- `400 bad_request` — невалидный сохранённый часовой пояс пользователя.
- `401 unauthorized`.

---

## 10. Повторяющиеся серии

### 10.1. Модель серии

```json
{
  "id": 7,
  "project_id": 10,
  "title": "Тренировка",
  "description": null,
  "priority": "important_not_urgent",
  "due_date": "2026-11-05",
  "due_time": "07:30:00",
  "all_day": false,
  "timezone": "Europe/Moscow",
  "repeat": {
    "period": "day",
    "interval": 3,
    "end": {"type": "until", "date": "2027-02-02"}
  },
  "truncated_before": null,
  "reminders_enabled": true,
  "labels": [
    {
      "id": 3,
      "name": "Здоровье"
    }
  ],
  "reminders": [
    {
      "id": 70,
      "kind": "before_due",
      "enabled": true,
      "offset_minutes": 15,
      "interval_days": null,
      "time_of_day": null,
      "timezone": null,
      "next_run_at": null
    }
  ],
  "created_at": "2026-11-05T09:00:00Z",
  "updated_at": "2026-11-05T09:00:00Z"
}
```

Поля:

- `project_id`: проект шаблона и всех экземпляров.
- `due_date`: первый локальный день и якорь сетки повторения.
- `due_time`: локальное время без зоны; для all-day серии `null`.
- `all_day`: признак задачи на весь день.
- `timezone`: IANA-зона серии.
- `repeat`: `period` (`day|week|month|year`), `interval` (`1..99`), `end`
  (`never|after_count|until`).
- `truncated_before`: эксклюзивная дата, установленная
  `this_and_following`; `null`, если серия не усечена. Смена `repeat` её не
  сбрасывает.
- `reminders` — шаблоны с `next_run_at = null`; они не доставляются сами по
  себе, а копируются в экземпляры как одноразовые правила.

### 10.2. Как серия превращается в задачи

- При создании серии строки `tasks` не создаются: будущее существует только
  виртуально.
- Без фильтра `date` `GET /tasks` проецирует виртуальные экземпляры на
  горизонт **90 локальных дней** от сегодня. Это только вычисление; в БД
  ничего не пишется.
- С фильтром `date` виртуальные экземпляры проецируются на конкретную дату,
  включая прошлые и будущие даты в поддерживаемом диапазоне.
- Экземпляр материализуется в четырёх случаях: явное завершение, наступление
  просрочки, окно напоминания и правка `This task`.
- Даты считаются от якоря `due_date`; месяцы и годы прижимаются к последнему
  дню месяца, 29 февраля в невисокосный год становится 28 февраля. Прижатие
  не накапливается.
- DST не сдвигает дату сетки: локальное время локализуется в зоне серии.
- Виртуальный экземпляр не генерируется, если для его `occurrence_on` уже
  есть non-deleted задача серии по `original_occurrence_on`, есть запись
  исключения или дата выходит за `repeat.end`/`truncated_before`.
- Серии архивных и удалённых проектов не создают новые строки и виртуальные
  экземпляры. Пока проект в архиве, watermark материализации сдвигается без
  создания строк, поэтому после разархивации не происходит догоняющей
  материализации всех пропущенных экземпляров.
- Экземпляры копируют заголовок, описание, приоритет, проект, метки и
  напоминания серии.
- Изменение расписания влияет на шаблон и будущие виртуальные экземпляры;
  уже материализованные задачи сохраняют свои даты. Прошлое и завершённое не
  переписывается.

### 10.3. `GET /api/v1/task-series`

**operationId:** `task-series-list_series`
**Auth:** Bearer
**Ответ:** `200`.

```json
{
  "items": [
    {
      "id": 7,
      "project_id": 10,
      "title": "Тренировка",
      "description": null,
      "priority": "neither",
      "due_date": "2026-11-05",
      "due_time": "07:30:00",
      "all_day": false,
      "timezone": "Europe/Moscow",
      "repeat": {
        "period": "day",
        "interval": 1,
        "end": {"type": "never"}
      },
      "truncated_before": null,
      "reminders_enabled": false,
      "labels": [],
      "reminders": [],
      "created_at": "2026-11-05T09:00:00Z",
      "updated_at": "2026-11-05T09:00:00Z"
    }
  ]
}
```

Поведение:

- Пагинации нет.
- Порядок — по `id`.
- Возвращаются только неудалённые серии.

Ошибки:

- `401 unauthorized`.

### 10.4. Создание серии

Отдельного `POST /api/v1/task-series` больше нет: маршрут отсутствует.
Повторяющаяся задача создаётся через `POST /api/v1/tasks` с непустым
`repeat` (см. раздел 9.3). Ответ — виртуальный первый экземпляр
(`id = null`, `series_id`, `occurrence_on = due_date`, `is_virtual = true`);
строки `tasks` при создании не появляются.

Чтобы превратить существующую разовую задачу в серию, передайте `repeat` в
`PATCH /api/v1/tasks/{task_id}`. Задача станет первым материализованным
экземпляром; будущие экземпляры будут виртуальными.

### 10.5. `GET /api/v1/task-series/{series_id}`

**operationId:** `task-series-read_series`
**Auth:** Bearer
**Ответ:** `200`, `SeriesResponse`.

Ошибки:

- `401 unauthorized`.
- `404 not_found` — серия не существует, удалена или принадлежит другому
  пользователю.

### 10.6. `PATCH /api/v1/task-series/{series_id}`

**operationId:** `task-series-update_series`
**Auth:** Bearer
**Назначение:** обновить шаблон серии (эквивалент `All tasks`).
**Ответ:** `200`, `SeriesResponse`.

Тело — любое подмножество:

```json
{
  "title": "Тренировка дома",
  "description": null,
  "priority": "neither",
  "due_date": "2026-11-06",
  "due_time": "08:00:00",
  "all_day": false,
  "timezone": "Europe/Moscow",
  "repeat": {
    "period": "week",
    "interval": 1,
    "end": {"type": "after_count", "count": 10}
  },
  "project_id": null,
  "label_ids": [3],
  "reminders_enabled": true,
  "reminders": []
}
```

Поведение:

- Отсутствующее поле не меняется.
- Явный `null` для `description` или `project_id` очищает поле.
- Явный `null` для `title`, `priority`, `due_time`, `all_day`, `timezone`,
  `repeat`, `label_ids`, `reminders_enabled`, `reminders` означает
  «не менять». Явный `"repeat": null` — `422 validation_error`: Stop
  repeating выполняется через `PATCH` задачи/экземпляра со `scope=all`.
- `label_ids` и `reminders` — полная замена; `[]` очищает.
- Контент применяется ко всем non-deleted материализованным задачам серии,
  кроме полей из их `overridden_fields`; завершённые задачи получают новый
  контент, но остаются завершёнными.
- Смена расписания (`due_date`, `due_time`, `all_day`, `timezone`, `repeat`)
  влияет на шаблон и будущие виртуальные экземпляры. Уже материализованные
  задачи сохраняют свои даты и `due_at`; их даты не пересчитываются.
- `materialized_through` сбрасывается в `now`, чтобы не материализовать
  прошлое по новому расписанию.
- Если новый `due_date >= truncated_before`, cutoff прижимается к
  `due_date`.
- `repeat` не сбрасывает `truncated_before`: усечённые даты не воскресают.
- Ответ — серия, а не список задач. После изменения расписания перезапросите
  `GET /tasks`.

Ошибки:

- `400 bad_request` — пустой `title` после trim, архивный проект,
  `All-day tasks must not include due_time`,
  `Timed tasks require due_time`.
- `401 unauthorized`.
- `404 not_found` — серия, проект или метка не найдены.
- `422 validation_error` — нарушения схемы, невалидная IANA-зона,
  `due_time` с зоной, даты вне диапазона, `repeat` явно `null`,
  `repeat.interval`/`count` вне `1..99`, `repeat.end.until < due_date`,
  невалидные или дублирующиеся напоминания, `project_id <= 0`, превышение
  длины полей.

### 10.7. `DELETE /api/v1/task-series/{series_id}`

**operationId:** `task-series-delete_series`
**Auth:** Bearer
**Ответ:** `204 No Content`.

Поведение:

- Эквивалент `DELETE /tasks/{id}?scope=all` для любого экземпляра серии.
- Soft-delete шаблона и всех материализованных задач серии, включая
  завершённые, просроченные и открытые. История скрывается.
- Шаблонные и instance-напоминания отменяются, активные доставки
  отменяются.
- Будущие виртуальные экземпляры больше не генерируются.
- Шаблон остаётся в БД как soft-deleted для аудита; `GET /task-series/{id}`
  возвращает `404`.

Ошибки:

- `401 unauthorized`.
- `404 not_found`.

### 10.8. Экземпляры серии

Базовый путь:
`/api/v1/task-series/{series_id}/occurrences/{occurrence_on}`.

`occurrence_on` — **исходная** дата экземпляра на сетке повторения, а не
текущая `due_date`. Если задача была перенесена через `This task`, она
доступна по исходной дате или по `task_id`; запрос по новой `due_date`
адресует обычный экземпляр этой даты.

| Метод | Путь | Действие |
| --- | --- | --- |
| `GET` | `""` | persisted-задача по `original_occurrence_on`, иначе виртуальный экземпляр |
| `POST` | `/complete` | завершить, при необходимости материализовать |
| `PATCH` | `""` | `scope=this` — локальная правка; `scope=all` — серия; `repeat` только при `all` |
| `DELETE` | `""` | удалить с обязательным `scope` |

**`GET` / `POST .../complete`:**

- `GET` возвращает `TaskResponse`: persisted-экземпляр или виртуальный
  (`id = null`, `is_virtual = true`).
- `POST .../complete` идемпотентен: завершённая строка возвращается повторно;
  открытая persisted-строка завершается; виртуальный экземпляр
  материализуется одной строкой.
- Дата должна быть допустимым экземпляром активной серии, не исключённым и
  не выходящим за `repeat.end`/`truncated_before`, **или** для неё уже должна
  существовать non-deleted задача с таким `original_occurrence_on`.
- Другая дата, исключение или soft-deleted шаблон —
  `404 Task occurrence not found`.

**`PATCH`:**

- `scope` обязателен: `this | all`; отсутствие —
  `400 Edit scope is required for recurring task occurrences`;
  `this_and_following` — `422 validation_error`.
- `scope=this` на виртуальном экземпляре материализует ровно одну строку и
  применяет локальные overrides.
- `scope=all` сначала материализует виртуальный экземпляр, затем обновляет
  шаблон и серию; ответ всегда возвращает эту persisted-задачу, даже если
  расписание изменилось.
- `repeat` и `timezone` допустимы только при `scope=all`;
  `scope=this` с `repeat` — `400 Recurrence can only be changed for all
  tasks`, с `timezone` — `400 Timezone can only be changed for all tasks`.
- `deadline_at` у экземпляра серии — `400 Recurring tasks do not accept a
  deadline`.
- Stop repeating: `scope=all` + `"repeat": null` (см. 9.5).

**`DELETE`:**

- `scope` обязателен: `this | this_and_following | all`; отсутствие —
  `400 Deletion scope is required for recurring task occurrences`.
- `this` использует `original_occurrence_on`; для виртуального экземпляра
  создаётся исключение. Перенесённая задача удаляется по исходной дате и не
  скрывает обычный экземпляр на новой `due_date`.
- `this_and_following` уменьшает `truncated_before` до `original_occurrence_on`
  (никогда не увеличивает); на первом экземпляре эквивалентно `all`. Если
  дата не на текущей сетке — `400 Series occurrence date is not on the
  recurrence grid`.
- `all` работает и для даты вне сетки, после `repeat.end`, после
  `truncated_before` или исключённой даты; требуется только активный шаблон.

Ошибки occurrence-эндпоинтов:

- `400 bad_request` — отсутствующий scope, недопустимая дата, off-grid
  усечение, серийное поле при `This task`.
- `401 unauthorized`.
- `404 not_found` — экземпляр не найден, исключён, off-grid, после cutoff или
  шаблон soft-deleted.
- `422 validation_error` — неизвестный `scope`, `this_and_following` для
  `PATCH`, нарушения схемы.

---

## 11. Health

### 11.1. `GET /health/live`

**operationId:** `health-live`
**Auth:** нет.
**Ответ:** `200 {"status": "ok"}`.

Не обращается к БД и внешним сервисам.

### 11.2. `GET /health/ready`

**operationId:** `health-ready`
**Auth:** нет.

Успех `200`:

```json
{
  "status": "ok",
  "database": "ok"
}
```

Ошибка `503`:

```json
{
  "error": true,
  "code": "database_unavailable",
  "message": "Database is unavailable",
  "description": "База данных временно недоступна",
  "details": {
    "database": "down"
  },
  "request_id": "..."
}
```

Проверяет доступность PostgreSQL через PgBouncer.

---

## 12. Типовые сценарии фронтенда

### 12.1. Запуск Mini App и вход

```text
1. Прочитать Telegram.WebApp.initData.
2. Если initData пустой:
   - показать экран «Откройте приложение через меню бота»;
   - предложить Telegram.WebApp.openTelegramLink('https://t.me/<bot>?startapp=auth').
3. POST /api/v1/auth/telegram {init_data} с credentials: "include".
4. Сохранить access_token в памяти (не в localStorage).
5. Использовать Authorization: Bearer <access_token>.
6. При 401 — POST /api/v1/auth/refresh с credentials: "include".
7. Если refresh вернул 401 — очистить состояние и повторить вход.
```

### 12.2. Загрузка экрана задач

```text
1. GET /api/v1/color-palette
2. GET /api/v1/projects?include_archived=false&limit=100
3. GET /api/v1/labels
4. GET /api/v1/tasks?date=YYYY-MM-DD&status=all&limit=50
5. Если next_cursor != null — повторить с тем же date/фильтрами и cursor.
```

Метки задач содержат только `id` и `name`; цвет ищите в результате шага 3.
Проект задачи — по `project_id` из шага 2.

### 12.3. Создание разовой задачи с напоминанием

```http
POST /api/v1/tasks
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "title": "Позвонить врачу",
  "due_date": "2026-11-06",
  "due_time": "10:00:00",
  "timezone": "Europe/Moscow",
  "project_id": 10,
  "label_ids": [3],
  "reminders_enabled": true,
  "reminders": [
    {"kind": "before_due", "offset_minutes": 60}
  ]
}
```

Если `due_at - 60 минут` уже прошло, правило не создастся, и в ответе
`reminders` будет пустым. Это нормально.

### 12.4. Создание повторяющейся задачи

Вариант A — сразу серия:

```http
POST /api/v1/tasks
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "title": "Зарядка",
  "due_date": "2026-11-06",
  "due_time": "07:00:00",
  "timezone": "Europe/Moscow",
  "reminders_enabled": true,
  "reminders": [
    {"kind": "before_due", "offset_minutes": 10}
  ],
  "repeat": {"period": "day", "interval": 1, "end": {"type": "never"}}
}
```

Ответ — виртуальный первый экземпляр: `id = null`, `series_id` задан,
`occurrence_on = "2026-11-06"`, `is_virtual = true`.

Вариант B — превратить существующую разовую задачу:

```http
PATCH /api/v1/tasks/100
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "repeat": {"period": "day", "interval": 3, "end": {"type": "never"}}
}
```

После создания серии перезапросите `GET /tasks`, чтобы получить виртуальные
экземпляры на горизонте 90 дней.

### 12.5. Завершение и возврат задачи

Виртуальный экземпляр адресуется исходной датой:

```http
POST /api/v1/task-series/7/occurrences/2026-11-06/complete
```

Persisted-задача — по `id`:

```http
POST /api/v1/tasks/100/complete
POST /api/v1/tasks/100/uncomplete
```

Завершение виртуального экземпляра материализует ровно одну строку и
идемпотентно. Завершение экземпляра серии не завершает серию. `uncomplete`
завершённой задачи с моментом срока, который уже наступил или прошёл,
возвращает `400 bad_request` независимо от серии; будущий момент срока
проходит проверку. Soft-deleted серия не воссоздаётся.

### 12.6. `This task` и `All tasks`

Локальная правка одного экземпляра:

```http
PATCH /api/v1/tasks/100?scope=this
Content-Type: application/json

{"title": "Только этот экземпляр"}
```

Правка всей серии:

```http
PATCH /api/v1/tasks/100?scope=all
Content-Type: application/json

{"title": "Вся серия", "project_id": 11}
```

Для виртуального экземпляра:

```http
PATCH /api/v1/task-series/7/occurrences/2026-11-06?scope=this
Content-Type: application/json

{"due_date": "2026-11-08", "due_time": "09:00:00"}
```

Помните:

- `scope` — query-параметр, не поле тела.
- `this` меняет только выбранный экземпляр и пишет поля в
  `overridden_fields`.
- `all` обновляет шаблон и все материализованные задачи, кроме полей,
  переопределённых через `this`.
- `project_id`, `timezone` и `repeat` меняются только через `all`.
- Редактирования `This and following` нет; `this_and_following` допустим
  только для удаления.

Остановка повторения:

```http
PATCH /api/v1/tasks/100?scope=all
Content-Type: application/json

{"repeat": null}
```

После этого шаблон soft-deleted, все задачи серии отсоединены и помечены
`recurrence_locked = true`, будущие экземпляры не появляются.

### 12.7. Смена часового пояса

```http
PATCH /api/v1/auth/me/timezone
Authorization: Bearer <access_token>
Content-Type: application/json

{"timezone": "Europe/Moscow"}
```

После успеха:

- перезапросите `GET /tasks` с `date`;
- пересчитайте отображение локальных дат;
- учтите, что будущие слоты `scheduled`-напоминаний разовых задач считаются по
  новому поясу;
- у существующей серии остаётся её собственный `timezone`; смена профиля
  пользователя не сдвигает серию.

### 12.8. Архивация проекта

```http
POST /api/v1/projects/10/archive
```

После архивации:

- проект исчезает из `GET /projects` по умолчанию;
- его задачи исчезают из `GET /tasks` по умолчанию;
- чтобы показать архив, используйте `include_archived=true` для проектов и
  `include_archived_projects=true` для задач;
- напоминания проекта останавливаются;
- серии проекта поставлены на паузу: новые строки и виртуальные экземпляры
  не создаются, но watermark материализации сдвигается. После разархивации
  материализуются только будущие просрочки, без догоняющей волны.

### 12.9. Удаление

| Что удаляем | Запрос | Что произойдёт |
| --- | --- | --- |
| Метку | `DELETE /labels/{id}` | Soft-delete, всегда `204`, идемпотентно |
| Проект | `DELETE /projects/{id}` | Soft-delete проекта, его задач и серий |
| Разовую задачу | `DELETE /tasks/{id}` | Soft-delete только задачи |
| Один экземпляр серии | `DELETE /tasks/{id}?scope=this` или `DELETE /task-series/{sid}/occurrences/{date}?scope=this` | Soft-delete по исходной дате + исключение; виртуальный экземпляр просто исключается |
| Экземпляр и все последующие | `...?scope=this_and_following` | `truncated_before` уменьшается до исходной даты; выбранная и последующие задачи soft-delete |
| Всю серию | `...?scope=all` или `DELETE /task-series/{id}` | Soft-delete всех задач серии и шаблона; история скрывается |

---

## 13. Частые ошибки интеграции

| Симптом | Причина | Решение |
| --- | --- | --- |
| `401` на всех запросах | Не передан `Authorization` или истёк access | Обновить токен через `/auth/refresh` |
| `401` на `/auth/refresh` | Cookie не отправляется | Включить `credentials: "include"`; проверить `SameSite`/`Secure`/домен |
| `403 forbidden` на login/refresh/logout | `Origin` не в `CORS_ORIGINS` | Добавить публичный origin фронтенда в `CORS_ORIGINS` |
| `422` на `due_time` | Передан часовой пояс или время отсутствует у timed-задачи | Передавать `07:30:00` без зоны; для all-day использовать `all_day: true` и `due_time: null` |
| `400 Timed tasks require due_time` | Timed-задача без `due_time` | Передать `due_time` или `all_day: true` |
| `400 Edit scope is required...` | `PATCH` экземпляра серии без `scope` | Передать `?scope=this` или `?scope=all` |
| `400 Deletion scope is required...` | `DELETE` экземпляра серии без `scope` | Передать `?scope=this`, `this_and_following` или `all` |
| `422` на `scope=this_and_following` в `PATCH` | Редактирование «This and following» не поддерживается | Использовать `this` или `all`; `this_and_following` только для удаления |
| `400 ... can only be changed for all tasks` | `repeat`/`project_id`/`timezone` переданы со `scope=this` | Повторить запрос со `scope=all` |
| `400 Invalid pagination cursor` | Курсор передан с другими фильтрами, чужой или повреждён | Передавать курсор с теми же фильтрами и тому же пользователю |
| `400 Task due date is in the past` | `uncomplete` завершённой задачи, у которой момент `due_at` уже наступил или прошёл | Изменить `due_date`/`due_time` на будущий момент |
| `404` на чужой/удалённый ID | Ресурс принадлежит другому пользователю или удалён | Это ожидаемое поведение, не `403` |
| `409` при создании проекта/метки | Дубликат имени без учёта регистра | Выбрать другое имя |
| `409` при unarchive | Имя занято активным проектом | Переименовать активный проект или архивный |
| `429` | Превышен rate limit | Подождать `Retry-After` |
| `413` | Тело больше 1 МиБ | Уменьшить payload |

---

## 14. Что важно помнить про часовые пояса

- У пользователя есть профильный `timezone` (по умолчанию `UTC`).
- Он влияет на:
  - локальную дату «сегодня» и горизонт 90 дней в `GET /tasks` без `date`;
  - локальные слоты `scheduled`-напоминаний разовых задач;
  - значение `timezone` новой задачи, если поле не передано.
- У серии есть **свой** `timezone`. Он влияет на:
  - локальные `due_date`/`due_time` экземпляров;
  - вычисление сетки повторения;
  - шаблонные `scheduled`-напоминания серии;
  - материализованные экземпляры, которые сохраняют `timezone` шаблона на
    момент материализации.
- `This task` не меняет `timezone`; `All tasks` меняет зону только у шаблона
  и будущих виртуальных экземпляров. Материализованные задачи сохраняют свою
  зону.
- `due_at` задачи — вычисленный абсолютный момент с offset. Сервер хранит его
  как UTC.
- Для отображения «сегодня/просрочено» на клиенте используйте часовой пояс
  пользователя или задачи, а не браузера, если они могут различаться.

---

## 15. Ограничения текущего API

- Нет публичных эндпоинтов для создания/редактирования палитры цветов.
- Нет эндпоинта истории доставок напоминаний.
- Нет пагинации у `/labels` и `/task-series`.
- `POST /task-series` удалён: создание только через `POST /tasks`.
- Редактирования `This and following` нет; `this_and_following` доступен
  только для удаления.
- `project_id`, `timezone` и `repeat` меняются только через `All tasks` /
  шаблон; `This task` возвращает `400`, а не игнорирует поле.
- Даты уже материализованных задач не пересчитываются при смене расписания;
  для переноса одного экземпляра используйте `This task`.
- Горизонт чтения будущих виртуальных экземпляров — 90 локальных дней;
  фильтр `date` позволяет читать конкретную дату за пределами горизонта.
- `TaskResponse` не содержит объект проекта и цвет меток; их нужно брать из
  списков проектов и меток.
- Удаление ресурсов в основном soft-delete; восстановления через API нет.
- `PATCH` не поддерживает частичное обновление вложенных коллекций:
  `label_ids` и `reminders` заменяются целиком.
- Явный `null` для коллекций `label_ids`/`reminders` означает «не менять»;
  для очистки нужен пустой массив.
- Повторное удаление проекта, задачи или серии даёт `404`; повторное удаление
  метки — `204`.

## 16. Топики пользователя

Бот создаёт форумный топик в Telegram и регистрирует его в backend.
Backend не вызывает `createForumTopic`.

- `POST /api/v1/topics` — сохранить топик; тело содержит `name`
  (`reminder`, `finance`, `support`, `tasks`, `workspaces`), `chat_id`,
  `message_thread_id` и опциональные `icon_color` / `icon_custom_emoji_id`.
- `GET /api/v1/topics` — вернуть топики текущего пользователя,
  упорядоченные по `(name, id)`.
- Повторный `name` для того же пользователя или уже зарегистрированный
  Telegram-тред (`chat_id`, `message_thread_id`) возвращает `409 conflict`.
- `chat_id` может быть отрицательным для супергрупп; `message_thread_id`
  всегда больше нуля.
- `icon_color` принимает одно из шести значений Bot API: `7322096` (blue),
  `16766590` (yellow), `13338331` (purple), `9367192` (green), `16749490`
  (pink), `16478047` (red).
- `icon_custom_emoji_id` — строка из ASCII-цифр длиной от 1 до 32 символов.
- `POST` без Telegram-профиля у пользователя возвращает `401`, некорректные
  поля — `422`.
- `telegram_profile_id` определяется сервером по текущему пользователю.
