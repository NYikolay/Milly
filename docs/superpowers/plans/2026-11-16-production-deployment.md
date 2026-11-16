# Production Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Развернуть Milly на одном сервере через Docker Compose, nginx, Let's Encrypt и Telegram webhook.

**Architecture:** Корневой `compose.prod.yml` поднимает backend-инфраструктуру, bot, frontend, nginx и certbot. Nginx — единственная публичная точка входа: `/` → frontend, `/api/` и `/admin` → API, `/webhook` → bot. TLS выпускается certbot через webroot; nginx стартует с bootstrap-конфигом и переключается на TLS после появления сертификата.

**Tech Stack:** Docker Compose, nginx 1.31.8-alpine, certbot 5.10.0, PostgreSQL 18, pgbouncer 1.26.1-p0, NATS 2.10, Redis 8, FastAPI, aiogram, React Router 8 SSR.

**Spec:** `docs/superpowers/specs/2026-11-16-production-deployment-design.md`

## Global Constraints

- Публично опубликованы только `80` и `443` nginx; внутренние сервисы без `ports`.
- Один домен: `https://DOMAIN/` (frontend), `/api/v1` (API), `/admin` (SQLAdmin), `/webhook` (bot).
- `ALLOWED_HOSTS=["DOMAIN","api-internal","api"]`; `RATE_LIMIT_EXEMPT_NETWORKS=["172.31.0.0/24"]`.
- Uvicorn: `--proxy-headers --forwarded-allow-ips=172.30.0.10`.
- Nginx не добавляет `X-Frame-Options` и CSP `frame-ancestors` для frontend: Telegram Web открывает Mini App в iframe.
- Секреты только в `.env.production` (chmod 600), не в образах и не в git.
- Пиннинг образов: `nginx:1.31.8-alpine`, `certbot/certbot:v5.10.0`, `edoburu/pgbouncer:v1.26.1-p0`.
- Пароли, попадающие в URL, генерируются hex.
- Root не является git-репозиторием: коммиты в этой задаче не создаются.
- После изменений frontend обязательны `npm test`, `npm run typecheck`, `npm run build` или эквивалентная Docker-сборка.

## Review Focus

- Первый запуск без сертификата: nginx должен отдавать ACME challenge и health, а не падать.
- Proxy headers: `X-Forwarded-Proto=https` и реальный IP должны доходить до FastAPI, иначе auth Origin-check даёт 403, а rate limit считает всех одним клиентом.
- Telegram Web iframe: любые `X-Frame-Options`/`frame-ancestors` на frontend ломают Mini App.
- Webhook: точный путь `/webhook`, проброс secret-заголовка, достаточный body/timeout.
- Продление сертификата: nginx должен перечитывать сертификат без ручного перезапуска.

---

### Task 1: Frontend production image

**Files:**
- Modify: `frontend/Dockerfile`
- Modify: `frontend/.dockerignore`

**Interfaces:**
- Consumes: существующие `package.json`, `package-lock.json`, `npm run build`, `npm run start`.
- Produces: runtime-образ с `NODE_ENV=production`, `PORT=3000`, `HOST=0.0.0.0`, non-root `node`, build args `VITE_API_BASE_URL` и `VITE_TG_BOT_USERNAME`.

- [x] **Step 1: Обновить Dockerfile**

Добавить в `build-env`:
```dockerfile
ARG VITE_API_BASE_URL=/api/v1
ARG VITE_TG_BOT_USERNAME=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_TG_BOT_USERNAME=$VITE_TG_BOT_USERNAME
```

В runtime-стадии:
```dockerfile
ENV NODE_ENV=production \
    PORT=3000 \
    HOST=0.0.0.0
WORKDIR /app
COPY --chown=node:node ./package.json package-lock.json /app/
COPY --chown=node:node --from=production-dependencies-env /app/node_modules /app/node_modules
COPY --chown=node:node --from=build-env /app/build /app/build
RUN chown -R node:node /app
USER node
EXPOSE 3000
CMD ["npm", "run", "start"]
```

- [x] **Step 2: Обновить .dockerignore**

Добавить `.env`, `.env.*`, `!.env.example`, `.git`, `.gitignore`, `.idea`, `.vscode`, `.opencode`, `.worktrees`, `docs`, `*.log`.

- [x] **Step 3: Собрать образ**

Run:
```bash
docker build -t milly-frontend:verify frontend
```
Expected: build успешен, `npm run build` завершается без ошибок.

- [x] **Step 4: Проверить non-root и порт**

Run:
```bash
docker run --rm --entrypoint id milly-frontend:verify
```
Expected: `uid=1000(node)`.

- [x] **Step 5: Проверить runtime-конфиг**

Run:
```bash
docker run --rm --entrypoint sh milly-frontend:verify -c 'echo "$NODE_ENV $PORT $HOST"; test -f build/server/index.js'
```
Expected: `production 3000 0.0.0.0`, файл существует.

---

### Task 2: Environment template and generator

**Files:**
- Create: `.env.production.example`
- Create: `deploy/generate-env.sh`
- Create: `.gitignore`

**Interfaces:**
- Consumes: `openssl` или `/dev/urandom`.
- Produces: `.env.production` со всеми переменными из `compose.prod.yml`; `ENV_FILE` можно переопределить для проверки.

- [x] **Step 1: Создать `.env.production.example`**

Включить:
```dotenv
DOMAIN=milly.example.com
ACME_EMAIL=admin@example.com
POSTGRES_USER=milly
POSTGRES_PASSWORD=replace-with-openssl-rand-hex-24
POSTGRES_DB=milly
REDIS_PASSWORD=replace-with-openssl-rand-hex-24
NATS_USER=milly
NATS_PASSWORD=replace-with-openssl-rand-hex-24
TELEGRAM_BOT_TOKEN=123456789:replace-me
TELEGRAM_BOT_USERNAME=milly_bot
BOT_WEBHOOK_SECRET=replace-with-openssl-rand-hex-32
BOT_HMAC_SECRET=replace-with-openssl-rand-hex-32
AUTH_JWT_SECRET=replace-with-openssl-rand-hex-32
ADMIN_USERNAME=admin
ADMIN_PASSWORD=change-me-admin-password
FORWARDED_ALLOW_IPS=172.30.0.10
LOG_LEVEL=INFO
DROP_PENDING_UPDATES=false
```

- [x] **Step 2: Написать генератор**

Требования:
- `#!/usr/bin/env bash`, `set -euo pipefail`;
- `ROOT_DIR` от пути скрипта, `ENV_FILE=${ENV_FILE:-$ROOT_DIR/../.env.production}`;
- если файл существует и нет `FORCE=1` — выйти с ошибкой;
- значения `DOMAIN`, `ACME_EMAIL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `ADMIN_USERNAME` берутся из env или запрашиваются;
- `ADMIN_PASSWORD` берётся из env или генерируется;
- проверка: домен без схемы/порта, email содержит `@`, токен содержит `:`;
- `TELEGRAM_BOT_USERNAME` без ведущего `@`;
- `gen_hex N`: `openssl rand -hex N` или `head -c N /dev/urandom | od -An -tx1 | tr -d ' \n'`;
- `umask 077`, запись через temp-файл и `mv`, `chmod 600`;
- печать следующих шагов без вывода секретов.

- [x] **Step 3: Проверить генератор**

Run:
```bash
DOMAIN=test.example.com ACME_EMAIL=admin@test.example.com \
TELEGRAM_BOT_TOKEN=123456789:test-token TELEGRAM_BOT_USERNAME=@test_bot \
ENV_FILE=/tmp/milly-prod.env ./deploy/generate-env.sh
stat -c '%a' /tmp/milly-prod.env
rg -n '^(DOMAIN|TELEGRAM_BOT_USERNAME|ADMIN_PASSWORD|AUTH_JWT_SECRET|BOT_HMAC_SECRET|BOT_WEBHOOK_SECRET)=' /tmp/milly-prod.env
```
Expected: mode `600`, username `test_bot`, секреты непустые и длиннее 32 символов.

- [x] **Step 4: Проверить отказ при перезаписи**

Run:
```bash
DOMAIN=test.example.com ACME_EMAIL=admin@test.example.com \
TELEGRAM_BOT_TOKEN=123456789:test-token TELEGRAM_BOT_USERNAME=test_bot \
ENV_FILE=/tmp/milly-prod.env ./deploy/generate-env.sh
```
Expected: exit non-zero, сообщение про существующий файл.

- [x] **Step 5: Создать `.gitignore`**

Добавить `.env.production`, `.env`, `backups/`, `deploy/certbot/`, `*.dump`.

---

### Task 3: Production Compose stack

**Files:**
- Create: `compose.prod.yml`

**Interfaces:**
- Consumes: `backend/Dockerfile` (target `runtime`), `bot/Dockerfile`, `frontend/Dockerfile`, `deploy/nginx/Dockerfile`, `.env.production`.
- Produces: project `milly`; networks `edge`, `internal`, `app`, `data`; volumes `postgres-data`, `nats-data`, `redis-data`, `bot-redis-data`, `certbot-conf`, `certbot-www`.

- [x] **Step 1: Написать compose-файл**

Обязательные элементы:
- `name: milly`;
- `x-app-build: &app-build {context: ./backend, target: runtime}`;
- `x-backend-environment: &backend-environment` со всеми переменными из `backend/compose.yml`, плюс:
  - `APP_ENV: production`, `DEBUG: "false"`, `ENABLE_DOCS: "false"`, `LOG_JSON: "true"`;
  - `ALLOWED_HOSTS: '["${DOMAIN}","api-internal","api"]'`;
  - `CORS_ORIGINS: '[]'`;
  - `RATE_LIMIT_EXEMPT_NETWORKS: '["172.31.0.0/24"]'`;
  - `AUTH_REFRESH_COOKIE_SECURE: "true"`;
  - `ADMIN_PASSWORD: "${ADMIN_PASSWORD:?}"`;
- `db`: `postgres:18-alpine`, volume `/var/lib/postgresql`, healthcheck, network `data`;
- `pgbouncer`: `edoburu/pgbouncer:v1.26.1-p0`, env как в backend compose, networks `app`,`data`, depends db healthy;
- `nats`: `nats:2.10-alpine`, auth env, volume `/data`, network `app`;
- `redis`: `redis:8-alpine`, appendonly + requirepass, volume `/data`, network `app`;
- `bot-redis`: `redis:8-alpine`, appendonly, volume `/data`, network `internal`;
- `migrate`: backend image, `alembic upgrade head`, env anchor, depends db healthy, networks `app`,`data`, `restart: "no"`;
- `api`: backend image, uvicorn с `--proxy-headers --forwarded-allow-ips ${FORWARDED_ALLOW_IPS:-172.30.0.10}`, networks `edge`,`internal` (alias `api-internal`),`app`, healthcheck `/health/ready`, depends migrate/pgbouncer/nats/redis;
- `worker` и `scheduler`: команды из `backend/compose.yml`, network `app`, те же depends_on;
- `frontend`: build `./frontend`, args `VITE_API_BASE_URL=/api/v1`, `VITE_TG_BOT_USERNAME=${TELEGRAM_BOT_USERNAME:-}`, network `edge`, healthcheck `http://127.0.0.1:3000/`;
- `bot`: build `./bot`, env `ENVIRONMENT=production`, `BOT_TOKEN`, `WEB_APP_URL=https://${DOMAIN}`, `WEBHOOK_BASE_URL=https://${DOMAIN}`, `WEBHOOK_PATH=/webhook`, `WEBHOOK_SECRET=${BOT_WEBHOOK_SECRET:?}`, `WEBHOOK_PORT=8080`, `REDIS_URL=redis://bot-redis:6379/0`, `BACKEND_API_BASE_URL=http://api-internal:8000/api/v1`, `BACKEND_HMAC_SECRET=${BOT_HMAC_SECRET:?}`, networks `edge`,`internal`, healthcheck `/health`, depends bot-redis и api healthy;
- `nginx`: build `./deploy/nginx`, ports `80:80`,`443:443`, fixed IP `172.30.0.10` on `edge`, volumes `certbot-conf:ro`,`certbot-www:ro`, healthcheck `/nginx-health`;
- `certbot`: `certbot/certbot:v5.10.0`, entrypoint `/bin/sh`, renew loop каждые 12 часов, volumes `certbot-conf`,`certbot-www`, depends nginx healthy;
- `networks` с подсетями `172.30.0.0/24`, `172.31.0.0/24` (internal), `172.32.0.0/24`, `172.33.0.0/24` (internal);
- `x-logging` и `logging` для всех сервисов.

- [x] **Step 2: Проверить конфиг с примером env**

Run:
```bash
docker compose --env-file .env.production.example -f compose.prod.yml config -q
```
Expected: exit 0.

- [x] **Step 3: Проверить обязательные переменные**

Run:
```bash
env -i PATH="$PATH" docker compose -f compose.prod.yml config -q
```
Expected: exit non-zero с упоминанием `DOMAIN` или другого required var.

- [x] **Step 4: Проверить публичные порты**

Run:
```bash
docker compose --env-file .env.production.example -f compose.prod.yml config | rg -n 'published|target: (80|443|8000|8080|3000)'
```
Expected: только nginx публикует 80/443; внутренние порты не опубликованы.

---

### Task 4: Nginx image, bootstrap and TLS configs

**Files:**
- Create: `deploy/nginx/Dockerfile`
- Create: `deploy/nginx/entrypoint.sh`
- Create: `deploy/nginx/templates/bootstrap.conf.template`
- Create: `deploy/nginx/templates/default.conf.template`

**Interfaces:**
- Consumes: `DOMAIN`, volumes `certbot-conf`, `certbot-www`.
- Produces: образ `milly-nginx:production`, health `/nginx-health`, bootstrap HTTP и TLS-конфиг с маршрутами `/`, `/api/`, `/admin`, `/webhook`.

- [x] **Step 1: Написать Dockerfile**

```dockerfile
FROM nginx:1.31.8-alpine
RUN apk add --no-cache gettext
COPY entrypoint.sh /usr/local/bin/nginx-entrypoint.sh
COPY templates /etc/nginx/templates
RUN chmod +x /usr/local/bin/nginx-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/nginx-entrypoint.sh"]
```

- [x] **Step 2: Написать entrypoint**

Поведение:
- `set -eu`, требовать `DOMAIN`;
- если `/etc/letsencrypt/live/$DOMAIN/fullchain.pem` и `privkey.pem` существуют — рендерить `default.conf.template`, иначе `bootstrap.conf.template`;
- рендер: `envsubst '${DOMAIN}' < ... > /etc/nginx/conf.d/default.conf`;
- `nginx -t`;
- фоновый цикл `sleep 21600; nginx -s reload` с логом ошибки;
- `exec nginx -g 'daemon off;'`.

- [x] **Step 3: Написать bootstrap-шаблон**

```nginx
server {
    listen 80 default_server;
    server_name ${DOMAIN};

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }

    location = /nginx-health {
        access_log off;
        return 200 "ok\n";
    }

    location / {
        return 503;
    }
}
```

- [x] **Step 4: Написать TLS-шаблон**

Обязательные элементы:
- HTTP server: ACME, `/nginx-health`, `return 301 https://$host$request_uri`;
- HTTPS server: `listen 443 ssl; http2 on;`, TLS 1.2/1.3, сертификаты из `/etc/letsencrypt/live/${DOMAIN}/`;
- заголовки: HSTS `max-age=31536000`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`;
- **без** `X-Frame-Options` и CSP `frame-ancestors`;
- `resolver 127.0.0.11 valid=10s ipv6=off;`
- proxy headers: `Host $host`, `X-Real-IP $remote_addr`, `X-Forwarded-For $proxy_add_x_forwarded_for`, `X-Forwarded-Proto $scheme`, `X-Forwarded-Host $host`, `X-Forwarded-Port $server_port`;
- `location /api/` → `http://api:8000`;
- `location /admin` → `http://api:8000`;
- `location = /webhook` → `http://bot:8080`, `client_max_body_size 5m`, `proxy_read_timeout 90s`;
- `location /` → `http://frontend:3000`;
- `location = /nginx-health`;
- `proxy_redirect off`.

- [x] **Step 5: Собрать образ**

Run:
```bash
docker build -t milly-nginx:verify deploy/nginx
```
Expected: build успешен.

- [x] **Step 6: Проверить bootstrap-конфиг**

Run:
```bash
docker run --rm --entrypoint sh -e DOMAIN=test.example.com milly-nginx:verify -c \
  'envsubst "\${DOMAIN}" < /etc/nginx/templates/bootstrap.conf.template > /etc/nginx/conf.d/default.conf && nginx -t'
```
Expected: `syntax is ok`, `test is successful`.

- [x] **Step 7: Проверить TLS-конфиг с dummy-сертификатом**

Создать self-signed cert во временном каталоге и примонтировать в `/etc/letsencrypt/live/test.example.com`; выполнить `nginx -t`.
Expected: `syntax is ok`.

- [x] **Step 8: Проверить bootstrap runtime**

Run:
```bash
docker run -d --rm --name milly-nginx-bootstrap -e DOMAIN=test.example.com -p 18080:80 milly-nginx:verify
curl -fsS http://127.0.0.1:18080/nginx-health
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18080/
docker stop milly-nginx-bootstrap
```
Expected: `ok`, затем `503`.

---

### Task 5: Let's Encrypt initialization

**Files:**
- Create: `deploy/init-letsencrypt.sh`

**Interfaces:**
- Consumes: `compose.prod.yml`, `.env.production`, `DOMAIN`, `ACME_EMAIL`, `STAGING`, `FORCE_RENEW`.
- Produces: сертификат в volume `certbot-conf`, TLS-конфиг nginx после перезапуска.

- [x] **Step 1: Написать скрипт**

Поведение:
- `set -euo pipefail`, проверка `docker`, `curl`, env-файла;
- `COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")`;
- загрузить `DOMAIN`, `ACME_EMAIL` из env-файла, требовать их;
- `"${COMPOSE[@]}" up -d --build nginx`;
- ждать `http://127.0.0.1/nginx-health` до 60 секунд;
- если сертификат уже есть — `restart nginx` и выход;
- иначе `run --rm --no-deps --entrypoint certbot certbot certonly --webroot -w /var/www/certbot -d "$DOMAIN" --email "$ACME_EMAIL" --agree-tos --no-eff-email --non-interactive`;
- `STAGING=1` → `--staging`; `FORCE_RENEW=1` → `--force-renewal`;
- после выпуска `restart nginx`, ждать HTTPS health через `curl -k --resolve`;
- при staging напомнить удалить `milly_certbot-conf` перед production;
- напечатать команду полного запуска.

- [x] **Step 2: Проверить синтаксис**

Run:
```bash
bash -n deploy/init-letsencrypt.sh
```
Expected: exit 0.

- [x] **Step 3: Проверить отказ без env-файла**

Run:
```bash
ENV_FILE=/tmp/does-not-exist ./deploy/init-letsencrypt.sh
```
Expected: exit non-zero с понятным сообщением.

---

### Task 6: Postgres backup script

**Files:**
- Create: `deploy/backup.sh`

**Interfaces:**
- Consumes: запущенный сервис `db`, `compose.prod.yml`, `.env.production`.
- Produces: `backups/milly-YYYYmmdd-HHMMSS.dump`, retention 14 дней.

- [x] **Step 1: Написать скрипт**

Поведение:
- `set -euo pipefail`, `umask 077`;
- `BACKUP_DIR=${BACKUP_DIR:-$ROOT_DIR/backups}`;
- `docker compose ... exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'` во временный файл;
- при ошибке удалить временный файл и выйти non-zero;
- `mv` в финальное имя, `find ... -mtime +14 -delete`;
- печать пути и размера.

- [x] **Step 2: Проверить синтаксис**

Run:
```bash
bash -n deploy/backup.sh
```
Expected: exit 0.

- [x] **Step 3: Проверить поведение без запущенной БД**

Run:
```bash
ENV_FILE=.env.production.example BACKUP_DIR=/tmp/milly-backups ./deploy/backup.sh
```
Expected: non-zero, в `/tmp/milly-backups` нет частичного `.tmp` файла.

---

### Task 7: Deployment documentation

**Files:**
- Create: `DEPLOY.md`

**Interfaces:**
- Consumes: все файлы задач 1–6.
- Produces: пошаговая инструкция для оператора.

- [x] **Step 1: Написать разделы**

Обязательно:
- требования: Linux, Docker Engine + Compose, 2 vCPU/4 GB/20 GB, DNS A-запись, открытые 80/443;
- копирование проекта и `./deploy/generate-env.sh`;
- проверка DNS `dig +short DOMAIN`;
- первый выпуск: `STAGING=1 ./deploy/init-letsencrypt.sh`, затем production;
- полный запуск: `docker compose --env-file .env.production -f compose.prod.yml up -d --build`;
- проверки: `ps`, `curl -I https://DOMAIN/`, `/admin`, `/api/v1/...`, `getWebhookInfo`, `/start`, Mini App;
- обновление: rsync с исключениями `.env.production`, `deploy/certbot/`, `backups/`, затем `up -d --build`;
- backup/restore, renew, ротация секретов;
- troubleshooting: 502, 403 Origin, webhook secret, сертификат, занятые порты, staging reset;
- ограничение: `web.telegram.org` без гарантированной cross-site refresh-cookie; нативные клиенты полностью.

- [x] **Step 2: Проверить команды документа**

Run:
```bash
rg -n 'docker compose|generate-env|init-letsencrypt|backup|curl|webhook' DEPLOY.md
```
Expected: все команды соответствуют созданным файлам; нет вымышленных путей.

---

### Task 8: Final verification

**Files:**
- Verify: `compose.prod.yml`, `deploy/nginx/*`, `deploy/*.sh`, `frontend/Dockerfile`, `frontend/.dockerignore`, `.env.production.example`.

- [x] **Step 1: Проверить compose**

Run:
```bash
docker compose --env-file .env.production.example -f compose.prod.yml config -q
```
Expected: exit 0.

- [x] **Step 2: Проверить shell-скрипты**

Run:
```bash
bash -n deploy/generate-env.sh && bash -n deploy/init-letsencrypt.sh && bash -n deploy/backup.sh
```
Expected: exit 0.

- [x] **Step 3: Проверить nginx-конфиги**

Run:
```bash
docker build -t milly-nginx:verify deploy/nginx
docker run --rm --entrypoint sh -e DOMAIN=test.example.com milly-nginx:verify -c 'envsubst "\${DOMAIN}" < /etc/nginx/templates/bootstrap.conf.template > /etc/nginx/conf.d/default.conf && nginx -t'
```
Expected: `test is successful`.

- [x] **Step 4: Проверить отсутствие ломающих iframe заголовков**

Run:
```bash
rg -n 'X-Frame-Options|frame-ancestors' deploy/nginx
```
Expected: no matches.

- [x] **Step 5: Проверить маршруты nginx**

Run:
```bash
rg -n 'location (/api/|/admin|= /webhook|/ )|proxy_pass|resolver' deploy/nginx/templates/default.conf.template
```
Expected: присутствуют все четыре маршрута и resolver.

- [x] **Step 6: Проверить frontend**

Run:
```bash
docker build -t milly-frontend:verify frontend
docker run --rm --entrypoint id milly-frontend:verify
```
Expected: build успешен, `uid=1000(node)`.

- [x] **Step 7: Сверить с дизайном**

Проверить, что каждый раздел `docs/superpowers/specs/2026-11-16-production-deployment-design.md` покрыт задачей; зафиксировать остаточные риски в итоговом сообщении.
