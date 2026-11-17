# Milly Backend

Production-скелет backend-сервиса Milly: FastAPI, асинхронный SQLAlchemy 2
(asyncpg), Alembic, PostgreSQL за PgBouncer, NATS JetStream + taskiq для
фоновых задач, Redis как result backend и structlog для логирования.
Приложение и инфраструктура запускаются через Docker Compose.

Подробное руководство по API для frontend-агента — в `docs/api.md`;
машиночитаемая схема — `GET /openapi.json` при включённых docs.

## Структура

```text
backend/
├── alembic/                 # env.py и ревизии Alembic
├── src/backend/
│   ├── main.py              # app factory, lifespan, middleware
│   ├── api/                 # роутеры, зависимости и Pydantic-схемы
│   │   ├── errors/          # схемы, нормализация валидации, маппинг,
│   │   │                    # обработчики, middleware, OpenAPI-класс роутов
│   │   └── routes/          # health, auth, palette, projects, labels,
│   │                        # tasks, task-series
│   ├── application/         # use cases и порты (без FastAPI/SQLAlchemy)
│   │   ├── auth/
│   │   ├── ports/
│   │   └── task_management/
│   ├── domain/              # сущности, enum'ы, DTO и доменные правила
│   │   ├── auth/
│   │   └── task_management/
│   ├── infrastructure/      # SQLAlchemy-адаптеры, JWT, initData, Telegram
│   ├── composition/         # выбор concrete-адаптеров и сборка сервисов
│   ├── admin/               # SQLAdmin: вьюхи, вход, монтирование
│   ├── auth/                # compatibility-шимы старого auth-слоя
│   ├── core/                # настройки, логирование, middleware
│   │   └── errors.py        # коды ошибок и исключения
│   ├── db/                  # engine/session, declarative base, readiness
│   ├── models/              # ORM: auth и управление задачами
│   ├── task_management/     # compatibility-реэкспорты domain/application
│   └── tasks/               # broker, worker, scheduler, материализация и доставка
├── tests/                   # unit-тесты без инфраструктуры
├── compose.yml              # production-подобный стек
├── compose.override.yml     # dev-режим (подхватывается автоматически)
├── Dockerfile               # multi-stage: builder → dev / runtime
└── .env.example             # шаблон локального окружения
```

Слои направлены внутрь: `domain <- application <- infrastructure/api/tasks/admin`;
`composition` выбирает concrete-адаптеры, а `main.py` собирает приложение.
`domain` и `application` не импортируют FastAPI, Starlette, SQLAlchemy,
Taskiq, ORM-модели и внешние слои; `application` зависит только от портов,
`domain` и общего ядра ошибок; `api` не импортирует `backend.models` и
concrete `backend.infrastructure`; `infrastructure` не импортирует
`composition`.
Модули `auth/` и `task_management/` — тонкие `registry`-style
compatibility-реэкспорты новых слоёв: только импорты и `__all__`, без
собственной реализации. Мёртвый composite legacy-фасад
(`application/ports/legacy.py`,
`infrastructure/persistence/sqlalchemy/legacy.py`,
`task_management/{ports,repository}.py`) удалён.
Контракты слоёв и правила зависимостей —
в `docs/superpowers/specs/2026-11-10-clean-architecture-refactor-design.md`.

## Быстрый старт

Требуется Docker с Compose. Из каталога `backend/`:

```bash
cp -n .env.example .env   # -n сохраняет уже существующий .env
docker compose up -d --build --wait
curl -fsS http://localhost:8000/health/live
```

`cp -n` не перезаписывает существующий `.env` (например, с локальными
`PROVIDER_*`). `.env` не коммитится.

## Dev и production-подобный режимы

- **Dev** — `docker compose up -d --build`. Автоматически применяется
  `compose.override.yml`: API/worker/scheduler собираются из target `dev`,
  исходники и `alembic/` монтируются в контейнеры, API работает с
  `--reload`, включены `/docs`, console-логи и опубликованы порты
  `8000`, `5432`, `6432`, `4222`, `8222`, `6380` (Redis).
- **Production-подобный** — `docker compose -f compose.yml up -d --build`.
  Используется только базовый файл: runtime-образ под non-root, docs
  отключены, логи JSON, наружу опубликован только `8000`. One-shot
  сервис `migrate` применяет миграции до запуска API, worker и scheduler.
- Остановка: `docker compose down` или
  `docker compose -f compose.yml down`. Флаг `-v` удаляет volumes с
  данными PostgreSQL, NATS и Redis.

## Health

- `GET /health/live` — liveness процесса, не обращается к зависимостям:
  `200 {"status": "ok"}`.
- `GET /health/ready` — readiness с проверкой PostgreSQL через PgBouncer:

  ```text
  GET /health/ready — 200 {"status": "ok", "database": "ok"} либо
  503 {"error": true, "code": "database_unavailable", "message": "Database is unavailable",
       "description": "База данных временно недоступна",
       "details": {"database": "down"}, "request_id": "<id>"}
  ```
- Docker healthcheck API использует `/health/ready`.

## Ошибки API

Все ошибки API возвращаются в едином плоском конверте: неизвестные маршруты,
ошибки middleware и проверки Host, readiness, SQLAlchemy и Taskiq используют
одну и ту же схему.

```json
{
  "error": true,
  "code": "validation_error",
  "message": "Request validation failed",
  "description": "Проверьте правильность заполнения полей",
  "details": {
    "fields": [
      {
        "field": "body.value",
        "code": "invalid_type",
        "description": "Некорректный тип значения"
      }
    ]
  },
  "request_id": "<id>"
}
```

- `error` — всегда `true`;
- `code` — стабильный машиночитаемый код ошибки;
- `message` — техническое сообщение на английском для логов и разработчиков;
- `description` — описание для клиента на русском;
- `details` — необязательные структурированные детали; поле отсутствует, если
  деталей нет;
- `request_id` — идентификатор запроса, совпадает с заголовком `X-Request-ID`.

Ошибки валидации возвращают `422`; нормализованные ошибки полей находятся в
`details.fields`, каждый элемент содержит `field` (путь с точками), `code` и
русскоязычный `description`. Некорректный JSON возвращает `400` с кодом
`bad_request`.

Коды полей: `required`, `invalid_type`, `invalid_format`, `too_short`,
`too_long`, `out_of_range`, `invalid_value`, `invalid_json`. Входные
значения и сообщения Pydantic в ответ не попадают.

В production ответ `500` никогда не содержит `details`. Для диагностики
используйте `request_id`: это ключ поддержки, по которому находятся связанные
записи в логах. В debug-режиме `details` может содержать тип и сообщение
исключения.

Единственное документированное исключение из конверта — отклонённый CORS
preflight: `CORSMiddleware` отвечает plain-text `400` (`Disallowed CORS
origin`) до рендеринга ошибок. Это протокольный handshake браузера, и
прикладной JS не читает его тело; поведение закреплено тестом.

Стабильные коды ошибок:

| `code` | HTTP | Значение |
| --- | --- | --- |
| `bad_request` | 400 | некорректный запрос, включая malformed JSON |
| `validation_error` | 422 | ошибка валидации полей |
| `unauthorized` | 401 | требуется авторизация |
| `forbidden` | 403 | недостаточно прав |
| `not_found` | 404 | ресурс не найден |
| `method_not_allowed` | 405 | метод не поддерживается |
| `conflict` | 409 | конфликт с текущим состоянием |
| `payload_too_large` | 413 | слишком большой запрос |
| `unsupported_media_type` | 415 | неподдерживаемый тип содержимого |
| `rate_limited` | 429 | слишком много запросов |
| `internal_error` | 500 | внутренняя ошибка сервера |
| `not_implemented` | 501 | функция не реализована |
| `auth_not_configured` | 503 | не заданы обязательные настройки аутентификации |
| `service_unavailable` | 503 | сервис временно недоступен |
| `database_unavailable` | 503 | база данных временно недоступна |
| `task_enqueue_failed` | 503 | не удалось поставить задачу в очередь |
| `http_error` | исходный | прочий HTTP-статус без отдельного кода |

В OpenAPI для каждой операции документируется схема `ErrorResponse` для
ответов `400`, `404`, `422`, `500` и `503`; для `422` больше не используется
`HTTPValidationError`. Если операция возвращает специфичные ошибки (`401`,
`403`, `409`, `503` и т.п.), они документируются отдельно: статус берётся из
`ERROR_SPECS`, а описание начинается с машинного `code` и поясняет, когда
именно операция его возвращает. Например, для `POST /api/v1/auth/telegram`
`403` описан как `forbidden`, а `503` — как `auth_not_configured`.

## Аутентификация Telegram Mini App

Вход выполняется по подписанным данным запуска Mini App
(`Telegram.WebApp.initData`). Backend проверяет HMAC-SHA256 с секретом,
производным от bot token, свежесть `auth_date` и отсутствие `is_bot=true`.
`initDataUnsafe` не доверяется и для авторизации не используется; сырые init
data и токены не логируются.

Flow:

1. `POST /api/v1/auth/telegram` с `{"init_data": "<raw initData>"}` —
   валидирует данные, создаёт или обновляет `User` и `TelegramProfile` и
   возвращает access-токен. Refresh-токен приходит только в HttpOnly-cookie.
2. Access-токен (JWT HS256, TTL 900 секунд плюс 30-секундный leeway при
   проверке — фактически около 15 минут) клиент хранит только в памяти и
   передаёт в `Authorization: Bearer`.
3. `POST /api/v1/auth/refresh` без тела — читает refresh из cookie, ротирует
   его и возвращает новый access; cookie перезаписывается.
4. `POST /api/v1/auth/logout` без тела — отзывает семейство refresh-токенов и
   очищает cookie; ответ `204`.
5. `GET /api/v1/auth/me` с `Authorization: Bearer <access>` — возвращает
   пользователя с Telegram-профилем.

```text
POST /api/v1/auth/telegram
{"init_data": "query_id=...&user=...&auth_date=...&hash=..."}
200 {"access_token": "<jwt>", "token_type": "bearer", "expires_in": 900,
     "user": {"id": 1, "created_at": "...", "telegram_profile": {"..."}}}

POST /api/v1/auth/refresh
200 {"access_token": "<jwt>", "token_type": "bearer", "expires_in": 900}
Set-Cookie: milly_refresh=<opaque>; HttpOnly; Secure; SameSite=Lax;
            Path=/api/v1/auth; Max-Age=2592000

POST /api/v1/auth/logout
204

GET /api/v1/auth/me
Authorization: Bearer <jwt>
200 {"id": 1, "created_at": "...",
     "telegram_profile": {"telegram_id": 123, "first_name": "Ivan", "..."}}
```

Refresh-токен непрозрачный; в БД хранится только его SHA-256 хеш. Cookie
имеет параметры:

| Параметр | Значение |
| --- | --- |
| Имя | `AUTH_REFRESH_COOKIE_NAME` (по умолчанию `milly_refresh`) |
| `HttpOnly` | да, JavaScript не может прочитать refresh |
| `Secure` | `AUTH_REFRESH_COOKIE_SECURE`; `true` в production |
| `SameSite` | `AUTH_REFRESH_COOKIE_SAMESITE`, по умолчанию `lax` |
| `Path` | `"{API_V1_STR}/auth"` |
| `Max-Age` | `AUTH_REFRESH_TTL_SECONDS` (30 дней) |

Refresh строго ротируется: повтор старого токена вне 30-секундного
grace-окна отзывает всё семейство. Ошибки refresh не очищают cookie, logout
очищает. Access после logout не отзывается мгновенно и остаётся валидным до
`exp` — около 15 минут (900 секунд TTL плюс 30-секундный leeway).

Контракт рассчитан на same-site (или same-origin) frontend и API.
`SameSite=None` в production не поддерживается: validation отклоняет
`AUTH_REFRESH_COOKIE_SAMESITE=none`. `Origin` login/refresh/logout
проверяется по origin самого API и `CORS_ORIGINS`. Если TLS завершается на
reverse proxy, ASGI-схема запроса может быть `http`, а Origin браузера —
`https://...`; в этом случае публичный origin frontend/API обязан быть явно
добавлен в `CORS_ORIGINS` (либо на прокси настраивается доверие
forwarded-заголовкам и соответствующая настройка приложения). Приложение не
доверяет неверифицированным `X-Forwarded-*` при проверке Origin.

Если Mini App открыт кнопкой-клавиатурой, `initData` может быть пустым;
авторизоваться по пустым или неподписанным данным нельзя. Клиент показывает
экран «Откройте приложение через меню бота» и вызывает
`Telegram.WebApp.openTelegramLink('https://t.me/<bot>?startapp=auth')`, чтобы
открыть Main Mini App с валидным `initData`. Для клиентов без Main Mini App
используется inline-кнопка `web_app` от бота.

Переменные окружения: `TELEGRAM_BOT_TOKEN`,
`TELEGRAM_INIT_DATA_MAX_AGE_SECONDS` (3600),
`TELEGRAM_INIT_DATA_MAX_FUTURE_SKEW_SECONDS` (60), `AUTH_JWT_SECRET`,
`AUTH_JWT_ISSUER` (`milly`), `AUTH_JWT_LEEWAY_SECONDS` (30),
`AUTH_ACCESS_TTL_SECONDS` (900), `AUTH_REFRESH_TTL_SECONDS` (2592000),
`AUTH_REFRESH_REUSE_GRACE_SECONDS` (30), `AUTH_REFRESH_COOKIE_NAME`,
`AUTH_REFRESH_COOKIE_SECURE`, `AUTH_REFRESH_COOKIE_SAMESITE`.

В production `TELEGRAM_BOT_TOKEN` и `AUTH_JWT_SECRET` обязательны. Validation
отклоняет токен без `:`, секрет короче 32 символов или содержащий
`change-me`, `AUTH_REFRESH_COOKIE_SECURE=false` и
`AUTH_REFRESH_COOKIE_SAMESITE=none`. Реальные значения не коммитятся: их
задают через окружение или secret manager.

## Аутентификация запросов бота

Бот использует те же защищённые пути, что и frontend, но вместо Bearer JWT
отправляет HMAC-подпись:

| Заголовок | Значение |
| --- | --- |
| `X-Bot-Telegram-Id` | Telegram ID пользователя |
| `X-Bot-Timestamp` | Unix seconds |
| `X-Bot-Nonce` | Одноразовый `[A-Za-z0-9_-]{16,64}` |
| `X-Bot-Signature` | `v1=<HMAC-SHA256 hex>` |

Каноническая строка: `v1\nMETHOD\nRAW_PATH\nRAW_QUERY\nTELEGRAM_ID\nTIMESTAMP\nNONCE\nSHA256(body)`.
Подпись — HMAC-SHA256 от этой строки. Timestamp проверяется с окном
`BOT_HMAC_CLOCK_SKEW_SECONDS`, nonce хранится в Redis.

`BOT_HMAC_SECRET` должен совпадать с `BACKEND_HMAC_SECRET` в боте. Пустой
секрет выключает bot-auth. Секрет не должен совпадать с `AUTH_JWT_SECRET`
или `TELEGRAM_BOT_TOKEN`. В production заданный `BOT_HMAC_SECRET` должен
быть не короче 32 символов (после обрезки пробелов по краям) и не содержать
`change-me` без учёта регистра; проверки длины, `change-me` и несовпадения
с другими секретами выполняются только в production, и при нарушении
backend не стартует.

IP бота исключается из общего rate limit через
`RATE_LIMIT_EXEMPT_NETWORKS` (JSON-список IP/CIDR). Код не доверяет
`X-Forwarded-For`: API должен видеть реальный source IP. Если перед API
стоит reverse proxy, нужен отдельный trusted-proxy механизм либо в
исключения попадает IP прокси. HMAC не заменяет TLS.

Ошибки bot-auth используют общий конверт: битые, просроченные или неверно
подписанные заголовки, повтор nonce и неизвестный `telegram_id` (пользователь
не создаётся) возвращают `401 unauthorized` с `WWW-Authenticate: HMAC`.
Незаданный `BOT_HMAC_SECRET` даёт `503 auth_not_configured`, недоступный
Redis nonce-store — `503 service_unavailable`. Запрос без bot-заголовков
по-прежнему получает Bearer-челлендж; одновременная передача Bearer и
bot-заголовков отклоняется как `401 unauthorized`.

Обычные защищённые bot-роуты по-прежнему требуют существующего пользователя;
для первой регистрации используется `POST /api/v1/bot/registrations`, который
проверяет ту же HMAC-подпись, но не требует строки пользователя.

## Управление задачами

Все маршруты находятся под `API_V1_STR` (по умолчанию `/api/v1`). Frontend
аутентифицируется access-токеном в `Authorization: Bearer`, бот — заголовками
HMAC (см. [«Аутентификация запросов бота»](#аутентификация-запросов-бота)).
Ошибки используют общий конверт из раздела «Ошибки API». Часовой пояс
пользователя, по которому считаются локальные дни и слоты
`scheduled`-напоминаний, хранится в профиле:

```text
PATCH /api/v1/auth/me/timezone
{"timezone": "Europe/Moscow"}
200 {... "timezone": "Europe/Moscow" ...}
```

### Палитра

`GET /api/v1/color-palette` возвращает только активные цвета, упорядоченные по
`sort_order` и `id`. Проекты и метки хранят `color_id` и продолжают отдавать
выбранный цвет даже после деактивации записи палитры. Деактивировать или
удалить последний активный цвет нельзя (`409 conflict`); это правило
проверяется в SQLAdmin-вьюхе и API-сервисе, а не ограничением БД.

### Проекты

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/api/v1/projects?include_archived=false` | список проектов с прогрессом и цветом |
| `POST` | `/api/v1/projects` | создать проект (`201`) |
| `GET` | `/api/v1/projects/{project_id}` | один проект |
| `PATCH` | `/api/v1/projects/{project_id}` | частично обновить |
| `POST` | `/api/v1/projects/{project_id}/archive` | архивировать |
| `POST` | `/api/v1/projects/{project_id}/unarchive` | вернуть из архива |
| `DELETE` | `/api/v1/projects/{project_id}` | soft-delete (`204`) |

Архив скрывает проект из списков по умолчанию, ставит на паузу
материализацию его серий и доставку напоминаний. Unarchive заново рассчитывает
будущие слоты от текущего времени без догоняющих отправок. Удаление помечает
проект, его серии и задачи удалёнными и отменяет активные доставки.

### Метки

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/api/v1/labels` | список меток с цветом |
| `POST` | `/api/v1/labels` | создать метку (`201`) |
| `PATCH` | `/api/v1/labels/{label_id}` | частично обновить |
| `DELETE` | `/api/v1/labels/{label_id}` | soft-delete, идемпотентно (`204`) |

### Задачи

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/api/v1/tasks` | список задач и виртуальных экземпляров |
| `GET` | `/api/v1/tasks/today/progress` | количество задач на сегодня и выполненных |
| `POST` | `/api/v1/tasks` | создать разовую задачу или шаблон повторяющейся (`201`) |
| `GET` | `/api/v1/tasks/{task_id}` | одна persisted-задача |
| `PATCH` | `/api/v1/tasks/{task_id}` | частично обновить (`scope` для серии) |
| `POST` | `/api/v1/tasks/{task_id}/complete` | завершить persisted-задачу |
| `POST` | `/api/v1/tasks/{task_id}/uncomplete` | вернуть в работу |
| `DELETE` | `/api/v1/tasks/{task_id}` | удалить (`204`, `scope` для серии) |

Фильтры списка: `date` (локальная дата), `project_ids`, `priorities`,
`status` (`all`, `open`, `completed`, `overdue`), `recurrence`
(`all`, `one_off`, `recurring`), `repeat_period` (`day`, `week`, `month`,
`year`), `q` и `include_archived_projects`. Повторяемые параметры передаются
несколько раз, например
`?project_ids=1&project_ids=2&priorities=urgent_important`.

Без `date` список объединяет persisted-задачи и виртуальные экземпляры серий
на горизонте 90 локальных дней; с `date` — на конкретную дату. В ответе задача
содержит `repeat`, `occurrence_on`, `is_virtual` и `is_exception`.
Виртуальный экземпляр имеет `id = null`; у серии может быть несколько задач с
одинаковой `due_date`.

### Пагинация

`GET /api/v1/tasks` и `GET /api/v1/projects` возвращают страницу в формате
`{"items": [...], "next_cursor": "<opaque>"}`. По умолчанию `limit=50`,
максимум — `100`. Если `next_cursor` не `null`, передайте его в параметр
`cursor` вместе с теми же фильтрами, что и на предыдущей странице:
`include_archived` для проектов и `date`, `project_ids`, `priorities`,
`status`, `recurrence`, `repeat_period`, `q`, `include_archived_projects`
для задач. Курсор привязан к пользователю и набору фильтров; изменение
фильтров делает его недействительным (`400`).

### Завершение и возврат

Завершение виртуального экземпляра выполняется через occurrence-эндпоинт и
материализует ровно одну строку; завершение persisted-задачи — через
`POST /tasks/{id}/complete`. Оба варианта идемпотентны, завершение экземпляра
серии не завершает серию и не меняет `occurrence_on`, `overridden_fields` или
правило серии. Просрочка (`outdated`) не завершает задачу автоматически.

- `uncomplete` завершённой задачи с моментом срока, который уже наступил или
  прошёл, возвращает `400 bad_request` и требует изменить дату. Правило
  действует независимо от серии; будущий момент срока проходит проверку.
- Soft-deleted серия не воссоздаётся. Задача остаётся исторической, будущие
  экземпляры не появляются. Задача, отсоединённая через Stop repeating,
  остаётся разовой и сохраняет `recurrence_locked = true`.

### Повторяющиеся задачи

Повторяющаяся задача — это шаблон `task-series` и виртуальные экземпляры.
Создание выполняется только через `POST /api/v1/tasks` с объектом `repeat`;
отдельного `POST /api/v1/task-series` больше нет.

```json
{
  "title": "Зарядка",
  "due_date": "2026-11-06",
  "due_time": "07:00:00",
  "timezone": "Europe/Moscow",
  "repeat": {
    "period": "week",
    "interval": 1,
    "end": {"type": "never"}
  }
}
```

- `period`: `day`, `week`, `month`, `year`; `interval`: `1..99`.
- `end`: `{"type": "never"}`, `{"type": "after_count", "count": 1..99}` или
  `{"type": "until", "date": "YYYY-MM-DD"}` (дата включительно).
- При создании строки `tasks` не появляются. Будущее вычисляется на 90
  локальных дней вперёд и материализуется только при завершении, просрочке,
  окне напоминания или правке `This task`.
- Месяцы и годы считаются от якоря `due_date` с прижатием к последнему дню
  месяца; 29 февраля в невисокосный год становится 28 февраля.
- Серии архивных и удалённых проектов поставлены на паузу: новые строки и
  виртуальные экземпляры не создаются. После разархивации материализуются
  только будущие просрочки, без догоняющей волны.

Occurrence-эндпоинты адресуют экземпляр по **исходной** дате
`occurrence_on`, а не по текущей `due_date`:

| Метод | Путь |
| --- | --- |
| `GET` | `/api/v1/task-series/{series_id}/occurrences/{occurrence_on}` |
| `POST` | `/api/v1/task-series/{series_id}/occurrences/{occurrence_on}/complete` |
| `PATCH` | `/api/v1/task-series/{series_id}/occurrences/{occurrence_on}?scope=this\|all` |
| `DELETE` | `/api/v1/task-series/{series_id}/occurrences/{occurrence_on}?scope=this\|this_and_following\|all` |

Если задача перенесена через `This task`, она остаётся доступной по исходной
дате или по `task_id`; запрос по новой `due_date` адресует обычный экземпляр
этой даты.

Шаблон серии читается и правится через `GET /api/v1/task-series`,
`GET /api/v1/task-series/{series_id}`,
`PATCH /api/v1/task-series/{series_id}` (эквивалент `All tasks`) и
`DELETE /api/v1/task-series/{series_id}` (эквивалент `scope=all`).
`SeriesResponse` содержит `project_id`, `repeat` и `truncated_before`.

### `This task` и `All tasks`

`PATCH /api/v1/tasks/{task_id}` и `PATCH` occurrence-эндпоинта принимают
query-параметр `scope` (не поле тела):

- `this` — меняет только выбранный экземпляр; контент и/или
  `due_date`/`due_time`/`all_day` записываются в `overridden_fields`;
- `all` — обновляет шаблон и все non-deleted материализованные задачи серии,
  кроме полей из их `overridden_fields`; будущие виртуальные экземпляры
  читают обновлённый шаблон.

`project_id`, `timezone` и `repeat` меняются только через `scope=all`;
`this` с этими полями возвращает `400 ... can only be changed for all tasks`.
Редактирования `This and following` нет: `this_and_following` в `PATCH` —
`422`; это значение допустимо только для удаления.

Смена расписания через `all` двигает шаблон и будущие виртуальные экземпляры,
но не пересчитывает `due_date` уже материализованных задач. Для локального
переноса используйте `This task`; новая дата может совпадать с датой другой
задачи серии.

### Остановка повторения и удаление

Stop repeating — `PATCH` задачи или экземпляра со `scope=all` и
`"repeat": null`. Все задачи серии отсоединяются (`series_id = null`,
`overridden_fields = []`), получают `recurrence_locked = true`, шаблон
soft-delete, будущие экземпляры исчезают. Повторно сделать такую задачу
повторяющейся нельзя (`400 This task cannot be made recurring again`).

`DELETE` экземпляра серии требует `scope`:

| Scope | Поведение |
| --- | --- |
| `this` | Soft-delete по исходной дате + исключение; виртуальный экземпляр просто исключается |
| `this_and_following` | Постоянный `truncated_before` уменьшается до исходной даты; выбранная и последующие задачи soft-delete |
| `all` | Soft-delete всех материализованных задач серии и шаблона; история скрывается |

`DELETE /api/v1/task-series/{series_id}` эквивалентен `scope=all`. Смена
`repeat` не сбрасывает `truncated_before`: удалённые даты не воскресают.
Для разовой задачи `scope` отсутствует или равен `this`; другие значения —
`422 validation_error`.

### Напоминания

Поддерживаются правила `before_due` (`offset_minutes`) и `scheduled`
(`interval_days` и `time_of_day`); на задачу или серию допускается не более
одного правила каждого вида. `interval_days` здесь — поле напоминания, а не
расписания задачи. Первое `scheduled`-напоминание начинается с ближайшего
`time_of_day` после текущего момента и может быть раньше срока задачи.
Экземпляры серии получают одноразовые копии шаблонных правил: после доставки
`next_run_at = null`, а не сдвигается на следующий интервал. `scheduled`-
напоминание серии срабатывает только на датах экземпляров; для all-day задач
`before_due` считается от начала локального дня. `dispatch_task_reminders`
доставляет наступившие напоминания в топик `reminder` пользователя, а при его
отсутствии — в личный чат профиля, идемпотентно по ключу
`(reminder_id, scheduled_for)`: повторный запуск не отправляет то же
напоминание дважды. Неудачная отправка повторяется с экспоненциальной паузой,
после пятой неудачи доставка помечается как `failed`. Время срока в тексте
напоминания рендерится в текущем часовом поясе пользователя из профиля, поэтому
смена пояса отражается и в напоминаниях.

## Админка

SQLAdmin доступна по `/admin` и включается, когда одновременно заданы
непустой `ADMIN_PASSWORD` и `AUTH_JWT_SECRET`; иначе `/admin` отвечает
стандартным JSON `404`, а приложение работает как обычно.

- Вход: `ADMIN_USERNAME` (по умолчанию `admin`) и `ADMIN_PASSWORD`;
  пароль сравнивается за постоянное время.
- Сессия: HttpOnly-cookie `milly_admin_session` с `SameSite=Lax`,
  `Path=/admin`, TTL `ADMIN_SESSION_MAX_AGE_SECONDS` (12 часов) и
  `Secure=AUTH_REFRESH_COOKIE_SECURE`.
- Cookie подписывается `AUTH_JWT_SECRET`; смена `ADMIN_PASSWORD`
  инвалидирует старые сессии.
- Доступны CRUD, поиск, сортировка и базовые фильтры для `ColorPalette`,
  `User`, `TelegramProfile`, `AuthSession`, `Task` и `TaskSeries`.
  `refresh_token_hash` не показывается в списке и деталях.
- Вьюха `ColorPalette` не даёт менять `slug`, оставить ноль активных цветов
  или удалить цвет, на который ссылаются проект или метка; последний случай
  перехватывает `IntegrityError` и показывается как конфликт. Эти правила
  живут в SQLAdmin и API-сервисе, а не в ограничениях БД (кроме `ON DELETE
  RESTRICT` для используемых цветов).
- В production `ADMIN_PASSWORD` при включённой админке должен быть не
  короче 16 символов и не содержать `change-me`.
- `/admin` — HTML-интерфейс. Ошибка логина и необработанные ошибки
  SQLAdmin отдаются HTML/plain-text, а не в JSON-конверте; публичный
  JSON API это не затрагивает.
- Rate limiting и остальные общие middleware применяются к `/admin` как к
  обычному маршруту.
- Docker Compose передаёт `ADMIN_*` из `.env`; пустой `ADMIN_PASSWORD`
  оставляет `/admin` выключенной.

## Миграции

Приложение ходит в PostgreSQL через PgBouncer (`DATABASE_URL`), а Alembic —
напрямую (`DIRECT_DATABASE_URL`, порт `5432`). API изолирован от `db`, поэтому
autogenerate и upgrade в dev выполняются one-off контейнером `migrate`,
который подключён к сети `data` и видит `db:5432`. Каталог `./alembic`
монтируется с хоста, чтобы созданная ревизия осталась в репозитории.
Флаг `--build` обязателен: без него используется образ с запечённым на момент
сборки каталогом `alembic/`, и новая ревизия не попадёт в контейнер.

```bash
# создать ревизию (dev, файл появится в ./alembic/versions)
docker compose run --rm --build \
  -v "$PWD/alembic:/app/alembic" migrate \
  alembic revision --autogenerate -m "add table"

# применить миграции в dev
docker compose run --rm --build migrate
```

В production-подобном режиме миграции выполняет сервис `migrate` при
`docker compose -f compose.yml up`. После изменения `alembic/` образ нужно
пересобрать, иначе применится старая запечённая ревизия. Ручной запуск:

```bash
docker compose -f compose.yml run --rm --build migrate
```

Offline-проверка без подключения к БД:

```bash
poetry run alembic upgrade head --sql
```

**Release note для `0007_lazy_recurring_tasks`:** downgrade lossy. Перед
восстановлением старого уникального индекса `(series_id, due_at)` миграция
оставляет только задачу с наименьшим `id` для каждого `(series_id, due_at)`
среди non-deleted задач серии, а остальные soft-delete-ит с фиксированным
`deletion_batch_id = 00000000-0000-0000-0000-000000000007`. Новая модель
допускает несколько экземпляров на одну локальную дату (all-day и перенесённые
через `This task`), поэтому их история после downgrade скрывается без
возможности восстановления миграцией. Остальные lossy-преобразования
(`week/month/year` → `periodic`, потеря локальных дат и overrides) описаны в
docstring ревизии.

## Задачи

Планировщик запускает три фоновые задачи:

- `materialize_outdated_occurrences` — каждую минуту (`* * * * *`, schedule_id
  `task-outdated-materialization`) материализует экземпляры, чьё время прошло,
  в пределах watermark→now; пишет в лог
  `task.outdated_occurrences_materialized` с количеством созданных задач.
- `materialize_due_occurrence_reminders` — каждую минуту (`* * * * *`,
  schedule_id `task-reminder-materialization`) материализует экземпляр, когда
  наступает окно его напоминания; пишет в лог
  `task.due_occurrence_reminders_materialized`.
- `dispatch_task_reminders` — каждую минуту (`* * * * *`, schedule_id
  `reminder-delivery`) отправляет наступившие напоминания в Telegram и
  обновляет состояние доставки; пишет в лог `task.reminders_dispatched` с
  количеством успешных отправок.

Команды worker и scheduler (используются в `compose.yml`):

```bash
taskiq worker backend.tasks.worker:broker backend.tasks.delivery \
  backend.tasks.materialization --workers 2 --max-async-tasks 20 \
  --wait-tasks-timeout 300 --no-configure-logging

taskiq scheduler backend.tasks.scheduler:scheduler backend.tasks.delivery \
  backend.tasks.materialization --skip-first-run --no-configure-logging
```

Доставка NATS JetStream — **at-least-once**: задача может выполниться
повторно, поэтому задачи обязаны быть идемпотентными. Для долгих задач нужно
задавать собственный `timeout` (декоратор `@broker.task(timeout=...)`) строго
меньше `NATS_ACK_WAIT` (по умолчанию 300 с); материализация экземпляров и
доставка напоминаний идемпотентны, не задают собственный `timeout` и
завершаются в пределах окна worker'а. Worker ждёт завершения задач 300 с
(`--wait-tasks-timeout`), а `stop_grace_period` контейнера — 330 с. DLQ нет:
после `NATS_MAX_DELIVER` (5) сообщение остаётся в stream до истечения
`NATS_STREAM_MAX_AGE` (7 дней). Слушатель использует
`ResilientPullBasedJetStreamBroker`: таймаут `fetch()` в `nats-py` (включая
встроенный `asyncio.TimeoutError`) не роняет процесс воркера, а повторяет
опрос.

## Логи в production (Loki + Grafana)

Production-стек `milly-observability` (каталог `observability/`) собирает
stdout контейнеров проекта `milly-backend` через Alloy, хранит их в Loki и
отдаёт поиск в Grafana. Стек живёт на том же Docker host, но в отдельном
compose-проекте и собственной сети; приложение о нём не знает.

### Запуск

```bash
cp observability/.env.example observability/.env
chmod 600 observability/.env
# задайте в observability/.env GRAFANA_ADMIN_PASSWORD, GRAFANA_ROOT_URL
# (полный внешний URL, например https://logs.example.com) и GRAFANA_DOMAIN
# (hostname без схемы, например logs.example.com)
docker compose -f observability/compose.yml up -d
```

`observability/.env` содержит admin-пароль, не коммитится (правило `.env` в
`.gitignore`) и должен быть доступен только владельцу — держите режим `600`.

Grafana опубликована на `127.0.0.1:3000` (интерфейс меняется `GRAFANA_BIND`)
и наружу сама не выходит. Проверка:

```bash
set -a; . observability/.env; set +a
curl -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" \
  http://127.0.0.1:3000/api/health
```

Ожидается JSON с `"database": "ok"`. Дашборд `milly-logs` и datasource Loki
(`http://loki:3100`) провижнятся автоматически.

### HTTPS reverse proxy

TLS терминирует reverse proxy владельца сервера. Требования:

- проксировать на `127.0.0.1:3000` — основной путь для прокси на хосте. Если
  прокси — контейнер, подключите его к сети
  `milly-observability_observability` и проксируйте на `grafana:3000`; либо
  задайте `GRAFANA_BIND=0.0.0.0` и закройте порт файрволом;
- передавать исходный `Host` и `X-Forwarded-Proto: https`, не срезать
  `Authorization`;
- поддержать WebSocket upgrade для `/api/live/ws` (Grafana Live);
- `GRAFANA_ROOT_URL` — полный внешний URL (со схемой, например
  `https://logs.example.com`), `GRAFANA_DOMAIN` — только hostname без схемы
  (`logs.example.com`). `GRAFANA_ROOT_URL` должен совпадать с внешним URL,
  иначе ломаются ссылки, редиректы и куки.

Grafana остаётся со своим логином; дополнительный basic-auth на прокси
опционален.

### Что собирается

Alloy читает stdout контейнеров проекта `milly-backend` (`api`, `worker`,
`scheduler`, `migrate`) через read-only Docker API socket-proxy. Логи
инфраструктуры (`db`, `pgbouncer`, `nats`, `redis`) и самого observability-стека
не собираются. Каждый поток имеет labels `compose_project="milly-backend"`,
`compose_service` (имя сервиса Compose), `container` и `job="docker"`.
JSON-поля `request_id`, `user_id`, `event`, `level`, `status_code`,
`duration_ms` не выносятся в labels (high cardinality) и извлекаются в LogQL
через `| json`.

Панели и примеры с `| json` требуют `LOG_JSON=true`: production `compose.yml`
задаёт его для приложения, а локальный `compose.override.yml` выставляет
`LOG_JSON: "false"`, поэтому в локальном стеке такие запросы не находят поля.

### Примеры LogQL

Трассировка запроса по `request_id` (значение — из заголовка `X-Request-ID`):

```logql
{compose_project="milly-backend"} | json | request_id="<request_id>"
```

Ошибки и warnings:

```logql
{compose_project="milly-backend"} | json | level=~"error|warning"
```

5xx-ответы API:

```logql
{compose_service="api"} | json | event="http.request.completed" | status_code >= 500
```

Медленные запросы (> 1 с):

```logql
{compose_service="api"} | json | event="http.request.completed" | duration_ms > 1000
```

Сбои напоминаний и сводка доставки:

```logql
{compose_service="worker"} | json | event=~"task.reminder_delivery_failed|task.reminder_dispatch_summary"
```

Auth-события:

```logql
{compose_project="milly-backend"} | json | event=~"auth.login.failed|admin.login.failed|auth.refresh_rejected|admin.logout"
```

Упавшие задачи:

```logql
{compose_service=~"worker|scheduler"} | json | event="task.finished" | is_err="true"
```

`| json` извлекает JSON-булевы как строки `"true"`/`"false"`, поэтому
сравнивайте их в кавычках; без кавычек Loki 3.6 отклоняет запрос.

### Retention и диск

- `LOKI_RETENTION` (по умолчанию `720h` = 30 дней) задаётся в
  `observability/.env`; компактор удаляет старые данные автоматически.
- Проверка занятого места:

```bash
docker system df -v
du -sh /var/lib/docker/volumes/milly-observability_loki-data/_data
```

- Если место заканчивается, уменьшите `LOKI_RETENTION` (например, `336h` или
  `168h`), выполните `docker compose -f observability/compose.yml up -d loki`
  и держите на диске свободными не менее нескольких GB.

### Ротация логов приложения

В `compose.yml` для `api`, `worker`, `scheduler` и `migrate` включён драйвер
`json-file` с `max-size: "10m"` и `max-file: "3"`: Docker хранит не более трёх
файлов на контейнер, а история остаётся в Loki. Настройка применяется после
пересоздания контейнеров:

```bash
docker compose -f compose.yml up -d
```

### Ограничения

- Backfill отсутствует: Alloy начинает чтение с `Since=0`, поэтому при первом
  запуске в Loki попадают все логи, которые Docker ещё хранит на этот момент;
  уже удалённые ротацией или пересозданием контейнеров логи недоступны.
  Первый старт может дать всплеск и упереться в лимит ingestion Loki
  (`ingestion_rate_mb`/`ingestion_burst_size_mb`) — Alloy повторит отправку из
  WAL.
- `/ready` Loki в single-binary режиме может отвечать `503` («waiting for
  15s after being ready») при работающем ingestion — это нормально; для
  проверки используйте `/loki/api/v1/status/buildinfo` и реальные записи.
- Доставка at-least-once: после перезапуска Alloy возможны редкие дубликаты.
- WAL Alloy — experimental-возможность, поэтому Alloy запущен с
  `--stability.level=experimental`; usage reporting отключён флагом
  `--disable-reporting`.
- У `docker-socket-proxy` переопределён entrypoint, который повторяет
  entrypoint закреплённого образа 0.3.0 (haproxy слушает `[::]:2375` в режиме
  `v4v6`). Переменная `DISABLE_IPV6` при этом игнорируется; при обновлении
  образа override нужно сверить с новым entrypoint.
- Если логи не появляются, проверьте, что у `docker-socket-proxy` включён
  `NETWORKS=1` (без него discovery падает с `403 Forbidden`), и что прокси
  имеет доступ к `/var/run/docker.sock:ro`.
- Одноразовый `migrate` может не попасть в сбор: discovery обновляется
  периодически, гарантированный сбор его логов не предусмотрен.

## Тесты и проверки

```bash
poetry install
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
```

Покрытие кода измеряется локально и не имеет обязательного порога:

```bash
poetry run pytest --cov=backend --cov-report=term-missing
```

Тесты unit-уровня и не требуют PostgreSQL, NATS или Redis. Дополнительно
можно проверить конфигурацию Compose:

```bash
docker compose config --quiet
```

## Переменные окружения

Полный список с dev-значениями по умолчанию — в `.env.example`. Основные
группы:

- приложение: `APP_NAME`, `APP_ENV`, `DEBUG`, `API_V1_STR`, `ENABLE_DOCS`,
  `LOG_LEVEL`, `LOG_JSON`, `CORS_ORIGINS`, `ALLOWED_HOSTS`;
- PostgreSQL: `POSTGRES_*`, `DATABASE_URL`, `DIRECT_DATABASE_URL`,
  `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_RECYCLE`,
  `DB_STATEMENT_TIMEOUT_MS`, `DB_POOL_TIMEOUT_SECONDS`, `SQL_ECHO`.
  `DB_STATEMENT_TIMEOUT_MS` задаёт и клиентский `command_timeout` asyncpg, и
  серверный `statement_timeout`. В Compose `DATABASE_URL` идёт через
  PgBouncer в transaction mode, который игнорирует `statement_timeout` в
  startup parameters (см. `IGNORE_STARTUP_PARAMETERS` в `compose.yml`),
  поэтому там действующим ограничением остаётся клиентский `command_timeout`;
- NATS/taskiq: `NATS_*`, `TASKIQ_RESULT_EX_TIME`, `TASKIQ_KEEP_RESULTS`;
- Redis: `REDIS_URL`, `REDIS_PASSWORD`, `REDIS_HOST_PORT` (host-порт dev
  Compose, по умолчанию `6380`);
- Telegram Mini App auth: `TELEGRAM_*`, `AUTH_*`;
- bot auth: `BOT_HMAC_SECRET`, `BOT_HMAC_CLOCK_SKEW_SECONDS` (по умолчанию
  `60`, допустимо `1..300`), `RATE_LIMIT_EXEMPT_NETWORKS`;
- админка: `ADMIN_USERNAME`, `ADMIN_PASSWORD`,
  `ADMIN_SESSION_MAX_AGE_SECONDS`;
- `PROVIDER_BASE_URL`, `PROVIDER_API_KEY` — зарезервированы для будущих
  интеграций и текущим скелетом не используются.

Для Compose обязательны `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`,
`NATS_USER`, `NATS_PASSWORD`, `REDIS_PASSWORD`, `TELEGRAM_BOT_TOKEN` и
`AUTH_JWT_SECRET` (переменные с `${...:?}` в `compose.yml`). Compose
подставляет `POSTGRES_*` и `REDIS_PASSWORD` в
`DATABASE_URL`/`DIRECT_DATABASE_URL`/`REDIS_URL` как есть, поэтому эти
значения должны состоять из URL-safe символов. Percent-encoding для них не
подходит: он изменит фактический пароль/имя и сломает аутентификацию.

Если `DATABASE_URL`, `DIRECT_DATABASE_URL` или `REDIS_URL` задаются вручную
(например, для локального запуска через Poetry), специальные символы в
логине, пароле или имени БД нужно percent-encode.

## Ограничения скелета

- Нет email, frontend и AI-интеграций; `models/` содержит auth-модели и модели
  управления задачами, а `PROVIDER_*` пока не используются.
- Scheduler не HA: допускается ровно одна реплика.
- PgBouncer работает в transaction mode; asyncpg использует отключённые
  prepared statement caches.
- Гарантия доставки — at-least-once; retry-политика и идемпотентность —
  ответственность задач. DLQ и алертов по `max_deliver` нет.
- PgBouncer, NATS и Redis используют плавающие теги; для production
  рекомендуется закрепить digest.
