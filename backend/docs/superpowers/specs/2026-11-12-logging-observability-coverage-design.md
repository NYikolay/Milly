# Покрытие логированием и наблюдаемость

- Дата: 2026-11-12
- Статус: на согласовании
- Область: `backend/` (FastAPI, Python 3.14)
- Реализацию не начинать без явной команды владельца.

## 1. Зачем это нужно

Ревью логирования показало, что HTTP-слой, error-envelope и падения задач
Taskiq покрыты хорошо, но остаются слепые зоны, из-за которых по логам нельзя
ответить на ключевые операционные вопросы:

- почему пользователь не получил напоминание;
- почему не проходит логин или вход в админку;
- какой процесс (API, worker, scheduler) и с какого адреса пишет запись;
- что именно упало в фоновой задаче, если она не завершилась исключением.

Самая критичная зона — доставка напоминаний: ошибка Telegram или отсутствие
профиля молча переводят delivery в `failed`, а единственная запись в логе —
`task.reminders_dispatched` с числом успешных отправок. При недоступном
Telegram видно только `count=0` каждую минуту без причины.

Цель — закрыть эти зоны **только логированием**: не менять HTTP-контракты,
схему БД, бизнес-правила, ретраи, транзакции и формат существующих событий.

## 2. Цели

1. Добавить в каждую запись единый контекст: `service`, `environment`, `pid`,
   `logger`.
2. Добавить источник запроса в request-scoped логи: `client_ip` и `host`.
3. Логировать запуск и остановку API и worker.
4. Добавить аудит авторизации: успешный и неуспешный login, вход и выход из
   админки.
5. Сделать сбои доставки напоминаний видимыми: причина, попытка, финальность,
   безопасные детали Telegram и итоговая сводка запуска.
6. Логировать traceback для неожиданных ошибок фоновой генерации и
   диспетчеризации.
7. Добавить redaction как защиту в глубину для явно переданных секретных полей.
8. Закрепить контракт логов тестами.

## 3. Не-цели

- Метрики, трейсинг, Sentry, алерты и дашборды.
- SQLAdmin audit backend и аудит изменений сущностей в админке: это добавляет
  запись в БД, то есть меняет поведение, а не только логирование.
- Переименование существующих событий и полей. Новые события и поля только
  добавляются.
- Per-success логи доставки напоминаний: это взрывает объём логов.
- Логирование тел запросов, токенов, `initData`, cookie, SQL-параметров,
  текста и HTML напоминаний.
- Изменение error-envelope, кодов ответа, retry-политики и возвращаемых типов.
- Отдельный `api.error` для отклонённого CORS preflight: он остаётся
  plain-text ответом Starlette, но access log теперь фиксирует его как
  `OPTIONS` с `status_code=400` и адресом клиента.

## 4. Рассмотренные подходы

1. **Точечные log-only изменения в существующих точках (выбран).** Каждый
   критичный путь получает ровно те события и поля, которых не хватает;
   существующие имена событий и сигнатуры сохраняются. Минимальный риск для
   функционала, легко проверяется тестами.
2. **Полный observability-слой (метрики, трейсинг, аудит, алерты).**
   Отклонено: выходит за рамки задачи, требует новых зависимостей и
   инфраструктуры, меняет поведение и стоимость эксплуатации.
3. **Переименовать события под старую спеку и включить SQLAdmin audit
   backend.** Отклонено: переименование ломает существующие дашборды и
   алерты, а audit backend добавляет запись в БД и меняет поведение админки.

## 5. Решение

### 5.1 Конфигурация логирования

`configure_logging(settings: Settings, *, service: str = "api") -> None`.

Процессоры (порядок фиксирован):

1. `structlog.contextvars.merge_contextvars`
2. `structlog.stdlib.add_log_level`
3. `structlog.stdlib.add_logger_name`
4. `_runtime_context(service, settings.app_env)` — добавляет `service`,
   `environment`, `pid` через `setdefault`
5. `structlog.processors.TimeStamper(fmt="iso", utc=True)`
6. `structlog.processors.StackInfoRenderer()`
7. `structlog.processors.format_exc_info`
8. `redact_sensitive_values`

`redact_sensitive_values` — публичная функция для тестов. Она заменяет
значение top-level поля на `"[REDACTED]"`, если ключ без учёта регистра входит
в `SENSITIVE_LOG_KEYS`: `access_token`, `authorization`, `bot_token`,
`chat_data`, `cookie`, `html`, `init_data`, `initdata`, `password`,
`refresh_token`, `secret`, `set-cookie`, `text`, `token`.

Redaction — защита в глубину для явно переданных kwargs. Она не может
отредактировать секрет внутри строки исключения, поэтому sender не логирует
traceback и текст ошибки Telegram.

Значения `service`:

- API — `"api"` (`create_app`);
- worker — `"worker"` (`backend.tasks.worker`);
- scheduler — `"scheduler"` (новый entrypoint
  `backend.tasks.scheduler:scheduler`).

Для scheduler добавляется модуль-обёртка, потому что текущая команда
`backend.tasks.worker:scheduler` импортирует worker и маркировала бы его логи
как `worker`. Меняется только путь модуля в `compose.yml`; поведение scheduler
не меняется.

### 5.2 Контекст запроса

`RequestContextMiddleware` дополнительно биндит:

- `client_ip` — `scope["client"][0]`, если client присутствует;
- `host` — заголовок `Host`, если присутствует.

Отсутствующие значения не биндятся, чтобы не писать `null` в каждую запись.
`clear_contextvars()` в `finally` уже очищает контекст между запросами.

Все request-scoped логи, включая `api.error`, rate-limit и ошибки Host,
получают `client_ip` и `host` автоматически через `merge_contextvars`.
Access log сохраняет текущие поля `request_id`, `status_code`,
`duration_ms` и добавляет новые за счёт контекста.

### 5.3 Startup и shutdown

- `app.startup` (info) после успешного `broker.startup()`: `environment`,
  `debug`, `docs_enabled`, `rate_limit_enabled`. Секреты и URL не пишутся.
- `app.shutdown` (info) в `finally` lifespan до освобождения ресурсов, чтобы
  событие осталось даже при ошибке `broker.shutdown()` или `dispose()`.
- `worker.startup` / `worker.shutdown` (info) в событиях Taskiq с
  `environment` из настроек.
- Scheduler получает `service="scheduler"` и штатные startup/shutdown-логи
  Taskiq; отдельные события не добавляются.

### 5.4 Аудит авторизации

Новые события (существующие `auth.refresh_*` и `auth.logout_completed` не
переименовываются):

- `auth.login.succeeded` (info): `user_id`, `telegram_id`, `is_new_user`.
- `auth.login.failed` (warning): `reason`, без raw `initData`, `user` и
  токенов. Причины — закрытый набор:
  `empty`, `malformed_query`, `duplicate_keys`, `missing_fields`,
  `malformed_hash`, `signature_mismatch`, `malformed_auth_date`, `expired`,
  `future_dated`, `malformed_user`, `bot_user`.
- `admin.login.succeeded` (info), `admin.login.failed` (warning,
  `reason="invalid_credentials"`), `admin.logout` (info). Логин, пароль и
  username не логируются; `client_ip` приходит из контекста запроса.

Причины отказа `initData` логируются в валидаторе, потому что только он знает
конкретную проверку. Сообщение клиенту остаётся единым и не раскрывает
причину.

### 5.5 Доставка напоминаний

`TelegramBotSender` сохраняет публичный тип `RuntimeError` и текст
`_SAFE_ERROR`, чтобы не менять retry-политику и значения `last_error` в БД.
На объект исключения добавляются безопасные атрибуты:

- `http_status: int | None` — HTTP-код ответа Telegram;
- `telegram_error_code: int | None` — целое `error_code` из JSON-ответа.

`_post` читает не более 4096 байт тела ошибочного HTTP-ответа, извлекает
только целочисленный `error_code` и никогда не логирует/не сохраняет
`description`, тело, URL (в URL встроен токен), текст или HTML. Причина
исключения подавляется (`from None`), как и сейчас.

`ReminderDispatcher`:

- при каждой неудачной попытке пишет `task.reminder_delivery_failed`:
  - warning, если будет retry (`final=False`, `next_attempt_at`);
  - error, если попытка финальная (`final=True`);
  - поля: `reminder_id`, `user_id`, `task_id`, `series_id`,
    `scheduled_for` (ISO), `attempts`, `error_type`, `http_status`,
    `telegram_error_code`;
  - для отсутствующего Telegram-профиля: `reason="telegram_profile_missing"`,
    `final=True`;
  - `exc_info` для ошибок sender не передаётся.
- неожиданная ошибка обработки одного напоминания пишет существующее событие
  `task.reminder_dispatch_failed` с `reminder_id`, `error_type` и
  `exc_info=True`.
- в конце запуска пишет `task.reminder_dispatch_summary`:
  `sent`, `failed_final`, `retry_scheduled`, `cancelled`, `skipped`,
  `errors`, `due_count`, `processed`, `timed_out`, `batch_full`,
  `duration_ms`. Уровень warning, если есть финальные ошибки, неожиданные
  ошибки, выход по дедлайну или заполненный батч; иначе info.
- `batch_full=true`, если число кандидатов достигло
  `_DISPATCH_BATCH_SIZE`; `timed_out=true`, если цикл остановлен по
  `_DISPATCH_TIMEOUT_SECONDS`.
- `dispatch_due()` продолжает возвращать `int` (число успешных отправок), а
  `task.reminders_dispatched count=sent` в `delivery.py` остаётся без
  изменений для совместимости с дашбордами.

Успешные отправки по одной не логируются.

### 5.6 Генерация серий

`task.series_generation_failed` (warning) дополняется `user_id` и
`exc_info=True`; `series_id` и `error_type` сохраняются. Существующее событие
`task.series_generated count` не меняется.

### 5.7 Совместимость и риски

- Существующие события и поля не переименовываются; новые поля аддитивны.
- `configure_logging` получает keyword-only параметр с дефолтом, поэтому
  текущие вызовы `configure_logging(settings)` продолжают работать.
- Тип и текст исключения Telegram sender не меняются.
- `dispatch_due()` и `task.reminders_dispatched` не меняют контракт.
- Объём логов при массовом сбое Telegram ограничен размером батча (100) и
  backoff-политикой (5 попыток), но может быть заметным; sampling в эту
  задачу не входит.
- Redaction не защищает от секретов внутри строк исключений; это
  документированное ограничение, а sender таких строк не логирует.

## 6. Тестирование

- Конфигурация: `service`/`environment`/`pid`/`logger` в structlog и foreign
  stdlib записях; redaction секретных ключей; сохранение обычных полей.
- Request context: `client_ip` и `host` в access log и `api.error`;
  отсутствие client/host не ломает запрос и не добавляет `null`.
- Startup/shutdown: `app.startup`/`app.shutdown`, `worker.startup`/
  `worker.shutdown`; scheduler-модуль импортируется и отдаёт `scheduler`.
- Auth: успешный login с полями; каждый reason отказа `initData`; отсутствие
  raw `initData` в логах; admin success/failure/logout без credentials.
- Sender: `http_status` и `telegram_error_code` на HTTP-ошибке; `None` на
  сетевой ошибке и отклонённом ответе; сохранение `RuntimeError`, `from None`
  и безопасности текста.
- Reminders: retry/final логи с безопасными полями; отсутствие текста/HTML в
  логах; summary счётчиков; `timed_out`, `batch_full`; `exc_info` для
  неожиданной ошибки; продолжение обработки после сбоя.
- Series generation: `exc_info=True`, `series_id`, `user_id`, `error_type` при
  сбое одной серии.
- Полная проверка: `pytest`, `ruff check`, `ruff format --check`, `mypy`,
  `graphify update .`.

## 7. Что остаётся на усмотрение реализатора

- Точные имена тестов и формулировки докстрингов.
- Разбиение приватных helper-функций внутри `logging.py` и `reminders.py`.
- Формулировки значений `reason` не меняются: это контракт логов.
