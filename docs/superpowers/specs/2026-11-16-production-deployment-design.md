# Milly: production deployment design

Date: 2026-11-16
Status: approved and implemented
Scope: root deployment layer only; product code changes are limited to production hardening of the frontend Docker image.

> Update 2026-11-16: структура репозитория изменена — `backend/`, `bot/`, `frontend/` теперь входят в монорепозиторий Milly. Историческое ограничение в разделе 5 о том, что корень не является git-репозиторием, больше не действует. См. `docs/superpowers/specs/2026-11-16-monorepo-migration-design.md`.

## 1. Intent

Развернуть Milly на одном Linux-сервере через Docker Compose:

- nginx принимает HTTP/HTTPS на портах 80/443 и маршрутизирует трафик;
- TLS-сертификат Let's Encrypt выпускается и продлевается автоматически;
- Telegram-бот работает через webhook;
- frontend, backend и bot собираются из существующих Dockerfile;
- секреты не попадают в образы и в git;
- деплой воспроизводим одной командой, обновление и диагностика описаны.

## 2. Why

Сейчас в репозитории есть три независимых dev-стека (`backend/`, `bot/`, `frontend/`) и нет единой production-точки входа. Нужен один compose-файл, который поднимает весь Milly за nginx, не использует dev-override и не публикует внутренние порты наружу.

## 3. Goals

1. Один домен `https://DOMAIN/`:
   - `/` — frontend (React Router SSR, порт 3000);
   - `/api/v1/...` — backend FastAPI (порт 8000);
   - `/admin` — SQLAdmin backend;
   - `/webhook` — webhook aiogram-бота (порт 8080).
2. Один сертификат Let's Encrypt на домен; HTTP редиректит на HTTPS, ACME challenge доступен по HTTP.
3. Same-origin для браузера: CORS не нужен, refresh-cookie backend работает без cross-site настроек.
4. Webhook регистрируется ботом автоматически при старте (`set_webhook`), секрет webhook проверяется aiogram.
5. Бот ходит в backend по внутренней сети, подписывает запросы HMAC и не упирается в rate limit.
6. Uvicorn доверяет proxy headers только от nginx: `request.url.scheme` становится `https`, Origin-check и secure-cookie работают.
7. Все stateful-сервисы имеют named volumes, healthcheck, `restart: unless-stopped`, лимиты docker-логов.
8. Наружу опубликованы только 80/443 nginx.

## 4. Non-goals

- Kubernetes, Swarm, multi-host, HA, zero-downtime deploy.
- CI/CD pipeline и автоматический pull образов.
- Перенос существующих данных из dev/docker volumes.
- Observability-стек `backend/observability` (Loki/Grafana) в этом изменении.
- Автоматический off-site backup (даём скрипт и cron-инструкцию, но не внешнее хранилище).
- Изменение бизнес-логики backend/bot/frontend.

## 5. Constraints and findings

- Root-каталог не является git-репозиторием; `backend/`, `bot/`, `frontend/` — отдельные репозитории. Deployment-файлы лежат в корне и версионируются отдельно по решению владельца.
- Frontend SSR не вызывает API в loader/action: данные грузятся в браузере. Поэтому относительный `VITE_API_BASE_URL=/api/v1` за nginx работает без SSR-прокси.
- Backend проверяет `Origin` на `/api/v1/auth/*` через `request.url.scheme://request.url.netloc`. Без доверия `X-Forwarded-Proto` запрос с `Origin: https://DOMAIN` получит 403.
- Backend rate limit берёт IP из ASGI `client`, а не из заголовков. Uvicorn должен подменять client по `X-Forwarded-For`, доверяя только nginx.
- `AllowedHostsMiddleware` игнорирует порт. Боту нужен внутренний Host, поэтому в `ALLOWED_HOSTS` входят `DOMAIN`, `api-internal` и `api`.
- Bot использует собственный Redis для FSM. Backend Redis имеет пароль; смешивать их не нужно.
- Telegram Mini App открывается в iframe на `web.telegram.org`, поэтому нельзя ставить `X-Frame-Options: DENY/SAMEORIGIN` или CSP `frame-ancestors 'self'` на frontend-ответы.
- Telegram требует HTTPS и порт 443/80/88/8443 для webhook; используем 443.
- Backend production-валидация требует: `DEBUG=false`, реальный токен с `:`, `AUTH_JWT_SECRET >= 32` без `change-me`, `AUTH_REFRESH_COOKIE_SECURE=true`, `ADMIN_PASSWORD` либо пустой, либо `>= 16` без `change-me`.
- `BOT_HMAC_SECRET` должен быть `>= 32` и отличаться от JWT и bot token.
- Пароли, встраиваемые в `DATABASE_URL`/`REDIS_URL`, должны быть URL-safe. Генерируем hex.
- Postgres 18 official image хранит данные в `/var/lib/postgresql`; volume монтируется туда.
- Docker Compose v2.20+ (фактически проверяем на установленной версии) и Docker Engine с плагином compose.
- Предполагается прямой публичный IPv4 сервера без CDN/внешнего балансировщика. Если появится Cloudflare/LB, нужно отдельно настроить real IP, trusted proxies и TLS-режим; в этой поставке не покрывается.
- Минимальные характеристики хоста: 2 vCPU, 4 GB RAM, 20 GB SSD. Жёсткие resource limits в Compose не ставятся, чтобы не провоцировать OOM на небольшом VPS; при необходимости добавляются отдельно.
- Клиенты: нативные Telegram-клиенты (iOS/Android/Desktop) поддерживаются полностью. В `web.telegram.org` приложение открывается в iframe; первичная авторизация через `initData` работает, но cross-site refresh-cookie не гарантируется (backend явно не поддерживает `SameSite=None`). Постоянная сессия между перезапусками гарантируется только в same-origin/нативных клиентах; поддержка web-сессии — отдельная задача вне деплоя.
- SQLAdmin включён по умолчанию с сильным `ADMIN_PASSWORD`; страница `/admin` доступна публично через nginx. IP/VPN-ограничение не входит в эту поставку.
- Backup scope: PostgreSQL (`pg_dump -Fc`). `.env.production` и `deploy/certbot/conf` копируются отдельно силами оператора. Bot Redis (FSM) и NATS не бэкапятся; при необходимости — отдельный план.

## 6. Approaches considered

### A. Один корневой `compose.prod.yml` (выбран)

Все сервисы, nginx и certbot описаны в одном production-файле. Build contexts указывают на `./backend`, `./bot`, `./frontend`, `./deploy/nginx`.

Плюсы:
- один project name `milly`, одна команда;
- невозможно случайно применить `backend/compose.override.yml` (dev-режим);
- нет конфликтов имён `redis` между backend и bot;
- сети, порты и зависимости видны целиком.

Минусы:
- сервисы backend частично дублируются из `backend/compose.yml`; при изменении инфраструктуры backend нужно синхронизировать два файла.

### B. Переиспользовать `backend/compose.yml` и `bot/docker-compose.yml` + тонкий edge-compose

Плюсы: меньше дублирования.
Минусы: у bot и backend есть одноимённый сервис `redis` с разными настройками; Compose merge не позволяет удобно убрать опубликованные dev-порты; легко случайно подхватить `compose.override.yml`; сложнее читать. Не выбран.

### C. Три отдельных compose-проекта + nginx на хосте

Плюсы: минимальные изменения в подпроектах.
Минусы: ручное создание общих external-сетей, три команды деплоя, nginx и сертификаты живут вне compose, сложнее воспроизводимость. Не выбран.

### TLS: certbot webroot + bootstrap-конфиг (выбран)

Nginx стартует с HTTP-only bootstrap-конфигом, если сертификата ещё нет. Certbot выпускает сертификат через webroot (`/.well-known/acme-challenge/`), после чего nginx перезапускается с полным TLS-конфигом. Продление делает контейнер certbot, nginx периодически перечитывает сертификаты.

Альтернатива — `certbot --standalone` до старта nginx — требует отдельного простоя порта 80 и усложняет renew. Не выбран.

### Secrets: `.env.production` с правами 600 (выбран)

Для одного хоста это стандартный и прозрачный вариант. Docker secrets/Swarm добавили бы инфраструктуру, но на single-host Compose секреты всё равно оказались бы в env контейнеров.

## 7. Target architecture

### 7.1 Services

| Service | Image/build | Networks | Published ports | Purpose |
|---|---|---|---|---|
| `db` | `postgres:18-alpine` | `data` | — | PostgreSQL |
| `pgbouncer` | `edoburu/pgbouncer` (pinned) | `app`, `data` | — | pooling для API/worker |
| `nats` | `nats:2.10-alpine` | `app` | — | Taskiq broker |
| `redis` | `redis:8-alpine` | `app` | — | backend result backend + bot nonce store |
| `bot-redis` | `redis:8-alpine` | `internal` | — | FSM storage бота |
| `migrate` | backend runtime | `app`, `data` | — | `alembic upgrade head`, one-shot |
| `api` | backend runtime | `edge`, `internal`, `app` | — | FastAPI |
| `worker` | backend runtime | `app` | — | Taskiq worker |
| `scheduler` | backend runtime | `app` | — | Taskiq scheduler |
| `bot` | bot runtime | `edge`, `internal` | — | aiogram webhook |
| `frontend` | frontend runtime | `edge` | — | React Router SSR |
| `nginx` | custom nginx | `edge` (fixed IP) | `80:80`, `443:443` | TLS + reverse proxy |
| `certbot` | `certbot/certbot` (pinned) | default | — | issue/renew |

### 7.2 Networks

| Network | Subnet | Members | Notes |
|---|---|---|---|
| `edge` | `172.30.0.0/24` | nginx (`.10`), api, bot, frontend | public entry; nginx fixed IP для `FORWARDED_ALLOW_IPS` |
| `internal` | `172.31.0.0/24` | api, bot, bot-redis | `internal: true`; bot → `api-internal`, исключён из rate limit |
| `app` | `172.32.0.0/24` | api, worker, scheduler, migrate, pgbouncer, nats, redis | рабочая сеть backend |
| `data` | `172.33.0.0/24` | db, pgbouncer, migrate | `internal: true`; доступ к Postgres |

`api` получает alias `api-internal` только в сети `internal`; бот использует `http://api-internal:8000/api/v1`. Это гарантирует, что источник запроса бота — сеть `172.31.0.0/24`, которая указана в `RATE_LIMIT_EXEMPT_NETWORKS`.

### 7.3 Routing

| Path | Upstream | Notes |
|---|---|---|
| `/.well-known/acme-challenge/` | static volume `/var/www/certbot` | работает и в bootstrap, и в TLS-конфиге |
| `/api/` | `http://api:8000` | Host, X-Real-IP, X-Forwarded-For/Proto/Host/Port |
| `/admin` | `http://api:8000` | SQLAdmin |
| `/webhook` | `http://bot:8080` | только production webhook path |
| `/` | `http://frontend:3000` | SSR и assets |
| `/nginx-health` | nginx itself | healthcheck |

Nginx резолвит upstream через Docker DNS (`127.0.0.11`) при каждом запросе с `valid=10s`, чтобы пересоздание контейнеров не оставляло старый IP.

### 7.4 Environment mapping

- Backend: `APP_ENV=production`, `DEBUG=false`, `ENABLE_DOCS=false`, `LOG_JSON=true`.
- `ALLOWED_HOSTS=["DOMAIN","api-internal","api"]`.
- `CORS_ORIGINS=[]` (same-origin); при будущих поддоменах — явный список.
- `RATE_LIMIT_EXEMPT_NETWORKS=["172.31.0.0/24"]`.
- Uvicorn: `--proxy-headers --forwarded-allow-ips=172.30.0.10`.
- Bot: `ENVIRONMENT=production`, `WEBHOOK_BASE_URL=https://DOMAIN`, `WEBHOOK_PATH=/webhook`, `WEBHOOK_SECRET`, `WEB_APP_URL=https://DOMAIN`, `REDIS_URL=redis://bot-redis:6379/0`, `BACKEND_API_BASE_URL=http://api-internal:8000/api/v1`.
- Frontend build args: `VITE_API_BASE_URL=/api/v1`, `VITE_TG_BOT_USERNAME=...`; runtime `NODE_ENV=production`, `HOST=0.0.0.0`, `PORT=3000`.
- Postgres/Redis/NATS пароли — hex, генерируются скриптом.
- `ADMIN_PASSWORD` — hex >= 32 символов, генерируется скриптом; админка включена. Пустое значение отключает `/admin`.

## 8. TLS and nginx

- `deploy/nginx/Dockerfile` — nginx alpine + entrypoint.
- `deploy/nginx/entrypoint.sh`:
  - требует `DOMAIN`;
  - если `/etc/letsencrypt/live/$DOMAIN/fullchain.pem` существует — рендерит `default.conf.template`;
  - иначе — `bootstrap.conf.template` (HTTP-only, ACME + 503);
  - запускает nginx и фоновый `nginx -s reload` раз в 6 часов (подхват продлённого сертификата).
- `deploy/nginx/templates/default.conf.template`:
  - HTTP 80: ACME location, health, 301 на HTTPS;
  - HTTPS 443: TLS 1.2/1.3, HSTS, `X-Content-Type-Options`, `Referrer-Policy`;
  - **без** `X-Frame-Options` и без CSP, чтобы не ломать Telegram Web iframe;
  - proxy headers и таймауты; `/webhook` — до 5 MB и 90s.
- `deploy/init-letsencrypt.sh`:
  - поднимает nginx в bootstrap-режиме (без API/bot/frontend, чтобы webhook не регистрировался до появления TLS);
  - ждёт `/nginx-health`;
  - если сертификат уже есть — перезапускает nginx и выходит;
  - иначе `docker compose run --rm --entrypoint certbot certbot certonly --webroot ...`;
  - перезапускает nginx и проверяет `https://DOMAIN/`;
  - поддерживает `STAGING=1` для тестового CA.

## 9. Code changes

1. `frontend/Dockerfile`:
   - ARG/ENV `VITE_API_BASE_URL` и `VITE_TG_BOT_USERNAME` в build-стадии;
   - `ENV NODE_ENV=production PORT=3000 HOST=0.0.0.0` в runtime;
   - запуск от non-root пользователя `node`.
2. `frontend/.dockerignore`:
   - исключить `.env`, `.env.*` (кроме `.env.example`), `.git`, `.idea`, `.opencode`, `.worktrees`, `docs`.
3. Backend/bot код не меняется: production-поведение достигается конфигурацией.

## 10. Files to add

- `compose.prod.yml`
- `.env.production.example`
- `deploy/generate-env.sh` — интерактивно создаёт `.env.production` с hex-секретами и правами 600.
- `deploy/init-letsencrypt.sh`
- `deploy/backup.sh` — `pg_dump -Fc` в `backups/`, retention 14 дней.
- `deploy/nginx/Dockerfile`
- `deploy/nginx/entrypoint.sh`
- `deploy/nginx/templates/default.conf.template`
- `deploy/nginx/templates/bootstrap.conf.template`
- `DEPLOY.md` — пошаговая инструкция для оператора.

## 11. Verification

Автоматически в этом окружении:

- `bash -n` для всех shell-скриптов;
- `docker compose --env-file <temp env> -f compose.prod.yml config -q`;
- сборка `deploy/nginx` и `nginx -t` с bootstrap- и TLS-конфигом (self-signed cert для TLS-проверки);
- `npm run build` для frontend после правки Dockerfile (локальная проверка сборки);
- проверка, что в nginx-конфиге нет `X-Frame-Options` и CSP, ломающих Telegram Web.

На сервере после деплоя:

- `docker compose ... ps` — все healthy/running;
- `curl -I https://DOMAIN/` — 200/302;
- `curl -i https://DOMAIN/api/v1/does-not-exist` — JSON error envelope через proxy;
- `https://DOMAIN/admin` — страница логина;
- `getWebhookInfo` — URL `https://DOMAIN/webhook`, без `last_error_message`;
- `/start` в Telegram — приветствие и кнопка Mini App;
- вход в Mini App, загрузка задач, refresh-cookie;
- `docker compose ... logs` — без ошибок proxy/origin/rate limit.

## 12. Operations

- Versioning: deployment-файлы лежат в корне рабочего дерева. Рекомендуется отдельный deploy-репозиторий или тегированные release-каталоги; в рамках этой поставки production собирается из текущего рабочего дерева (`docker compose ... up -d --build`), а не из закреплённых образов.
- Обновление: rsync/git pull → `docker compose ... up -d --build --remove-orphans`. При rsync обязательно исключать `.env.production`, `deploy/certbot/`, `backups/`, чтобы не удалить состояние.
- Rollback: вернуть предыдущее рабочее дерево/коммиты и повторить `up -d --build`; миграции откатываются только вручную через Alembic, автоматического downgrade нет.
- Логи: `docker compose ... logs -f api bot nginx frontend`.
- Backup: `./deploy/backup.sh`, cron ежедневно; restore — `pg_restore` при остановленных api/worker/scheduler. `.env.production` и `deploy/certbot/conf` — отдельная копия off-host.
- Cert renew: автоматически контейнером certbot; nginx reload раз в 6 часов.
- Ротация секретов: изменить `.env.production`, пересоздать затронутые сервисы; JWT-ротация разлогинивает пользователей.

## 13. Risks and operator inputs

- Нужны реальные `DOMAIN`, `ACME_EMAIL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`; скрипт генерации env запрашивает их.
- DNS A-запись должна указывать на сервер до выпуска сертификата; AAAA — только если IPv6 реально проброшен.
- Порты 80/443 на хосте должны быть свободны (остановить host nginx).
- Существующие данные не переносятся; при необходимости миграции нужен отдельный план.
- Первый деплой без сертификата отдаёт 503 на HTTPS-путях до выполнения init-скрипта.
- Root не git-репозиторий: `.env.production` и `deploy/certbot/` нельзя коммитить; рекомендуется отдельный deploy-репозиторий или хранение только на сервере.
