# Онбординг `/start` внешнего Telegram-бота (SDD Specification)

- Дата: 2026-11-16
- Статус: implemented
- Область: `bot/`
- Backend-контракт (источник истины):
  `/home/nyikolay/Projects/Milly/backend/docs/superpowers/specs/2026-11-16-bot-start-registration-design.md`
- Связанные документы:
  `bot/docs/superpowers/specs/2026-11-15-docker-compose-watch-design.md`,
  `backend/docs/superpowers/specs/2026-11-15-user-topics-design.md`

## 1. Контекст

Раздел фиксирует исходное состояние до реализации. До этой итерации
`/start` в `src/handlers/common.py` был нерабочей заготовкой:

- импорты `core.config` / `services.backend_client` не совпадали с
  пакетной схемой `src.*`;
- `backend_client.request()` вызывался без обязательных `method`,
  `path` и `telegram_id`;
- создавались только три темы, без `message_thread_id` и без регистрации
  в backend;
- inline-клавиатура создавалась, но не передавалась в `message.answer`;
- не было проверки, новый пользователь или существующий;
- ошибки Telegram проглатывались через `except: pass`.

Заготовка заменена реализацией из §7: `/start` живёт в
`src/handlers/start.py`, использует подписанный `BackendClient` и сервис
`create_topics`.

Backend предоставляет bot-only роут
`POST /api/v1/bot/registrations`, который по HMAC-подписи создаёт
пользователя или возвращает `is_new=false`. Реализованный `/start`
использует этот роут и проводит онбординг по сценарию ниже.

## 2. Цели

1. Зарегистрировать пользователя в backend при первом `/start`.
2. Для существующего пользователя отправить только
   `Привет {first_name}, я тут!`.
3. Для нового пользователя:
   - предупредить одним сообщением, что будут созданы четыре темы;
   - создать темы `Задачи`, `Напоминания`, `Финансы`, `Поддержка` в
     указанном порядке;
   - зарегистрировать каждую тему в backend через `POST /api/v1/topics`;
   - отправить финальное сообщение о возможностях с inline-кнопкой
     Mini App.
4. Сделать `/start` устойчивым к повторным нажатиям и частичным ошибкам:
   не создавать дубли, не ронять хендлер, не раскрывать секреты.
5. Исправить текущую заготовку: импорты, внедрение `Settings`, передачу
   `reply_markup`, обработку `message_thread_id`.
6. Покрыть хендлер, backend-клиент, топики и конфиг тестами.

## 3. Не-цели

- Не менять backend-контракт и Mini App.
- Не создавать темы в отдельных группах, каналах или чатах: используется
  `message.chat.id`.
- Не добавлять FSM-диалог, кнопки подтверждения и выбор тем.
- Не делать repair-сценарий для частично созданных тем в этой итерации.
- Не обновлять профиль существующего пользователя из бота.
- Не добавлять локализацию, новые языки и i18n.
- Не добавлять новые runtime-зависимости.
- Не создавать тему `workspaces`.

## 4. Рассмотренные подходы

1. **Вся логика в `cmd_start`.**
   Отклонено: хендлер смешивает копирайтинг, вызовы backend, Telegram и
   обработку ошибок; сложно тестировать отдельно.
2. **Хендлер + небольшой сервис создания тем** (выбран).
   `cmd_start` управляет ветками и сообщениями, а
   `src/services/onboarding.py` создаёт и регистрирует темы. Это
   сохраняет KISS и даёт отдельный тест на Telegram/backend-взаимодействие.
3. **FSM-онбординг с пошаговыми состояниями.**
   Отклонено: пользовательский сценарий линейный, состояние не нужно,
   Redis FSM усложняет повторные `/start`.
4. **Создавать темы до регистрации пользователя.**
   Отклонено: при ошибке регистрации останутся темы без пользователя;
   повторный `/start` создаст дубли. Сначала регистрация, затем темы.

## 5. Пользовательский сценарий

### 5.1. Существующий пользователь

`POST /api/v1/bot/registrations` вернул `is_new = false`.

Бот отправляет ровно одно сообщение:

```text
Привет {first_name}, я тут!
```

`first_name` экранируется для HTML parse mode. Темы не создаются,
Mini App-кнопка не отправляется.

Это правило распространяется и на пользователя, который уже был создан
через Mini App, но впервые пишет боту `/start`: backend считает его
существующим, поэтому бот только приветствует. Досоздание тем для таких
пользователей не входит в эту итерацию.

### 5.2. Новый пользователь

`POST /api/v1/bot/registrations` вернул `is_new = true`.

1. Бот отправляет предупреждение:

   ```text
   Сейчас создам 4 темы — «Задачи», «Напоминания», «Финансы» и «Поддержка», чтобы нам было удобно общаться.
   ```

2. Бот создаёт темы в `message.chat.id` в порядке:

   | Порядок | `TopicName` в backend | Название в Telegram |
   | --- | --- | --- |
   | 1 | `tasks` | `Задачи` |
   | 2 | `reminder` | `Напоминания` |
   | 3 | `finance` | `Финансы` |
   | 4 | `support` | `Поддержка` |

   Для каждой темы:

   ```python
   created = await bot.create_forum_topic(
       chat_id=message.chat.id,
       name=spec.title,
   )
   await backend_client.create_topic(
       user.id,
       name=spec.name,
       chat_id=message.chat.id,
       message_thread_id=created.message_thread_id,
   )
   ```

   `icon_color` и `icon_custom_emoji_id` не передаются.

3. Если все темы созданы и зарегистрированы, бот отправляет финальное
   сообщение:

   ```text
   Готово 🥳. Теперь давай я покажу, что умею — открывай Mini App кнопкой ниже ⬇️
   ```

   С inline-кнопкой:

   ```text
   Открыть Mini App
   ```

   `WebAppInfo(url=settings.web_app_url)`.

4. Если часть тем не удалось создать или зарегистрировать (ошибка
   Telegram, включая сетевые/retry-after, транспортная ошибка или таймаут
   backend, не-409 `BackendApiError` или некорректный 2xx-ответ), бот
   отправляет предупреждение:

   ```text
   Некоторые темы не удалось создать. Я всё равно покажу, что умею — попробуй открыть Mini App.
   ```

   Затем всё равно отправляет финальное сообщение с кнопкой. Ошибки
   логируются, но не раскрываются пользователю.

### 5.3. Ошибки регистрации

- Backend недоступен, вернул не-2xx, транспортную ошибку или таймаут
  запроса (`TimeoutError`):
  бот отправляет:

  ```text
  Не удалось завершить регистрацию. Попробуй ещё раз позже.
  ```

  Темы не создаются.
- `BACKEND_API_BASE_URL` / `BACKEND_HMAC_SECRET` не настроены:
  бот отправляет:

  ```text
  Сервис регистрации временно недоступен. Попробуй позже.
  ```

  Хендлер не должен падать из-за отсутствующего `backend_client`.
- `message.from_user` отсутствует: бот пишет warning в лог и
  завершает обработку без сообщения.

### 5.4. Повторный `/start`

Повторный `/start` для существующего пользователя всегда попадает в
ветку `is_new = false` и только приветствует. Дубли тем не создаются.
Если первая попытка создала пользователя, но не создала все темы, бот
не ремонтирует их автоматически в этой итерации.

## 6. Предусловия и конфигурация

### 6.1. Telegram

Топики в приватном чате доступны с Bot API 9.4 (февраль 2026) и требуют
включённого Threaded Mode у бота в BotFather. Признак —
`getMe().has_topics_enabled = true`.

Для форум-супергруппы бот должен быть администратором с правом
`can_manage_topics`; чат должен быть форумом (`is_forum = true`).

Если темы недоступны, `createForumTopic` вернёт ошибку. Бот логирует её,
показывает предупреждение из §5.2 и всё равно отправляет Mini App-кнопку.
Опциональная предпроверка `await bot.me()` и `has_topics_enabled`
допускается, но не обязательна для контракта.

### 6.2. Backend

Должны быть заданы:

- `BACKEND_API_BASE_URL` — например, `http://backend:8000/api/v1`;
- `BACKEND_HMAC_SECRET` — тот же секрет, что `BOT_HMAC_SECRET` в
  backend, минимум 32 символа;
- `BACKEND_REQUEST_TIMEOUT_SECONDS` — положительный таймаут.

Без пары URL + secret бот всё равно запускается, но `/start` отвечает
сообщением из §5.3.

### 6.3. Mini App

`WEB_APP_URL` обязателен, должен быть валидным `http(s)` URL и
валидируется в `Settings`. Для production ожидается HTTPS-URL Mini App.

## 7. Техническая раскладка

### 7.1. Файлы

- `src/handlers/start.py` — новый роутер и `cmd_start`.
- `src/handlers/common.py` — остаётся только `/help`; импорты,
  относящиеся к `/start`, удаляются.
- `src/handlers/__init__.py` — подключает `start_router` и
  `common_router`.
- `src/middlewares/services.py` — внедряет `settings` и
  `backend_client: BackendClient | None`; middleware устанавливается
  всегда.
- `src/core/dispatcher.py` — создаёт `BackendClient` при наличии
  конфигурации и всегда устанавливает `ServicesMiddleware`.
- `src/services/backend_client.py` — методы
  `register_telegram_user(...)` и `create_topic(...)`.
- `src/services/onboarding.py` — `TopicSpec`, `TOPIC_SPECS`,
  `TopicsSetupResult`, `create_topics(...)`.
- `src/core/config.py` — валидация `WEB_APP_URL`.
- `tests/conftest.py` — `WEB_APP_URL` в очистке env и в
  `make_settings`.
- `.env.example` — валидный placeholder `WEB_APP_URL`.
- `AGENTS.md` — актуализация структуры, конфига и runtime.

### 7.2. `BackendClient`

Новые convenience-методы:

```python
async def register_telegram_user(
    self,
    telegram_id: int,
    *,
    first_name: str,
    last_name: str | None = None,
    username: str | None = None,
    language_code: str | None = None,
    is_premium: bool = False,
    is_bot: bool = False,
    added_to_attachment_menu: bool | None = None,
    allows_write_to_pm: bool | None = None,
    photo_url: str | None = None,
) -> dict[str, Any]:
    """POST /bot/registrations with the signed Telegram id."""

async def create_topic(
    self,
    telegram_id: int,
    *,
    name: str,
    chat_id: int,
    message_thread_id: int,
    icon_color: int | None = None,
    icon_custom_emoji_id: str | None = None,
) -> dict[str, Any]:
    """POST /topics with the signed Telegram id."""
```

Оба метода используют существующий `request(...)`, поэтому HMAC-подпись,
таймаут, логирование и `BackendApiError` не меняются. Тело метода
`register_telegram_user` содержит все перечисленные поля; отсутствующие
у aiogram `photo_url` и `allows_write_to_pm` передаются как `None`.

### 7.3. `create_topics`

```python
@dataclass(frozen=True)
class TopicSpec:
    name: str
    title: str


TOPIC_SPECS: tuple[TopicSpec, ...] = (
    TopicSpec(name="tasks", title="Задачи"),
    TopicSpec(name="reminder", title="Напоминания"),
    TopicSpec(name="finance", title="Финансы"),
    TopicSpec(name="support", title="Поддержка"),
)


@dataclass(frozen=True)
class TopicsSetupResult:
    created: tuple[TopicSpec, ...]
    failed: tuple[TopicSpec, ...]


async def create_topics(
    bot: Bot,
    backend_client: BackendClient,
    *,
    telegram_id: int,
    chat_id: int,
) -> TopicsSetupResult:
    """Create and register the four onboarding topics."""
```

Поведение:

- Идёт по `TOPIC_SPECS` строго по порядку.
- `bot.create_forum_topic(chat_id=chat_id, name=spec.title)`.
- При `TelegramAPIError` (включая `TelegramNetworkError`,
  `TelegramRetryAfter` и другие подклассы) логирует
  `bot.onboarding.topic_create_failed`, добавляет тему в `failed` и
  продолжает.
- После успешного создания вызывает
  `backend_client.create_topic(...)` с `message_thread_id`.
- `BackendApiError` со статусом `409` считается успехом: тема уже
  зарегистрирована; логируется `bot.onboarding.topic_already_registered`.
- Другие `BackendApiError`, `aiohttp.ClientError`, таймаут запроса
  (`TimeoutError`, включая `asyncio.TimeoutError`) и `ValueError`
  (некорректный 2xx-ответ клиента) логируются как
  `bot.onboarding.topic_register_failed`, тема попадает в `failed`.
- Успешные темы добавляются в `created`.
- Функция не отправляет сообщения пользователю и не глотает
  исключения молча: всё логируется.

### 7.4. `cmd_start`

Порядок:

1. Проверить `message.from_user`; если `None` — log warning и return.
2. Проверить `backend_client`; если `None` — сообщение §5.3 и return.
3. Вызвать `register_telegram_user(...)` с полями `from_user`.
4. При ошибке backend (`BackendApiError`, `aiohttp.ClientError`, таймаут
   `TimeoutError`, `ValueError`) — сообщение §5.3 и return.
5. Если `is_new` ложно — сообщение §5.1 и return.
6. Отправить предупреждение §5.2.
7. Вызвать `create_topics(...)`.
8. Если `failed` непусто — отправить предупреждение §5.2.
9. Отправить финальное сообщение с `reply_markup` из §5.2.

Требования:

- `first_name` экранируется `html.escape` во всех сообщениях.
- `backend_client` и `settings` приходят из middleware, не создаются в
  хендлере.
- Хендлер не логирует токены, HMAC-подпись, тело регистрации или
  `first_name`.
- `reply_markup` передаётся именно в финальное сообщение.

### 7.5. Middleware и dispatcher

`ServicesMiddleware` меняется на:

```python
class ServicesMiddleware(BaseMiddleware):
    def __init__(
        self,
        backend_client: BackendClient | None,
        settings: Settings,
    ) -> None: ...

    async def __call__(self, handler, event, data):
        data["backend_client"] = self._backend_client
        data["settings"] = self._settings
        return await handler(event, data)
```

`create_dispatcher` всегда устанавливает middleware:

```python
backend_client: BackendClient | None = None
if settings.backend_api_base_url and settings.backend_hmac_secret is not None:
    backend_client = BackendClient(...)

dispatcher.update.outer_middleware(
    ServicesMiddleware(backend_client, settings)
)
```

Это гарантирует, что `cmd_start` получает `backend_client=None`, а не
падает из-за отсутствующего аргумента.

## 8. Тестирование

Bot:

- `tests/test_config.py`: `WEB_APP_URL` обязателен, принимает `http(s)`,
  отклоняет мусор, нормализует trailing slash.
- `tests/test_backend_client.py`:
  - `register_telegram_user` вызывает `POST /bot/registrations`, передаёт
    `telegram_id` в подпись и точное тело;
  - `create_topic` вызывает `POST /topics` с `name`, `chat_id`,
    `message_thread_id` и `None`-иконками;
  - ответы парсятся, ошибки пробрасываются.
- `tests/test_onboarding.py`:
  - четыре темы создаются в порядке `tasks`, `reminder`, `finance`,
    `support`;
  - каждая тема регистрируется с соответствующим `message_thread_id`;
  - `TelegramAPIError` на одной теме не мешает остальным;
  - `409` от backend считается успехом;
  - прочие ошибки backend попадают в `failed`;
  - сообщения пользователю не отправляются.
- `tests/test_start_handler.py`:
  - существующий пользователь — ровно одно сообщение, без тем;
  - новый пользователь — предупреждение до первого
    `create_forum_topic`, четыре темы, финальная кнопка;
  - валидация `is_new` — граница `BackendClient.register_telegram_user`
    (отсутствует/не bool → `ValueError`); хендлер считает существующим
    пользователем любое значение, кроме `true`, поэтому тест хендлера на
    ответ, который реальный клиент не может вернуть, не нужен;
  - backend-ошибка — сообщение и отсутствие тем;
  - `backend_client=None` — сообщение о недоступности;
  - `first_name` с HTML экранируется;
  - при частичной ошибке тем всё равно отправляется финальная кнопка.
- `tests/test_services_middleware.py`: внедряются и `backend_client`, и
  `settings`.
- `tests/test_dispatcher.py`: middleware устанавливается и без backend
  конфигурации, с `backend_client=None`.

## 9. Допущения и принятые решения

1. Backend-роут уже реализован по спеке
   `2026-11-16-bot-start-registration-design.md`.
2. Бот работает в приватном чате; Threaded Mode включён. Для групп
   поведение не отличается, но нужен форум и права.
3. `telegram_id` берётся из `message.from_user.id` и подписывается
   HMAC-клиентом; в теле регистрации его нет.
4. `timezone` и `bot_api_version` не отправляются: их заполнит Mini App.
5. Существующий пользователь не обновляется и не получает темы.
6. Частичная ошибка тем не откатывает регистрацию.
7. `workspaces` не создаётся.
8. Новые зависимости не добавляются.

## 10. Что остаётся на усмотрение реализатора

- Точные тексты лог-событий и имена тестов.
- Использовать ли предпроверку `bot.me().has_topics_enabled`; если да,
  она должна быть покрыта тестом и не мешать форум-группам.
- Внутренние детали `TopicSpec`/`TopicsSetupResult`.
- Формулировки докстрингов по шаблону `AGENTS.md`.

## 11. Критерии приёмки

1. Первый `/start` нового пользователя вызывает
   `POST /bot/registrations`, получает `is_new=true`, отправляет
   предупреждение, создаёт четыре темы в заданном порядке, регистрирует
   их через `POST /topics` и отправляет финальное сообщение с inline-
   кнопкой `WebAppInfo(settings.web_app_url)`.
2. Повторный `/start` существующего пользователя отправляет только
   `Привет {first_name}, я тут!`; тем и кнопки нет.
3. `first_name` экранируется; HTML-инъекция не выполняется.
4. Ошибка backend при регистрации не создаёт темы и показывает
   безопасное сообщение.
5. Ошибка Telegram/backend на отдельной теме логируется, не роняет
   остальные темы; финальная кнопка всё равно отправляется.
6. `409` при регистрации темы не считается ошибкой.
7. Бот запускается без backend-конфига; `/start` сообщает о
   недоступности, а не падает.
8. `WEB_APP_URL` валидируется; тесты и pre-commit проходят.
