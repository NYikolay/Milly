# Milly: production deployment

Эта инструкция поднимает Milly на одном Linux-сервере за nginx:

- `https://DOMAIN/` — frontend (React Router SSR);
- `https://DOMAIN/api/v1/...` — FastAPI;
- `https://DOMAIN/admin` — SQLAdmin;
- `https://DOMAIN/webhook` — Telegram webhook.

Наружу открыты только `80` и `443`. PostgreSQL, pgbouncer, NATS, Redis, API, bot и frontend доступны только внутри Docker-сетей.

## 1. Требования

- Linux-сервер с Docker Engine 25+ и плагином Docker Compose 2.20+.
- 2 vCPU, 4 GB RAM, 20 GB SSD (минимум).
- Публичный IPv4 и DNS A-запись `DOMAIN` → IP сервера. AAAA-запись добавляйте только если IPv6 на сервере действительно настроен.
- Свободные порты `80` и `443` (host nginx нужно остановить).
- `curl`, `openssl`, `dig` на сервере.

Проверка:

```bash
docker version
docker compose version
dig +short DOMAIN
```

Если используется `ufw`, откройте только веб-порты:

```bash
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
```

## 2. Подготовка

Скопируйте проект на сервер и перейдите в его корень.

Репозиторий — монорепозиторий: `backend/`, `bot/` и `frontend/` уже входят в него. Клонируйте один репозиторий:

```bash
git clone git@github.com:NYikolay/Milly.git /opt/milly
cd /opt/milly
```

Для приватного репозитория настройте SSH deploy key с доступом на чтение. `git submodule update` не нужен.

Создайте production-секреты:

```bash
./deploy/generate-env.sh
```

Скрипт запросит домен, email для Let's Encrypt, токен бота и username бота, сгенерирует пароли и запишет `.env.production` с правами `600`. Если username оставить пустым, кнопка-ссылка на бота в Mini App будет скрыта.

Проверьте:

```bash
stat -c '%a %n' .env.production
```

Должно быть `600`. Не коммитьте `.env.production` и не передавайте его в образы.

Если файл уже существует и его нужно пересоздать:

```bash
FORCE=1 ./deploy/generate-env.sh
```

Не делайте этого после первого запуска: пароль PostgreSQL уже сохранён в volume, и новый `POSTGRES_PASSWORD` в `.env.production` сломает подключение. Ротация пароля БД — отдельная процедура.

## 3. Первый выпуск сертификата

Сначала проверьте выпуск на staging CA:

```bash
STAGING=1 ./deploy/init-letsencrypt.sh
```

Скрипт соберёт nginx, поднимет его в HTTP-режиме, выпустит staging-сертификат и перезапустит nginx с TLS. Staging-сертификат не считается доверенным браузерами — это проверка DNS, портов и webroot.

После успешной проверки удалите staging-сертификат и выпустите production:

```bash
docker compose --env-file .env.production -f compose.prod.yml down
docker volume rm milly_certbot-conf
./deploy/init-letsencrypt.sh
```

Если имя volume отличается, найдите его:

```bash
docker volume ls | grep certbot
```

Повторный запуск без staging безопасен: если сертификат уже есть, скрипт просто перезапустит nginx.

## 4. Запуск стека

```bash
docker compose --env-file .env.production -f compose.prod.yml up -d --build
```

Проверка:

```bash
docker compose --env-file .env.production -f compose.prod.yml ps
curl -s -o /dev/null -w 'frontend: %{http_code}\n' https://DOMAIN/
curl -i https://DOMAIN/api/v1/does-not-exist
curl -s -o /dev/null -w 'admin: %{http_code}\n' https://DOMAIN/admin
```

Ожидается:

- все сервисы `running`/`healthy`;
- `https://DOMAIN/` отвечает `200`;
- `/api/v1/does-not-exist` возвращает JSON-конверт ошибки `404` (значит, проксирование API работает);
- `/admin` открывает страницу входа SQLAdmin.

Проверьте Telegram:

```bash
TOKEN="$(grep '^TELEGRAM_BOT_TOKEN=' .env.production | cut -d= -f2-)"
curl -s "https://api.telegram.org/bot${TOKEN}/getWebhookInfo"
```

В ответе `url` должен быть `https://DOMAIN/webhook`, `last_error_message` отсутствовать. Затем отправьте боту `/start` и откройте Mini App.

## 5. Обновление

Обновляйте код и пересобирайте затронутые сервисы:

```bash
docker compose --env-file .env.production -f compose.prod.yml up -d --build --remove-orphans
```

При копировании проекта через `rsync` исключайте состояние:

```bash
rsync -a --delete \
  --exclude '.env' \
  --exclude '.worktrees/' \
  --exclude '*/.env' \
  --exclude '*/.env.*' \
  --exclude '.opencode/' \
  --exclude '.superpowers/' \
  --exclude 'graphify-out/' \
  --exclude '.mypy_cache/' \
  --exclude '.pytest_cache/' \
  --exclude '.ruff_cache/' \
  --exclude '.vitest/' \
  --exclude '.env.production' \
  --exclude 'deploy/certbot/' \
  --exclude 'backups/' \
  --exclude '.git/' \
  --exclude '.venv/' \
  --exclude 'node_modules/' \
  --exclude 'build/' \
  --exclude '.react-router/' \
  ./ user@server:/opt/milly/
```

Исключения `*/.env` не дают локальным dev-секретам попасть на сервер.

`migrate` запускается автоматически перед API. Автоматического downgrade миграций нет: откат схемы — отдельное ручное решение.

Откат приложения: верните предыдущую версию файлов и повторите `up -d --build`.

## 6. Backup и restore

Ежедневный backup PostgreSQL:

```bash
./deploy/backup.sh
```

Файлы пишутся в `backups/milly-YYYYmmdd-HHMMSS.dump`, хранятся 14 дней. Скрипт использует `pg_dump -Fc`.

Cron:

```cron
15 3 * * * cd /opt/milly && ./deploy/backup.sh >> /var/log/milly-backup.log 2>&1
```

Backup не включает `.env.production` и состояние certbot. Скопируйте их отдельно:

```bash
install -m 600 .env.production /secure/offsite/milly.env.production
docker run --rm \
  -v milly_certbot-conf:/from \
  -v "$PWD/backups:/to" \
  alpine sh -c 'tar czf /to/certbot-conf.tgz -C /from .'
```

Restore:

```bash
docker compose --env-file .env.production -f compose.prod.yml stop api worker scheduler pgbouncer
docker compose --env-file .env.production -f compose.prod.yml exec -T db \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
  < backups/milly-YYYYmmdd-HHMMSS.dump
docker compose --env-file .env.production -f compose.prod.yml up -d
```

Перед restore верните на место `.env.production` и certbot volume, если сервер пересоздавался. Проверьте, что дамп не пустой и соответствует ожидаемой дате.

## 7. Сертификаты

Certbot продлевает сертификат автоматически (контейнер `certbot`, проверка каждые 12 часов). Nginx перечитывает сертификаты каждые 6 часов.

Проверить сертификаты:

```bash
docker compose --env-file .env.production -f compose.prod.yml \
  run --rm --no-deps --entrypoint certbot certbot certificates
```

Принудительно продлить:

```bash
FORCE_RENEW=1 ./deploy/init-letsencrypt.sh
```

Не запускайте `FORCE_RENEW` без причины: у Let's Encrypt есть rate limits.

Если сертификат не выпускается, проверьте:

```bash
dig +short DOMAIN
curl -I http://DOMAIN/.well-known/acme-challenge/test
docker compose --env-file .env.production -f compose.prod.yml logs nginx certbot
```

## 8. Ротация секретов

Измените нужные значения в `.env.production`, затем пересоздайте затронутые сервисы:

```bash
docker compose --env-file .env.production -f compose.prod.yml up -d --force-recreate api worker scheduler bot
```

- Ротация `AUTH_JWT_SECRET` разлогинивает пользователей.
- `BOT_HMAC_SECRET` должен совпадать у API и bot.
- После смены пароля БД пересоздайте `db` только по отдельному плану: пароль хранится внутри PostgreSQL.

## 9. Диагностика

**502 Bad Gateway**

```bash
docker compose --env-file .env.production -f compose.prod.yml ps
docker compose --env-file .env.production -f compose.prod.yml logs --tail=200 nginx api bot frontend
```

Проверьте health API: `http://127.0.0.1:8000/health/ready` доступен только внутри сети; с хоста используйте `docker compose exec api ...`.

**403 на `/api/v1/auth/*`**

Проверьте, что uvicorn получает `X-Forwarded-Proto=https` и доверяет только nginx:

```bash
docker compose --env-file .env.production -f compose.prod.yml config | grep -A2 forwarded-allow-ips
```

`FORWARDED_ALLOW_IPS` должен совпадать с IP nginx (`172.30.0.10`).

**Все пользователи выглядят одним IP / срабатывает rate limit**

Проверьте `X-Forwarded-For` в nginx и `RATE_LIMIT_EXEMPT_NETWORKS`. Бот ходит через `api-internal` и должен быть исключён сетью `172.31.0.0/24`.

**Webhook не работает**

```bash
docker compose --env-file .env.production -f compose.prod.yml logs --tail=200 bot
TOKEN="$(grep '^TELEGRAM_BOT_TOKEN=' .env.production | cut -d= -f2-)"
curl -s "https://api.telegram.org/bot${TOKEN}/getWebhookInfo"
```

Проверьте, что `WEBHOOK_SECRET` в `.env.production` совпадает с секретом, который бот отправил в Telegram (бот делает это сам при старте), и что nginx проксирует точный путь `/webhook`.

**Порты заняты**

```bash
ss -ltnp | grep -E ':80|:443'
```

Остановите host nginx или другой процесс.

**`docker compose config` падает**

Проверьте, что `.env.production` существует и содержит все переменные из `.env.production.example`.

**Docker не может создать сеть**

Если подсети `172.30.0.0/24`–`172.33.0.0/24` пересекаются с VPN или другой Docker-сетью, измените `ipam` в `compose.prod.yml` и синхронно обновите IP nginx в сервисе `nginx`, `FORWARDED_ALLOW_IPS` и `RATE_LIMIT_EXEMPT_NETWORKS` (внутренняя сеть бота).

## 10. Ограничения

- Схема рассчитана на один сервер без CDN/внешнего балансировщика. При добавлении Cloudflare/LB нужны отдельная настройка real IP и trusted proxies.
- `web.telegram.org` открывает Mini App в iframe: первичная авторизация через `initData` работает, но cross-site refresh-cookie не гарантируется. Нативные Telegram-клиенты поддерживаются полностью.
- Backup покрывает только PostgreSQL. Bot Redis (FSM) и NATS не бэкапятся.
- Автоматического rollback миграций и blue/green deploy нет.
- `.env.production` и состояние certbot живут только на сервере; потеря хоста без off-site копии означает потерю секретов и необходимость перевыпуска сертификата.
