# AGENTS.md

Правила для coding-агентов в монорепозитории Milly.

## 1. Структура

- `backend/`, `bot/`, `frontend/` — независимые сервисы с собственными `AGENTS.md`; они главные для своих поддеревьев.
- `deploy/generate-env.sh`, `compose.dokploy.yml`, `DEPLOY.md` — production deploy-слой (Dokploy).
- `docs/superpowers/` — спеки и планы.
- Submodules не используются. Не добавляй `.gitmodules`, gitlink-и и `git subtree`.

## 2. Изменения

- Кросс-сервисное изменение (API + клиент, контракт, конфиг) делай одним коммитом/PR и проверяй все затронутые сервисы.
- Следуй `backend/AGENTS.md`, `bot/AGENTS.md`, `frontend/AGENTS.md` для их каталогов.
- Не меняй build-контексты `compose.dokploy.yml` без явной причины: `./backend`, `./bot`, `./frontend`.

## 3. Проверки

```bash
(cd backend && poetry run pytest -q && poetry run ruff check . && \
  poetry run ruff format --check src tests && poetry run mypy src tests)
(cd bot && .venv/bin/python -m pytest) && pre-commit run --all-files
(cd frontend && npm test && npm run typecheck && npm run build)
docker compose --env-file .env.production.example -f compose.dokploy.yml config -q
```

## 4. Worktrees

Создавай worktrees только в корне: `.worktrees/<name>`; каталог gitignored.

```bash
git worktree add .worktrees/<name> <branch>
```

## 5. Секреты

- `.env`, `.env.production`, токены и ключи не коммить; канонические шаблоны — `*.example`.
- Для OpenCode используй `{env:...}` вместо литеральных ключей.
