# Просмотр и фильтрация логов в production: Loki + Grafana

- Дата: 2026-11-12
- Статус: на согласовании
- Область: `backend/` (отдельный compose-проект `observability/` + ротация логов в `compose.yml`)
- Реализацию не начинать без явной команды владельца.

## 1. Зачем это нужно

Production-стек пишет структурированные JSON-логи structlog в stdout контейнеров
`api`, `worker` и `scheduler`. Единственный способ их прочитать сейчас —
`docker compose logs` на сервере: контейнеры перемешаны, нет истории после
перезапуска/ротации, нельзя найти конкретный `request_id`, `user_id` или сбой
доставки напоминаний после факта.

Цель — отдельный наблюдательный стек на том же сервере: собрать логи всех
контейнеров приложения, хранить 30 дней и дать поиск/фильтрацию через Grafana
без изменений в приложении.

## 2. Цели

1. Централизованный сбор stdout всех контейнеров проекта `milly-backend`
   (`api`, `worker`, `scheduler`, `migrate`), включая логи после их перезапуска.
2. Хранение логов 30 дней с автоматической очисткой.
3. Поиск в Grafana по времени, сервису, уровню, `request_id`, `user_id`,
   `event`, `status_code`, `duration_ms` и произвольной подстроке.
4. Готовый провижненный дашборд для типовых вопросов: ошибки, медленные
   запросы, сбои напоминаний, auth-события, падения задач.
5. Ограничение роста Docker-логов на диске (json-file rotation).
6. Изоляция: Loki и Alloy наружу не публикуются, Grafana доступна только
   через HTTPS reverse proxy владельца сервера.

## 3. Не-цели

- Метрики, трейсинг, алерты, Sentry: задача только про чтение логов.
- Изменение формата, имён событий или полей логирования в приложении.
- Изменения HTTP API, схемы БД, бизнес-логики.
- Настройка TLS/reverse proxy: владелец ставит HTTPS на сервере сам.
  Наш контракт — Grafana на `127.0.0.1:3000` и документация требований к прокси.
- Развёртывание на production-сервере: владелец делает его сам позже.
  Реализация даёт файлы, README и локальную проверку; в прод ничего не
  выкатывается.
- Сбор логов инфраструктуры (`db`, `pgbouncer`, `nats`, `redis`) и логов самого
  observability-стека: при необходимости добавляется одним правилом Alloy.
- Мультисерверная агрегация и внешние managed-сервисы логирования.
- Backfill логов, которых уже нет в Docker: стек видит только то, что
  доступно Docker с момента запуска Alloy.
- Гарантия exactly-once: доставка at-least-once, после перезапуска Alloy
  возможны редкие дубликаты. Гарантированный сбор логов одноразового
  контейнера `migrate` не требуется: discovery обновляется периодически, и
  короткоживущий контейнер может быть не замечен — это best-effort.

## 4. Рассмотренные подходы

1. **Loki + Alloy + Grafana отдельным compose-проектом на том же сервере
   (выбран).** Даёт историю, LogQL-поиск по любым JSON-полям и дашборды;
   приложение не меняется; стек изолирован.
2. **Dozzle поверх Docker-логов.** Отклонён: нет хранения истории и поиска по
   полям, только live-tail; не отвечает на вопрос «что было вчера».
3. **Docker Loki logging driver.** Отклонён: требует правки каждого сервиса
   приложения, связывает запуск контейнеров с доступностью Loki и при
   недоступности Loki влияет на работу приложения.
4. **Promtail вместо Alloy.** Отклонён: Promtail EOL, Alloy — поддерживаемый
   преемник.
5. **Alloy читает файлы `/var/lib/docker/containers/*/*-json.log`.** Отклонён:
   требует root, имена контейнеров восстанавливаются из ID, парсинг формата
   Docker хрупок.
6. **Внешний managed-сервис (Grafana Cloud, Better Stack и т.п.).** Отклонён:
   данные покидают сервер, внешняя зависимость и стоимость.

## 5. Архитектура

Отдельный compose-проект `milly-observability` в каталоге `observability/`
репозитория. Тот же Docker host, что и `milly-backend`, но своя сеть и свои
volumes. Приложение о проекте не знает.

```
milly-backend (уже есть)                milly-observability (новый)
┌─────────────────────────────┐         ┌──────────────────────────────┐
│ api ─┐                      │ Docker  │ docker-socket-proxy (ro API) │
│ worker ├─ stdout → json-file│◄──API───│   ▲                          │
│ scheduler ┘                 │         │ alloy ──push──► loki:3100    │
└─────────────────────────────┘         │                 ▲            │
                                        │ grafana:3000 ───┘            │
                                        │   ▲ 127.0.0.1:3000           │
                                        └───┼──────────────────────────┘
                                            │ HTTPS reverse proxy (владелец)
```

### 5.1 Сервисы observability-стека

- `docker-socket-proxy` (`tecnativa/docker-socket-proxy`): read-only доступ к
  Docker API. Разрешены только `CONTAINERS=1`, `EVENTS=1`, `INFO=1`,
  `NETWORKS=1`, `PING=1`. `NETWORKS` обязателен: discovery Alloy запрашивает
  сети контейнеров, без него refresh падает с `403 Forbidden` и логи не
  собираются. Монтирует `/var/run/docker.sock:ro`; наружу не публикуется.
- `alloy` (`grafana/alloy`): discovery контейнеров проекта `milly-backend` и
  чтение их логов через Docker API по `tcp://docker-socket-proxy:2375`.
  - Labels потока: `compose_project`, `compose_service`, `container`, `job="docker"`.
  - Фильтр discovery: `com.milly...` нет — используется стандартный label
    Docker Compose `com.docker.compose.project=milly-backend`. Второе
    keep-правило оставляет только сервисы `api|worker|scheduler|migrate` по
    label `com.docker.compose.service`, поэтому контейнеры инфраструктуры
    (`db`, `pgbouncer`, `nats`, `redis`) в Loki не попадают.
  - Usage reporting отключён флагом `--disable-reporting`.
  - Позиции чтения хранятся в volume `alloy-data`, поэтому перезапуск Alloy не
    теряет место чтения.
  - `request_id`, `user_id`, `event`, `level` **не** становятся labels: это
    high-cardinality поля, они извлекаются в LogQL через `| json`.
  - В `loki.write` включён WAL, чтобы переживать короткие недоступности Loki.
    Доставка at-least-once: дубликаты после перезапуска Alloy допустимы.
    WAL в Alloy 1.21 помечен experimental, поэтому Alloy запускается с
    `--stability.level=experimental`; других экспериментальных возможностей
    конфиг не использует.
- `loki` (`grafana/loki`): single-binary, filesystem storage, TSDB schema v13.
  - Порт 3100 доступен только внутри сети compose; наружу не публикуется.
  - Retention `LOKI_RETENTION` (по умолчанию `720h` = 30 дней), компактор
    включён, `delete_request_store: filesystem`.
  - `reject_old_samples_max_age: 168h`, `max_query_series: 5000`.
  - Телеметрия Loki отключена (`analytics.reporting_enabled: false`).
  - Образ Loki distroless: shell, wget и curl внутри нет, поэтому Docker
    healthcheck для него не задаётся. `grafana` и `alloy` зависят от Loki
    через `condition: service_started`; готовность проверяется запросом
    `/loki/api/v1/status/buildinfo` и реальным push/query. `/ready` в
    single-binary Loki 3.6 остаётся `503` («waiting for 15s after being
    ready») при работающем ingestion — на него не опираемся.
- `grafana` (`grafana/grafana`):
  - Bind `GRAFANA_BIND` (по умолчанию `127.0.0.1`): порт `3000` — только для
    reverse proxy владельца.
  - Провижнинг как код: datasource Loki (`http://loki:3100`, default) и
    дашборд `milly-logs` из JSON.
  - `GF_SERVER_ROOT_URL`/`GF_SERVER_DOMAIN` из env для корректных ссылок за
    HTTPS-прокси.
  - Один общий admin-аккаунт (`GRAFANA_ADMIN_USER`/`GRAFANA_ADMIN_PASSWORD` из
    `observability/.env`); отдельных пользователей и ролей нет. Анонимный
    доступ и регистрация выключены, `.env` не коммитится.

### 5.2 Конфигурация и секреты

`observability/.env.example` (коммитится) и `observability/.env` (gitignored):

| Переменная | Назначение | Значение по умолчанию |
| --- | --- | --- |
| `GRAFANA_ADMIN_USER` | Логин администратора | `admin` |
| `GRAFANA_ADMIN_PASSWORD` | Пароль администратора | обязателен, без дефолта |
| `GRAFANA_ROOT_URL` | Внешний URL за прокси | `https://logs.example.com` |
| `GRAFANA_DOMAIN` | Домен для ссылок/куки | `logs.example.com` |
| `GRAFANA_BIND` | Интерфейс публикации Grafana | `127.0.0.1` |
| `LOKI_RETENTION` | Срок хранения | `720h` |

Loki-конфиг использует `${LOKI_RETENTION}` с флагом `-config.expand-env=true`.

### 5.3 Ротация логов приложения

В `compose.yml` добавляется anchor:

```yaml
x-logging: &default-logging
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"
```

`logging: *default-logging` добавляется сервисам `api`, `worker`, `scheduler`,
`migrate`. Loki хранит историю, Docker — только буфер неотправленного; без
ротации json-file может неограниченно занимать диск. Применение требует
пересоздания контейнеров (`docker compose up -d`).

### 5.4 Дашборд `milly-logs`

Переменные: `service` (label values `compose_service`), `search` (textbox для
`request_id`/`user_id`/подстроки), `request_id` (textbox для трассировки одного
запроса).

Панели и LogQL (примеры; точные формулировки — на усмотрение реализатора):

- Поток логов по уровням:
  `sum by (level) (count_over_time({compose_project="milly-backend"} | json [$__auto]))`.
- Ошибки и warnings: `{compose_project="milly-backend", compose_service=~"$service"} | json | level=~"error|warning"`.
- 5xx запросы:
  `{compose_service="api"} | json | event="http.request.completed" | status_code >= 500`.
- Медленные запросы:
  `{compose_service="api"} | json | event="http.request.completed" | duration_ms > 1000`.
- Трассировка запроса:
  `{compose_project="milly-backend"} | json | request_id="$request_id" | request_id!=""`
  (guard не даёт пустому textbox совпасть со всеми записями).
- Доставка напоминаний:
  `{compose_service="worker"} | json | event=~"task.reminder_delivery_failed|task.reminder_dispatch_summary"`.
- Auth-события:
  `{compose_project="milly-backend"} | json | event=~"auth.login.failed|admin.login.failed|auth.refresh_rejected|admin.logout"`.
- Упавшие задачи:
  `{compose_service=~"worker|scheduler"} | json | event="task.finished" | is_err="true"`
  (`| json` извлекает JSON-булевы как строки).

### 5.5 Ресурсы и объём

Сервер — всего 4 GB RAM, и на нём кроме backend будут frontend и bot.
Нагрузка небольшая, поэтому стек обязан быть экономным и иметь жёсткие
потолки памяти:

| Сервис | `mem_limit` | `GOMEMLIMIT` | Типичное потребление |
| --- | --- | --- | --- |
| `loki` | `256m` | `192MiB` | 100–150 MB |
| `grafana` | `256m` | `192MiB` | 120–200 MB |
| `alloy` | `128m` | — | 50–80 MB |
| `docker-socket-proxy` | `32m` | — | < 20 MB |

Суммарный жёсткий предел — около 672 MB, типичное потребление — 300–400 MB.
`GOMEMLIMIT` — мягкий ориентир для Go-рантайма, `mem_limit` — жёсткий
контейнерный лимит. CPU-лимиты не задаются: нагрузка низкая, а жёсткий
`cpus` может замедлить Grafana на редких тяжёлых запросах.

Retention по умолчанию — 30 дней. Если на сервере заканчивается диск,
владелец уменьшает `LOKI_RETENTION` (например, `336h` или `168h`) и
перезапускает Loki. В README добавляются команды проверки размера volume
(`docker system df -v`, путь
`/var/lib/docker/volumes/milly-observability_loki-data/_data`) и
рекомендация держать свободными не менее нескольких GB.

## 6. Reverse proxy: требования к владельцу

- Прокси терминирует TLS и проксирует на `127.0.0.1:3000` (если прокси — тоже
  контейнер, он подключается к сети `milly-observability_observability` и
  проксирует на `grafana:3000`, либо `GRAFANA_BIND` меняется на `0.0.0.0`
  с закрытием порта файрволом).
- Передавать `Host` и `X-Forwarded-Proto: https`; не срезать `Authorization`.
- Поддержать WebSocket upgrade для `/api/live/ws` (Grafana Live).
- `GRAFANA_ROOT_URL` должен совпадать с внешним URL, иначе ломаются ссылки,
  OAuth-редиректы и куки.
- Grafana остаётся со своим логином; дополнительный basic-auth на прокси
  опционален.

## 7. Файлы

Новые:

- `observability/compose.yml`
- `observability/.env.example`
- `observability/loki/config.yaml`
- `observability/alloy/config.alloy`
- `observability/grafana/provisioning/datasources/loki.yaml`
- `observability/grafana/provisioning/dashboards/dashboards.yaml`
- `observability/grafana/dashboards/milly-logs.json`

Изменяемые:

- `compose.yml` — anchor ротации и `logging` у сервисов приложения.
- `.gitignore` — проверить, что существующие правила уже игнорируют
  `observability/.env` и не игнорируют `observability/.env.example`;
  отдельное изменение не требуется.
- `README.md` — раздел «Логи в production»: запуск, доступ, примеры LogQL,
  HTTPS-требования, диагностика.

## 8. Проверка

- `docker compose -f observability/compose.yml config` и `docker compose config`
  проходят без ошибок.
- Локальная проверка: стек поднимается, `curl 127.0.0.1:3000/api/health`
  отвечает, Loki `buildinfo` отвечает, лимиты памяти видны в `docker inspect`.
  Проверка выполняется локально; на прод-сервер ничего не выкатывается.
- Loki `-verify-config` и `alloy validate` проходят на итоговых конфигах.
- Интеграция: синтетический контейнер с labels проекта `milly-backend`
  появляется в Loki с labels `compose_project`, `compose_service`,
  `container` и фильтруется по `request_id`.
- Локально после реального запроса к API событие `http.request.completed`
  появляется в Grafana; фильтр по `request_id` из заголовка `X-Request-ID`
  возвращает записи запроса.
- После запроса к API событие `http.request.completed` появляется в Grafana в
  течение нескольких секунд; фильтр по `request_id` возвращает все записи
  запроса.
- События `worker` и `scheduler` видны с корректным `compose_service`.
- Перезапуск Alloy не теряет поток (позиции в volume); редкие дубликаты
  допустимы по контракту at-least-once.
- Retention-конфигурация принята Loki, компактор включён.
- Приложение не меняло поведение: `poetry run pytest -q`,
  `poetry run ruff check .`, `poetry run ruff format --check src tests`,
  `poetry run mypy src tests`, `graphify update .`.

## 9. Риски и ограничения

- Docker socket — root-эквивалент; снижается read-only прокси с минимальным
  набором разрешений. Если прокси окажется несовместим с discovery Alloy,
  fallback — прямой mount `/var/run/docker.sock:ro` (задокументировать).
- Диск Loki растёт при сбое retention/компактора; в README — команда проверки
  размера volume и изменения retention.
- `| json` на каждом запросе тратит CPU на парсинг; для текущего объёма
  приемлемо. При росте — structured metadata или labels для `level`.
- Логи, существовавшие до первого запуска Alloy и уже удалённые ротацией
  Docker, недоступны.
- Grafana/Loki/Alloy — новые образы; версии фиксируются при реализации:
  `grafana/loki:3.6.20`, `grafana/alloy:v1.21.3`, `grafana/grafana:13.3.1`,
  `tecnativa/docker-socket-proxy:0.3.0`. Обновление — отдельной задачей.
- WAL Alloy — experimental-возможность; для неё включён
  `--stability.level=experimental`. При обновлении Alloy проверить, что WAL
  не изменил конфигурацию или не стал GA.
- На сервере всего 4 GB RAM вместе с frontend и bot. Если после запуска
  стека начнётся нехватка памяти, владелец может дополнительно снизить
  `mem_limit`/`GOMEMLIMIT` Loki и Grafana или уменьшить retention; это
  документируется в README.

## 10. Что остаётся на усмотрение реализатора

- Точные patch-теги образов и структура файлов провижнинга.
- Формулировки панелей и их раскладка в дашборде.
- Точные значения лимитов Loki, если дефолты окажутся неудачными на сервере.
- Раздел README: структура и объём примеров.
