# Топики пользователя

- Дата: 2026-11-15
- Статус: согласовано
- Область: `backend/`
- Потребитель контракта: внешний Telegram-бот → Milly backend API

## 1. Зачем это нужно

Бот создаёт для пользователя форумные топики в Telegram (`createForumTopic`)
и должен сохранять их в backend, чтобы другие сценарии — напоминания,
финансы, поддержка, задачи и воркспейсы — могли адресовать сообщения в нужный
топик. Запись привязана к пользователю и его Telegram-профилю.

Создание топика в Telegram остаётся на стороне бота. Backend не вызывает
Telegram Bot API: бот присылает уже созданный топик и его идентификаторы.

## 2. Цели

1. Добавить таблицу `user_topics` с привязкой к `users` и
   `telegram_profiles`.
2. Добавить `POST /api/v1/topics` для сохранения созданного ботом топика.
3. Добавить `GET /api/v1/topics` для чтения топиков текущего пользователя.
4. Использовать существующий `CurrentAccessDep`: endpoint работает и с JWT
   Mini App, и с HMAC-подписью бота.
5. Валидировать имя топика, `icon_color`, `chat_id` и `message_thread_id`.
6. Запретить дубли: один топик данного имени на пользователя и один
   Telegram-тред на чат.
7. Покрыть модель, миграцию, сервис, репозиторий, мапперы и API тестами.

## 3. Не-цели

- Не вызывать Telegram Bot API из backend и не хранить bot token в этом
  сценарии.
- Не добавлять обновление и удаление топиков в этой итерации.
- Не добавлять пагинацию: у пользователя не больше пяти топиков.
- Не добавлять отдельный bot-only API: бот использует обычные
  пользовательские роуты.
- Не менять существующие роуты, auth и rate limit.
- Не добавлять soft-delete и историю топиков.

## 4. Рассмотренные подходы

1. **Backend сам создаёт топик через `createForumTopic`.** Отклонено:
   дублирует ответственность бота, требует сетевого клиента, bot token и
   обработки ошибок Telegram; при этом `message_thread_id` всё равно нужно
   хранить.
2. **Внешний бот создаёт топик и присылает данные в backend** (выбран).
   Telegram-часть остаётся у бота, backend хранит и отдаёт метаданные.
3. **Таблица только как конфиг без идентификаторов Telegram.** Отклонено:
   запись бесполезна для адресации сообщений в конкретный топик.

## 5. Решение

### 5.1. Таблица `user_topics`

| Колонка | Тип | Ограничения |
| --- | --- | --- |
| `id` | `BIGINT` | identity, PK |
| `user_id` | `BIGINT` | FK `users.id` `ON DELETE CASCADE`, not null |
| `telegram_profile_id` | `BIGINT` | FK `telegram_profiles.id` `ON DELETE CASCADE`, not null |
| `name` | `VARCHAR(16)` | not null, check по пяти значениям |
| `chat_id` | `BIGINT` | not null; допускает отрицательные ID супергрупп |
| `message_thread_id` | `BIGINT` | not null, `> 0` |
| `icon_color` | `BIGINT` | nullable, check по шести допустимым цветам |
| `icon_custom_emoji_id` | `VARCHAR(32)` | nullable, только цифры |
| `created_at` | `TIMESTAMPTZ` | not null, default `now()` |
| `updated_at` | `TIMESTAMPTZ` | not null, default `now()` |

Ограничения:

- `UNIQUE (user_id, name)` — один топик каждого имени на пользователя.
- `UNIQUE (chat_id, message_thread_id)` — один и тот же Telegram-тред нельзя
  зарегистрировать дважды.
- `CHECK name IN ('reminder', 'finance', 'support', 'tasks', 'workspaces')`.
- `CHECK icon_color IS NULL OR icon_color IN (7322096, 16766590, 13338331,
  9367192, 16749490, 16478047)`.
- `CHECK message_thread_id > 0`.
- Индекс `ix_user_topics_user_id` для выборки списка пользователя.

Допустимые цвета взяты из описания `createForumTopic`:

| RGB | Значение |
| --- | --- |
| `0x6FB9F0` | 7322096 |
| `0xFFD67E` | 16766590 |
| `0xCB86DB` | 13338331 |
| `0x8EEE98` | 9367192 |
| `0xFF93B2` | 16749490 |
| `0xFB6F5F` | 16478047 |

### 5.2. API

`POST /api/v1/topics` — `201 Created`

```json
{
  "name": "reminder",
  "chat_id": -1001234567890,
  "message_thread_id": 42,
  "icon_color": 7322096,
  "icon_custom_emoji_id": "5368324170671202286"
}
```

```json
{
  "id": 1,
  "name": "reminder",
  "chat_id": -1001234567890,
  "message_thread_id": 42,
  "icon_color": 7322096,
  "icon_custom_emoji_id": "5368324170671202286",
  "created_at": "2026-11-15T10:00:00Z",
  "updated_at": "2026-11-15T10:00:00Z"
}
```

`GET /api/v1/topics` — `200 OK`

```json
{
  "items": [
    {
      "id": 1,
      "name": "reminder",
      "chat_id": -1001234567890,
      "message_thread_id": 42,
      "icon_color": 7322096,
      "icon_custom_emoji_id": null,
      "created_at": "2026-11-15T10:00:00Z",
      "updated_at": "2026-11-15T10:00:00Z"
    }
  ]
}
```

Поведение:

- `user_id` берётся только из проверенного `CurrentAccessDep`.
- `telegram_profile_id` не принимается из запроса: сервис находит профиль по
  `user_id`.
- Список сортируется по `name`, затем по `id`; пагинации нет.
- Повторная пара `(user_id, name)` возвращает `409 conflict`.
- Невалидные `name`, `icon_color`, `message_thread_id` или
  `icon_custom_emoji_id` дают `422 validation_error`.
- Если у пользователя нет Telegram-профиля, возвращается `401 unauthorized`.
- Отдельный `GET /topics/{id}` не добавляется: список ограничен пятью
  записями и клиент может найти нужный топик по `name`.

### 5.3. Слои и файлы

- `domain/entities.py` — `UserTopic`.
- `domain/enums.py` — `TopicName` и `TopicIconColor`.
- `application/ports/topics.py` — порт `TopicRepository`.
- `application/topics/service.py` — `TopicService`.
- `infrastructure/persistence/sqlalchemy/topic_repository.py` — адаптер.
- `infrastructure/persistence/sqlalchemy/mappers.py` — маппинг ORM ↔ domain.
- `composition/topics.py` — сборка `TopicService`.
- `api/deps.py` — `TopicServiceDep`.
- `api/topic_schemas.py` — `TopicCreate`, `TopicResponse`,
  `TopicListResponse`.
- `api/mappers/topics.py` — `topic_response`.
- `api/routes/topics.py` — `StandardizedAPIRouter` с тегом `topics`.
- `api/router.py` — подключение роутера.
- `models/user_topic.py` и `models/__init__.py` — ORM-модель.
- `alembic/versions/0008_user_topics.py` — миграция.

Сервис не коммитит: запись идёт через `flush()`, транзакцией владеет
request-scoped сессия.

### 5.4. Валидация

- `name` — строго одно из пяти значений; `TopicName` в Pydantic-схеме.
- `chat_id` — 64-битное целое; отрицательные значения разрешены.
- `message_thread_id` — целое `> 0` и в пределах `BIGINT`.
- `icon_color` — только шесть значений из Bot API.
- `icon_custom_emoji_id` — необязательная строка из цифр длиной 1–32.
- `telegram_profile_id` всегда вычисляется на сервере.
- Дубли проверяются сервисом, а уникальные ограничения БД остаются
  защитой от гонок.

## 6. Тестирование

- Модель: таблица зарегистрирована, колонки, FK, check- и unique-ограничения.
- Миграция: цепочка `0007 → 0008`, upgrade создаёт таблицу, downgrade удаляет.
- Сервис: создание с профилем, `409` при дубле, `401` без профиля, список
  делегируется репозиторию.
- Репозиторий: insert возвращает сгенерированный ID, список фильтрует по
  пользователю и сортирует, поиск по имени, поиск профиля.
- Мапперы: ORM → domain и domain → API.
- API: `201` на создание, `200` на список, `401`, `409`, `422` на невалидные
  поля; проверка отсутствия чужих данных и утечек в `details`.

## 7. Допущения

1. В списке имён пять значений, несмотря на формулировку «4 варианта» в
   запросе. Если одно имя лишнее, его нужно убрать до реализации.
2. `chat_id` — числовой ID чата, а не `@username`: username может меняться,
   а для отправки сообщений нужен стабильный ID.
3. Бот присылает `message_thread_id` из ответа `createForumTopic`; без него
   backend не сможет адресовать сообщения в топик.
4. Один пользователь может иметь только один топик каждого имени.

## 8. Что остаётся на усмотрение реализатора

- Точные формулировки докстрингов и имена тестов.
- Формат ошибок сервиса в рамках существующего `ErrorCode`.
- Необходимость отдельной admin-вьюхи для `user_topics` (в текущем объёме не
  требуется).
