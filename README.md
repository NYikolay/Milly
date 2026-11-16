# Milly

Milly — Telegram Mini App для задач, напоминаний, финансов и поддержки.

Репозиторий — монорепозиторий: backend, bot, frontend и production deploy-слой живут вместе и версионируются одним коммитом.

## Структура

| Каталог | Что это |
|---|---|
| `backend/` | FastAPI API, Taskiq workers, SQLAlchemy, Alembic |
| `bot/` | aiogram 3 webhook/polling bot |
| `frontend/` | React Router 8 SSR Mini App |
| `deploy/generate-env.sh`, `compose.dokploy.yml` | production deploy через Dokploy |

## Быстрый старт

```bash
(cd backend && poetry install)
(cd bot && poetry install)
(cd frontend && npm ci)
```

Команды проверки — в корневом `AGENTS.md` и в `AGENTS.md` соответствующего каталога.

## Деплой

См. `DEPLOY.md`.

## Документация

- `backend/README.md`
- `frontend/README.md`
- `bot/docs/`
- `docs/superpowers/`
