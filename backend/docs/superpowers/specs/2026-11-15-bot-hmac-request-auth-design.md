# HMAC-аутентификация запросов бота

- Дата: 2026-11-15
- Статус: на согласовании
- Область: `backend/`, `bot/`
- Потребитель контракта: Milly bot → Milly backend API
- Связанные документы: `2026-11-02-telegram-auth-design.md`

## 1. Зачем это нужно

Сейчас backend знает два способа аутентификации:

1. `Telegram.WebApp.initData` — только для запуска Mini App.
2. Bearer JWT — для запросов уже авторизованного frontend-пользователя.

У бота нет ни `initData`, ни JWT, но по продуктовому требованию бот должен
уметь всё то же, что умеет frontend, и при этом JWT не должен появляться в
боте. Бот получает Telegram-обновления и знает `telegram_id`
пользователя. Нужен сервисный способ доказать backend, что запрос
отправлен именно нашим ботом, и позволить backend найти `User` по
`telegram_id`.

Решение: HMAC-подпись каждого запроса бота. Backend проверяет подпись,
окно времени и одноразовость nonce, затем находит пользователя по
подписанному `telegram_id` и выполняет обычный пользовательский сценарий
через существующие роуты, сервисы и скоупинг по `user_id`.

## 2. Цели

1. Бот отправляет HMAC-подписанные запросы на **существующие** защищённые
   пути API (`/auth/me`, `/tasks`, `/projects`, `/labels`,
   `/task-series`, `/color-palette`).
2. Новых HTTP-эндпоинтов для бота не появляется.
3. В боте нет JWT, refresh-токенов и cookie-сессий.
4. Backend находит `User` по `telegram_id` из подписанного заголовка.
5. Подпись покрывает метод, путь, query, `telegram_id`, timestamp, nonce и
   тело запроса.
6. Повтор запроса с тем же nonce в окне допустимого времени отклоняется.
7. Frontend-аутентификация через Bearer JWT продолжает работать без
   изменений.
8. IP бота полностью исключается из общего rate limit.
9. Контракт подписи зафиксирован одинаковым тестовым вектором в `backend/`
   и `bot/`, чтобы реализации не разъехались.
10. Секреты, подписи и тела запросов не попадают в логи.

## 3. Не-цели

- Не добавлять bot-специфичные CRUD-эндпоинты и второй API.
- Не выдавать боту JWT, refresh-токены или cookie.
- Не делать отдельный лимит запросов для бота: он исключается из rate
  limit по IP.
- Не добавлять роли, permissions и RBAC.
- Не менять `initData`-валидацию, JWT-формат и refresh-сессии frontend.
- Не создавать пользователя по `telegram_id`, если он ещё ни разу не
  входил через Mini App.
- Не добавлять ротацию секрета в этой итерации; предусмотреть
  совместимость контракта через версию `v1`.
- Не менять доверие к `X-Forwarded-*`: IP берётся только из ASGI
  `scope["client"]`.
- Не реализовывать обработчики бота, которые вызывают backend; в этой
  итерации создаётся клиент и инфраструктура для них.
- Не менять Docker-топологию и не добавлять общую сеть между `bot/` и
  `backend/`; `BACKEND_API_BASE_URL` и `RATE_LIMIT_EXEMPT_NETWORKS`
  настраиваются под конкретный deployment.

## 4. Критерии неудачи

- В боте появляется JWT, refresh-токен или cookie-сессия.
- HMAC принимается без проверки тела, timestamp или nonce.
- Повтор валидного запроса с тем же nonce в окне времени проходит.
- Запрос с неверной подписью получает доступ к данным.
- Неизвестный `telegram_id` автоматически создаёт пользователя.
- Меняется поведение Bearer JWT для frontend.
- В логи попадают HMAC-секрет, заголовок подписи, тело запроса или
  `Authorization`.
- IP-исключение доверяет `X-Forwarded-For` или другому клиентскому
  заголовку.
- Для бота добавляются новые HTTP-роуты.
- Секрет бота совпадает с `AUTH_JWT_SECRET` или `TELEGRAM_BOT_TOKEN`.
- Слабый или дефолтный секрет принимается в production.

## 5. Принятые решения

1. Один FastAPI-dependency `get_current_access` принимает либо Bearer JWT,
   либо HMAC-запрос бота.
2. HMAC-алгоритм — HMAC-SHA256, версия контракта `v1`.
3. `telegram_id` передаётся в подписанном заголовке
   `X-Bot-Telegram-Id`.
4. Backend ищет `User` через существующую связку
   `TelegramProfile.telegram_id → TelegramProfile.user_id`; пользователь
   должен уже существовать.
5. Nonce хранится в Redis через `SET NX EX`; Redis уже используется
   backend-стеком.
6. IP/CIDR бота исключаются из существующего `RateLimitMiddleware`
   настройкой `RATE_LIMIT_EXEMPT_NETWORKS`; отдельного bot-лимита нет.
7. Верификатор HMAC и Redis-клиент собираются в composition root и лежат
   в `app.state`, как существующий `token_verifier`.
8. Роуты и их сигнатуры не меняются: `CurrentAccessDep` начинает
   возвращать `RequestPrincipal`, но роуты используют только `.user_id`.
9. Бот подписывает запросы через собственный aiohttp-клиент; секрет и
   подпись никогда не логируются.
10. Одинаковый known-vector подписи проверяется тестами в обоих
    репозиториях.

## 6. Контракт HMAC

### 6.1. Заголовки

| Заголовок | Обязателен | Формат | Смысл |
| --- | --- | --- | --- |
| `X-Bot-Telegram-Id` | да | десятичные цифры, `1..2^63-1` | Telegram ID пользователя, от имени которого действует бот |
| `X-Bot-Timestamp` | да | Unix seconds, 1–12 цифр | Время формирования запроса |
| `X-Bot-Nonce` | да | `[A-Za-z0-9_-]{16,64}` | Одноразовый случайный идентификатор запроса |
| `X-Bot-Signature` | да | `v1=<64 lowercase hex>` | HMAC-SHA256 подпись канонической строки |

Все четыре заголовка обязательны вместе. Если присутствует хотя бы один
из них, запрос считается попыткой bot-аутентификации, и отсутствие
остальных — ошибка 401. Если одновременно передан `Authorization: Bearer`
и хотя бы один bot-заголовок, запрос отклоняется как неоднозначный (401).

### 6.2. Каноническая строка

Поля соединяются символом `\n` без завершающего перевода строки:

```text
v1
{METHOD}
{RAW_PATH}
{RAW_QUERY}
{TELEGRAM_ID}
{TIMESTAMP}
{NONCE}
{SHA256_HEX_BODY}
```

- `v1` — версия контракта.
- `METHOD` — HTTP-метод в верхнем регистре.
- `RAW_PATH` — путь в том виде, в каком он отправлен, включая
  percent-encoding; всегда начинается с `/`.
- `RAW_QUERY` — query-строка без `?` в отправленном виде; пустая строка,
  если query нет.
- `TELEGRAM_ID` — десятичная строка без знака.
- `TIMESTAMP` — десятичная строка Unix seconds.
- `NONCE` — строка из заголовка.
- `SHA256_HEX_BODY` — lowercase hex SHA-256 от точных байтов тела; для
  пустого тела — SHA-256 от `b""`.

Подпись:

```text
HMAC-SHA256(secret.encode("utf-8"), canonical.encode("utf-8")).hexdigest()
```

Заголовок: `X-Bot-Signature: v1=<hex>`.

### 6.3. Правила проверки

1. Проверить наличие и формат всех четырёх заголовков.
2. Проверить, что `abs(now - timestamp) <= BOT_HMAC_CLOCK_SKEW_SECONDS`
   (по умолчанию 60 секунд; настраивается 1–300).
3. Вычислить ожидаемую подпись и сравнить через
   `hmac.compare_digest`.
4. Только после успешной подписи и времени проверить nonce в Redis:
   `SET key 1 NX EX ttl`. Если ключ уже существует — повтор (401).
5. Найти `User` по `telegram_id`. Если пользователя нет — 401; нового
   пользователя не создавать.
6. Принять запрос и вернуть principal с `user_id`.

Проверка nonce выполняется после подписи, чтобы неаутентифицированный
клиент не мог забивать Redis произвольными nonce.

### 6.4. Known-vector

Значения для тестов в обоих репозиториях:

```text
secret    = test-bot-secret-0123456789abcdef0123456789abcdef
method    = POST
path      = /api/v1/tasks
query     = limit=50&date=2026-11-15
telegram  = 123456789
timestamp = 1794744000
nonce     = abcdef0123456789abcdef0123456789
body      = {"title":"Buy milk"}
```

```text
body_sha256 = 6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9

canonical =
v1
POST
/api/v1/tasks
limit=50&date=2026-11-15
123456789
1794744000
abcdef0123456789abcdef0123456789
6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9

signature = af5f95ab6be38aae60d5c0b2821c96130c65bfa38f1b2e13cd9924950aa7cfe8
```

### 6.5. Пример запроса

```http
GET /api/v1/tasks?limit=50&date=2026-11-15 HTTP/1.1
Host: api.example.com
X-Bot-Telegram-Id: 123456789
X-Bot-Timestamp: 1794744000
X-Bot-Nonce: abcdef0123456789abcdef0123456789
X-Bot-Signature: v1=<hex>
```

Для GET тело пустое, `SHA256_HEX_BODY` — хеш пустых байтов.

## 7. Backend

### 7.1. Слои и файлы

| Слой | Файл | Ответственность |
| --- | --- | --- |
| Domain | `src/backend/domain/auth/models.py` | `RequestPrincipal`, `BotPrincipal` |
| Application port | `src/backend/application/ports/bot_auth.py` | `BotRequestVerifier`, `NonceStore` |
| Application | `src/backend/application/auth/service.py` | `get_user_by_telegram_id` |
| Infrastructure | `src/backend/infrastructure/auth/bot_hmac.py` | каноника, HMAC, проверка времени |
| Infrastructure | `src/backend/infrastructure/auth/nonce_store.py` | Redis `SET NX EX` |
| Composition | `src/backend/composition/auth.py` | `build_bot_request_verifier` |
| API | `src/backend/api/deps.py` | ветвление JWT/HMAC, `RequestPrincipal` |
| Core | `src/backend/core/config.py` | настройки секрета, окна, IP-исключений |
| Core | `src/backend/core/middleware.py` | пропуск IP/CIDR в rate limit |
| Assembly | `src/backend/main.py` | сборка верификатора, Redis-lifecycle, middleware |

### 7.2. DTO

```python
@dataclass(frozen=True)
class RequestPrincipal:
    user_id: int
    telegram_id: int
    auth_method: Literal["jwt", "bot_hmac"]


@dataclass(frozen=True)
class BotPrincipal:
    telegram_id: int
    nonce: str
    timestamp: int
```

`RequestPrincipal` — то, что получают роуты через `CurrentAccessDep`.
`BotPrincipal` — результат проверки подписи до поиска `User`.
`AccessTokenClaims` не меняется.

### 7.3. `get_current_access`

```python
async def get_current_access(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    service: AuthServiceDep,
) -> RequestPrincipal:
    ...
```

Алгоритм:

1. Определить, есть ли `Authorization: Bearer` и есть ли хотя бы один
   `X-Bot-*` заголовок.
2. Оба способа → `UnauthorizedError` (401).
3. Только Bearer → прежняя проверка через `app.state.token_verifier`, без
   обращения к БД; вернуть `RequestPrincipal(user_id=claims.user_id,
   telegram_id=claims.telegram_id, auth_method="jwt")`.
4. Только bot-заголовки:
   - взять `request.app.state.bot_request_verifier`; если `None` →
     `AuthNotConfiguredError` (503);
   - прочитать `await request.body()` (Starlette кэширует тело);
   - вызвать верификатор с method, raw path, raw query, telegram_id,
     timestamp, nonce, body_sha256, signature;
   - получить `BotPrincipal`;
   - вызвать `service.get_user_by_telegram_id(telegram_id)`;
   - если `User` нет → 401, в лог — `reason="unknown_telegram_id"`;
   - вернуть `RequestPrincipal(user_id=user.id, telegram_id=...,
     auth_method="bot_hmac")`.
5. Ни Bearer, ни bot-заголовков → `UnauthorizedError` (401).

Внутри `deps.py` ветки выносятся в обычные helper-функции
`_principal_from_bearer` и `_principal_from_bot`, чтобы
`get_current_access` оставался читаемым.

`get_current_user` использует `principal.user_id`; его сигнатура и
поведение для JWT не меняются.

`AuthServiceDep` добавляется в `get_current_access` из-за поиска
пользователя для bot-ветки. Это тот же request-scoped `SessionDep`,
который уже открывают защищённые роуты; второй сессии не появляется.
Для JWT-запросов лишних SQL-запросов нет.

### 7.4. Поиск пользователя

В `AuthService` добавляется:

```python
async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
    ...
```

Метод использует существующий
`AuthRepository.get_identity_by_telegram_id(telegram_id)` и возвращает
`identity.user` либо `None`. Никаких записей и коммитов.

### 7.5. Порты и адаптеры

```python
class BotRequestVerifier(Protocol):
    async def verify(
        self,
        *,
        method: str,
        raw_path: str,
        raw_query: str,
        telegram_id: int,
        timestamp: int,
        nonce: str,
        body_sha256: str,
        signature_header: str,
    ) -> BotPrincipal:
        ...


class NonceStore(Protocol):
    async def consume(
        self,
        *,
        telegram_id: int,
        nonce: str,
        ttl_seconds: int,
    ) -> bool:
        ...
```

`HmacBotRequestVerifier`:

- принимает `secret: str`, `max_clock_skew_seconds: int`,
  `nonce_store: NonceStore`, `clock: Callable[[], datetime]`;
- валидирует форматы заголовков;
- проверяет окно времени;
- вычисляет HMAC и сравнивает `compare_digest`;
- после успешной подписи вызывает `nonce_store.consume`;
- при повторе поднимает `BotAuthenticationError` с
  `WWW-Authenticate: HMAC`;
- при ошибке Redis поднимает `ServiceUnavailableError`.

`RedisNonceStore`:

- принимает `redis.asyncio.Redis`;
- ключ `milly:bot:nonce:{telegram_id}:{nonce}`;
- TTL `2 * max_clock_skew_seconds + 1`;
- `await client.set(key, "1", nx=True, ex=ttl_seconds)`; результат
  `True` — nonce свежий, `None` — повтор;
- `RedisError` пробрасывается как `ServiceUnavailableError` без секрета и
  URL в тексте.

### 7.6. Ошибки

| Ситуация | Ответ |
| --- | --- |
| Нет ни Bearer, ни bot-заголовков | 401 `unauthorized`, `WWW-Authenticate: Bearer` |
| Одновременно Bearer и bot-заголовки | 401 `unauthorized` |
| Неполные/битые bot-заголовки | 401 `unauthorized`, `WWW-Authenticate: HMAC` |
| Неверная подпись | 401 `unauthorized`, `WWW-Authenticate: HMAC` |
| Timestamp вне окна | 401 `unauthorized`, `WWW-Authenticate: HMAC` |
| Повтор nonce | 401 `unauthorized`, `WWW-Authenticate: HMAC` |
| `telegram_id` не найден | 401 `unauthorized`, `WWW-Authenticate: HMAC` |
| `BOT_HMAC_SECRET` не задан | 503 `auth_not_configured` |
| Redis nonce-store недоступен | 503 `service_unavailable` |

Все ответы проходят через существующий конверт ошибок и содержат
`request_id`. Клиентские сообщения для bot-ошибок — общие, без раскрытия
конкретной причины; причина пишется только в серверный лог.

### 7.7. Логирование

- Отклонения: `auth.bot_request.rejected` с закрытым набором `reason`:
  `missing_headers`, `malformed_headers`, `ambiguous_credentials`,
  `stale_timestamp`, `invalid_signature`, `replay`, `unknown_telegram_id`,
  `nonce_store_unavailable`.
- В лог можно включать `method`, `path`, `telegram_id` (если он
  распарсился), `user_id`; нельзя — `X-Bot-Signature`, секрет, тело,
  `Authorization`, Redis URL с паролем.
- Успешная bot-аутентификация может связывать в structlog контекст
  `auth_method="bot_hmac"` и `telegram_id`, чтобы существующий
  `http.request.completed` содержал способ аутентификации. Для JWT
  поведение логов не меняется.

### 7.8. Конфигурация

Добавляются настройки:

```text
BOT_HMAC_SECRET=                      # optional; включает bot-auth, если задан
BOT_HMAC_CLOCK_SKEW_SECONDS=60        # 1..300
RATE_LIMIT_EXEMPT_NETWORKS=[]         # JSON-список IP/CIDR
```

Правила:

- `BOT_HMAC_SECRET` — `SecretStr | None`; если задан в production, длина
  не меньше 32 символов и значение не содержит `change-me`; не должен
  совпадать с `AUTH_JWT_SECRET` или `TELEGRAM_BOT_TOKEN` (проверка в
  рамках доступных значений).
- `RATE_LIMIT_EXEMPT_NETWORKS` — список строк; каждая проверяется через
  `ipaddress.ip_network(value, strict=False)`. Некорректное значение —
  ошибка конфигурации при старте.
- Пустой `BOT_HMAC_SECRET` означает, что bot-auth выключен; bot-запросы
  получают 503, JWT работает как раньше.

### 7.9. Rate limit

`RateLimitMiddleware` получает `exempt_networks: Sequence[str]` и
пропускает запрос без инкремента счётчика, если
`scope["client"][0]` входит в одну из сетей.

- Используется только ASGI `scope["client"]`; `X-Forwarded-For` не
  читается.
- Если перед API стоит reverse proxy, исключение сработает только когда
  API видит реальный IP бота: либо бот подключается напрямую, либо
  прокси/uvicorn настроены на доверенные forwarded-заголовки отдельным
  решением. Это ограничение deployment, а не скрытое поведение кода.
- Полное исключение IP бота означает отсутствие для него отдельного
  лимита. HMAC-подпись остаётся обязательной.
- В Docker IP контейнера может меняться; для стабильности использовать
  статический IP/сеть или узкий CIDR.

### 7.10. Сборка приложения и lifecycle

`create_app`:

- строит `app.state.bot_request_verifier` через composition root;
- если `BOT_HMAC_SECRET` не задан — `None`;
- если задан — создаёт `redis.asyncio.Redis.from_url(settings.redis_url,
  decode_responses=True)`, `RedisNonceStore`,
  `HmacBotRequestVerifier`; Redis-клиент кладётся в `app.state.bot_redis`;
- передаёт `settings.rate_limit_exempt_networks` в
  `RateLimitMiddleware`.

`lifespan` в `finally` закрывает `app.state.bot_redis.aclose()`, если
клиент создан. Закрытие выполняется даже при ошибке shutdown broker/db.

Новая runtime-зависимость backend: `redis` (прямая зависимость; уже
приходит транзитивно через `taskiq-redis`). Версия — совместимая с
текущим lock-файлом.

### 7.11. OpenAPI и совместимость

- Новых путей нет; `test_route_auth_matrix.py` продолжает ожидать 401
  без учётных данных.
- OpenAPI security scheme остаётся Bearer; HMAC описан в README, а не в
  виде отдельной security scheme, чтобы не менять контракт для frontend.
- Все существующие JWT-тесты и поведение сохраняются.

## 8. Bot

### 8.1. Конфигурация

```text
BACKEND_API_BASE_URL=                 # например http://backend:8000/api/v1
BACKEND_HMAC_SECRET=                  # тот же секрет, что BOT_HMAC_SECRET в backend
BACKEND_REQUEST_TIMEOUT_SECONDS=10
```

Правила:

- `BACKEND_API_BASE_URL` и `BACKEND_HMAC_SECRET` задаются парой: либо оба,
  либо ни одного. Если задан только один — `ValidationError` при старте.
- URL — `http://` или `https://`, trailing `/` отбрасывается.
- Секрет — минимум 32 символа.
- Пустые строки из env считаются отсутствующим значением (как и в backend
  `env_ignore_empty`), чтобы пустые `BACKEND_*=` в `.env` не включали
  валидацию пары.
- Если интеграция не настроена, бот запускается как раньше и не создаёт
  backend-клиент.
- Имена переменных backend и bot разные, но значение секрета одно.

### 8.2. Подпись

Новый модуль `src/services/signing.py`:

- `SIGNATURE_VERSION = "v1"`;
- `build_canonical_string(...) -> str` — ровно та же каноника, что в
  backend;
- `build_signature(secret, canonical) -> str`;
- `build_signed_headers(secret, url, method, telegram_id, body,
  timestamp, nonce) -> dict[str, str]`.

Nonce генерируется через `secrets.token_urlsafe(24)`, timestamp — через
`int(time.time())`. В тестах timestamp и nonce передаются явно.

### 8.3. `BackendClient`

Новый модуль `src/services/backend_client.py`:

```python
QueryValue = str | int

class BackendClient:
    async def request(
        self,
        method: str,
        path: str,
        *,
        telegram_id: int,
        json_body: Mapping[str, Any] | None = None,
        params: Mapping[str, QueryValue | Sequence[QueryValue]]
        | Sequence[tuple[str, QueryValue]]
        | None = None,
    ) -> Any | None:
        ...
```

- Собирает полный URL из `BACKEND_API_BASE_URL` и `path`.
- Query собирается через `yarl.URL.with_query`; подписывается
  `url.raw_query_string`. Поддерживаются повторяющиеся ключи
  (`project_ids=1&project_ids=2`): mapping со значением-последовательностью
  или последовательность пар разворачивается в список пар до вызова
  `with_query`.
- Тело сериализуется один раз:
  `json.dumps(..., separators=(",", ":"), ensure_ascii=False).encode()`;
  эти же байты отправляются и хешируются.
- Заголовки подписи добавляются к `Content-Type: application/json` при
  наличии тела.
- Ответ:
  - не-2xx → `BackendApiError` с `status`, `code`, `message`,
    `description`, `request_id` (если конверт распарсился; иначе —
    generic-ошибка с `status`);
  - 2xx с пустым телом или `204 No Content` → `None`;
  - 2xx с JSON → распарсенный JSON.
- Ретраев нет: неидемпотентные запросы не повторяются автоматически.
- `aiohttp.ClientSession` создаётся лениво при первом запросе, а не в
  `create_dispatcher`: в webhook-режиме `create_dispatcher` вызывается до
  запуска event loop. `close()` закрывает сессию, если она создана.
- `whoami(telegram_id)` — удобный метод `GET /auth/me` для проверки
  интеграции.

### 8.4. Lifecycle и доступ из хендлеров

- `create_dispatcher(settings)` создаёт `BackendClient`, если интеграция
  настроена.
- Если клиент создан, устанавливается `ServicesMiddleware`, которая
  кладёт его в `data["backend_client"]`; хендлеры смогут объявить
  `backend_client: BackendClient`.
- `register_lifetime` получает клиент и на shutdown вызывает
  `await client.close()`.
- Если клиент не настроен, middleware не ставится; существующие
  хендлеры работают как раньше.

### 8.5. Ошибки и логи

- `BackendApiError` — типизированная ошибка с полями из конверта.
- Сетевые ошибки `aiohttp` пробрасываются как есть или оборачиваются в
  `BackendUnavailableError`; решение фиксируется в плане.
- Логи: `backend.request.completed` с `method`, `path`, `status`,
  `request_id`, `duration_ms`; при ошибке — warning. Секрет, подпись,
  заголовки и тело не логируются.

## 9. Безопасность

1. TLS обязателен: HMAC не шифрует трафик.
2. Секрет бота — высокоценный: его компрометация позволяет действовать
   от имени любого известного `telegram_id`. Секрет хранится только в
   env/secret manager, не коммитится, не логируется.
3. Секрет бота отличается от `AUTH_JWT_SECRET` и
   `TELEGRAM_BOT_TOKEN`.
4. Подпись покрывает тело и все идентификаторы; изменение любого поля
   ломает подпись.
5. Replay ограничен окном времени и Redis nonce-store.
6. Часы backend и bot должны быть синхронизированы (NTP); окно 60 секунд
   компенсирует небольшой skew.
7. IP-исключение не является аутентификацией: оно только снимает rate
   limit. HMAC проверяется всегда.
8. Сеть должна ограничивать, кто может отправлять запросы с
   исключённого IP/CIDR.
9. Ротация секрета — отдельная будущая итерация; версия `v1` в контракте
   оставляет место для нескольких активных секретов.

## 10. Тесты

### 10.1. Backend

- `tests/test_bot_hmac.py`: known-vector каноники и подписи; валидная
  подпись; неверная подпись; timestamp в прошлом/будущем; повтор nonce;
  битые заголовки; отсутствие секрета; ошибка Redis.
- `tests/test_bot_auth_dependency.py`: bot-заголовки + fake verifier +
  fake `AuthService` → principal; JWT по-прежнему работает; оба способа →
  401; ничего → 401; неизвестный `telegram_id` → 401; verifier `None` →
  503.
- `tests/test_middleware.py`: IP и CIDR в `RATE_LIMIT_EXEMPT_NETWORKS`
  не лимитируются; не-exempt IP лимитируется как раньше.
- `tests/test_config.py`: валидация секрета, окна, сетей.
- `tests/test_composition.py`: `build_bot_request_verifier` возвращает
  `None` без секрета и рабочий верификатор с секретом.
- `tests/test_auth_service.py`: `get_user_by_telegram_id` возвращает
  пользователя и `None`.
- Существующие `test_route_auth_matrix.py`, `test_openapi_contract.py`,
  `test_auth_*` остаются зелёными.

### 10.2. Bot

- `tests/test_signing.py`: тот же known-vector и ожидаемая подпись, что в
  backend; проверка каноники с пустым телом.
- `tests/test_backend_client.py`: клиент собирает корректные URL,
  query, тело и заголовки; fake session фиксирует точные байты; серверная
  проверка подписи тем же алгоритмом проходит; повторяющиеся query-ключи
  (`project_ids=1&project_ids=2`) подписываются и отправляются без потери
  значений; `204` и пустое тело дают `None`; ошибки конверта мапятся в
  `BackendApiError`.
- `tests/test_config.py`: парная валидация URL/секрета, таймаут.
- `tests/test_services_middleware.py`: клиент попадает в `data`, close
  вызывается на shutdown.

### 10.3. Проверки перед завершением

Backend (`workdir: backend/`):

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```

Bot (`workdir: bot/`):

```bash
.venv/bin/python -m pytest
pre-commit run --files $(git ls-files --others --exclude-standard)
graphify update .
```

Коммиты не создаются без отдельной команды.

## 11. Документация и конфиги

- `backend/.env.example`: `BOT_HMAC_SECRET`,
  `BOT_HMAC_CLOCK_SKEW_SECONDS`, `RATE_LIMIT_EXEMPT_NETWORKS`.
- `backend/compose.yml`: прокинуть те же переменные в `api` (и worker,
  если используется общий environment anchor).
- `backend/README.md`: раздел «Аутентификация запросов бота» с
  заголовками, каноникой, примером, ограничениями IP и отсутствием JWT.
- `bot/.env.example`: `BACKEND_API_BASE_URL`, `BACKEND_HMAC_SECRET`,
  `BACKEND_REQUEST_TIMEOUT_SECONDS`.
- `bot/AGENTS.md`: строки конфигурации и новые модули `services/`.
- `backend/pyproject.toml`: прямая зависимость `redis`.

## 12. Rollout

1. Сгенерировать общий секрет (32+ случайных байта) и задать его как
   `BOT_HMAC_SECRET` в backend и `BACKEND_HMAC_SECRET` в bot.
2. Задать `RATE_LIMIT_EXEMPT_NETWORKS` с IP/CIDR бота.
3. Перезапустить backend и bot.
4. Проверить `GET /api/v1/auth/me` с HMAC-заголовками для существующего
   `telegram_id`.
5. Проверить, что frontend с Bearer JWT работает как раньше.
6. Проверить, что запрос с испорченной подписью получает 401, а повтор
   nonce — 401.
7. Rollback: убрать `BOT_HMAC_SECRET` (bot-запросы начнут получать 503,
   JWT не затронут) и очистить `RATE_LIMIT_EXEMPT_NETWORKS`.

Миграций БД нет.

### 12.1. Сетевые предпосылки deployment

Код не меняет Docker-топологию. Перед включением нужно обеспечить, чтобы
бот мог достучаться до API, а API видел именно тот source IP, который
указан в `RATE_LIMIT_EXEMPT_NETWORKS`:

- `BACKEND_API_BASE_URL` указывает на реально доступный backend,
  например host-адрес для локального запуска или адрес в общей
  Docker-сети. Текущие compose-файлы `bot/` и `backend/` не имеют общей
  сети; для локальной проверки используйте URL, доступный из контейнера
  бота, либо добавьте общую сеть отдельным deployment-изменением.
- Если перед API стоит reverse proxy, `scope["client"]` будет IP прокси.
  В этом случае либо API должен получать реальный IP через доверенный
  proxy-механизм (отдельное решение), либо в исключения нужно добавить
  IP/CIDR прокси, что ослабит ограничение для всех клиентов за ним.
- Убедиться в фактическом `client_ip` можно по существующему логу
  `http.request.completed` (он связывает `client_ip` из ASGI scope).
- IP/CIDR должен быть настолько узким, насколько возможно; в Docker
  предпочтительны статический IP или отдельная сеть, а не широкий
  диапазон.

## 13. Решения, оставленные исполнителю

- Точный уровень лога для успешной bot-аутентификации (info/debug) и
  состав contextvars.
- Формат хранения распарсенных сетей в `RateLimitMiddleware` (список
  `ipaddress`-объектов против повторного парсинга).
- Обёртка сетевых ошибок `aiohttp` в bot-клиенте (`BackendUnavailableError`
  или прямое пробрасывание).
- Нужен ли `whoami` как отдельный метод или достаточно общего `request`.
