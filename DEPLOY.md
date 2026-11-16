# Milly: production deployment (Dokploy)

Milly разворачивается как Docker Compose-проект в Dokploy. Traefik из Dokploy — единственная публичная точка входа, он же терминирует TLS:

- `https://DOMAIN/` — frontend (React Router SSR);
- `https://DOMAIN/api/v1/...` — FastAPI;
- `https://DOMAIN/admin` — SQLAdmin;
- `https://DOMAIN/webhook` — Telegram webhook.

Наружу открыты только `80` и `443` Traefik. PostgreSQL, pgbouncer, NATS, Redis, API, bot и frontend доступны только внутри Docker-сетей.

## 1. Требования

- Linux-сервер с установленным Dokploy и включённым Traefik (по умолчанию).
- 2 vCPU, 4 GB RAM, 20 GB SSD (минимум).
- Публичный IPv4 и DNS A-запись `DOMAIN` → IP сервера. AAAA-запись добавляйте только если IPv6 на сервере действительно настроен.
- Порты `80` и `443` свободны и открыты: их занимает Traefik Dokploy. Host nginx и другие reverse proxy нужно остановить.
- Dokploy имеет доступ к репозиторию (GitHub App, deploy key или токен).

Проверка:

```bash
dig +short DOMAIN
docker ps --filter name=traefik
```

Если используется `ufw`, откройте только веб-порты:

```bash
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
```

## 2. Генерация секретов

В локальной копии репозитория:

```bash
./deploy/generate-env.sh
```

Скрипт запросит домен, токен бота, username бота и admin username, сгенерирует пароли и секреты и запишет `.env.production` с правами `600`.

- `DOMAIN` указывайте без схемы и пути, например `milly.example.com`.
- Если username бота оставить пустым, кнопка-ссылка на бота в Mini App будет скрыта.
- `TELEGRAM_BOT_USERNAME` передаётся frontend как build-arg: после изменения нужен redeploy с пересборкой.

Проверьте права:

```bash
stat -c '%a %n' .env.production
```

Должно быть `600`. Не коммитьте `.env.production`: в Dokploy значения хранятся в Environment-вкладке сервиса, а локальный файл нужен только как удобный источник секретов.

Если файл нужно пересоздать:

```bash
FORCE=1 ./deploy/generate-env.sh
```

Не делайте этого после первого запуска: пароль PostgreSQL уже сохранён в volume, и новый `POSTGRES_PASSWORD` сломает подключение. Ротация пароля БД — отдельная процедура.

## 3. Создание сервиса в Dokploy

1. Создайте проект и сервис типа **Compose**.
2. Подключите Git-репозиторий и выберите ветку (например, `main`).
3. Укажите Compose Path: `compose.dokploy.yml`.
4. Откройте вкладку **Environment** и перенесите туда все переменные из `.env.production`. `DOMAIN` обязателен.
5. Нажмите **Deploy**.

Маршрутизация и TLS уже описаны Traefik-лейблами в `compose.dokploy.yml`, поэтому отдельно добавлять домен во вкладке **Domains** не нужно. DNS-запись должна указывать на сервер до деплоя, иначе Let's Encrypt не выпустит сертификат.

Переменные сборки (`VITE_API_BASE_URL`, `VITE_TG_BOT_USERNAME`) передаются frontend на этапе сборки. После их изменения выполните redeploy с rebuild.

## 4. Первый запуск и проверка

При деплое сначала выполняется сервис `migrate` (`alembic upgrade head`), затем стартуют API, worker, scheduler, bot и frontend. Traefik выпускает сертификат автоматически; это может занять до минуты после появления контейнеров.

Проверка:

```bash
curl -s -o /dev/null -w 'frontend: %{http_code}\n' https://DOMAIN/
curl -i https://DOMAIN/api/v1/does-not-exist
curl -s -o /dev/null -w 'admin: %{http_code}\n' https://DOMAIN/admin
```

Ожидается:

- frontend отвечает `200`;
- `/api/v1/does-not-exist` возвращает JSON-конверт ошибки `404` (значит, маршрутизация API работает);
- `/admin` открывает страницу входа SQLAdmin.

Проверьте Telegram:

```bash
TOKEN="$(grep '^TELEGRAM_BOT_TOKEN=' .env.production | cut -d= -f2-)"
curl -s "https://api.telegram.org/bot${TOKEN}/getWebhookInfo"
```

В ответе `url` должен быть `https://DOMAIN/webhook`, `last_error_message` отсутствовать. Затем отправьте боту `/start` и откройте Mini App.

Состояние контейнеров:

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}'
```

## 5. Обновление

Запушьте изменения в выбранную ветку и нажмите **Deploy** в Dokploy (или дождитесь auto-deploy, если он включён).

- `migrate` запускается автоматически перед API.
- Автоматического downgrade миграций нет: откат схемы — отдельное ручное решение.
- Откат приложения: выберите в Dokploy предыдущий коммит и выполните redeploy.

Локальная проверка compose-файла перед пушем:

```bash
docker compose --env-file .env.production.example -f compose.dokploy.yml config -q
```

## 6. Backup и restore

Встроенный backup Dokploy рассчитан на сервисы баз данных, созданные в Dokploy. PostgreSQL внутри compose-стека он не покрывает, поэтому дампы запускайте по cron на хосте.

Ежедневный backup:

```bash
mkdir -p /var/backups/milly
DB_CONTAINER="$(docker ps --format '{{.Names}}' | grep -E '(^|-)db(-|$)' | head -n1)"
docker exec "$DB_CONTAINER" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "/var/backups/milly/milly-$(date -u +%Y%m%d-%H%M%S).dump"
find /var/backups/milly -type f -name 'milly-*.dump' -mtime +14 -delete
```

Cron (например, `/etc/cron.d/milly-backup`):

```cron
15 3 * * * root mkdir -p /var/backups/milly && DB_CONTAINER="$(docker ps --format '{{.Names}}' | grep -E '(^|-)db(-|$)' | head -n1)" && docker exec "$DB_CONTAINER" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "/var/backups/milly/milly-$(date -u +\%Y\%m\%d-\%H\%M\%S).dump"
```

Backup не включает секреты и состояние Traefik. Сохраните `.env.production` в защищённое off-site хранилище: в Dokploy значения переменных живут в базе самого Dokploy.

Restore:

```bash
DB_CONTAINER="$(docker ps --format '{{.Names}}' | grep -E '(^|-)db(-|$)' | head -n1)"
docker exec -i "$DB_CONTAINER" sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
  < /var/backups/milly/milly-YYYYmmdd-HHMMSS.dump
```

Перед restore остановите `api`, `worker` и `scheduler` в Dokploy, после — запустите снова. Убедитесь, что дамп не пустой и соответствует ожидаемой дате.

## 7. Сертификаты

TLS полностью управляется Traefik Dokploy: сервисы помечены `traefik.http.routers.*.tls.certresolver=letsencrypt`, сертификаты выпускаются и продлеваются автоматически.

Ничего дополнительно запускать не нужно. Если сертификат не выпускается, проверьте:

- DNS `DOMAIN` указывает на сервер;
- порты `80`/`443` доступны извне;
- домен не проксируется Cloudflare в режиме, мешающем HTTP-01 (используйте DNS-01 в Dokploy или временно отключите proxy).

## 8. Ротация секретов

Измените значения во вкладке **Environment** сервиса в Dokploy и выполните redeploy (для затронутых сервисов достаточно пересоздать контейнеры).

- Ротация `AUTH_JWT_SECRET` разлогинивает пользователей.
- `BOT_HMAC_SECRET` используется и API, и bot: значение должно быть одинаковым.
- После смены пароля БД сначала выполните `ALTER USER` внутри PostgreSQL, затем обновите `POSTGRES_PASSWORD` в Dokploy. Иначе `pgbouncer` и API потеряют доступ.

## 9. Диагностика

Логи деплоя и контейнеров — в UI Dokploy. На хосте:

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}'
docker logs --tail=200 <container>
```

**502 Bad Gateway**

Проверьте health API и frontend в Dokploy, а также что контейнеры подключены к `dokploy-network`. Порты сервисов наружу публиковать не нужно: трафик идёт только через Traefik.

**403 на `/api/v1/auth/*`**

Traefik передаёт `X-Forwarded-Proto=https`. API запущен с `--proxy-headers --forwarded-allow-ips *`, поэтому доверяет заголовкам только внутри Docker-сетей. Не публикуйте порт API на хост.

**Все пользователи выглядят одним IP / срабатывает rate limit**

Бот ходит через внутреннюю сеть `172.31.0.0/24` и исключён из rate limit через `RATE_LIMIT_EXEMPT_NETWORKS`. Если подсеть пересекается с VPN или другой Docker-сетью, измените `ipam` в `compose.dokploy.yml` и синхронно обновите `RATE_LIMIT_EXEMPT_NETWORKS`.

**Webhook не работает**

```bash
TOKEN="$(grep '^TELEGRAM_BOT_TOKEN=' .env.production | cut -d= -f2-)"
curl -s "https://api.telegram.org/bot${TOKEN}/getWebhookInfo"
docker logs --tail=200 <bot-container>
```

Проверьте, что `BOT_WEBHOOK_SECRET` в Dokploy совпадает с секретом, который бот отправил в Telegram (бот делает это сам при старте), и что Traefik маршрутизирует точный путь `/webhook`.

**Порты заняты**

```bash
ss -ltnp | grep -E ':80|:443'
```

Порты должны принадлежать Traefik Dokploy. Остановите host nginx или другой процесс.

## 10. Ограничения

- Схема рассчитана на один сервер без CDN/внешнего балансировщика. При добавлении Cloudflare/LB нужна отдельная настройка real IP и trusted proxies.
- `web.telegram.org` открывает Mini App в iframe: первичная авторизация через `initData` работает, но cross-site refresh-cookie не гарантируется. Нативные Telegram-клиенты поддерживаются полностью.
- Backup покрывает только PostgreSQL. Bot Redis (FSM) и NATS не бэкапятся.
- Автоматического rollback миграций и blue/green deploy нет.
- Секреты живут в Dokploy, TLS-состояние — в volume Traefik. Потеря хоста без off-site копии секретов требует их перевыпуска.
