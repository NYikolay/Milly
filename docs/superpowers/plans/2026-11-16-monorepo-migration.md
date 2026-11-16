# Milly Monorepo Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перенести `backend`, `bot` и `frontend` из git submodules в один настоящий монорепозиторий Milly с сохранением истории и веток, не меняя код приложений и пути deploy-слоя.

**Architecture:** Три исходные истории переписываются в подкаталоги через `git filter-repo`, импортируются в свежий clone корневого репозитория как namespaced refs и сливаются в `main` с `--allow-unrelated-histories`. Локальный cutover делается через чистый clone, чтобы не тащить вложенные `.git`; worktrees переносятся в корневой `.worktrees/`.

**Tech Stack:** Git 2.53, `git-filter-repo` (pipx), Python 3.14, Poetry, npm, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-11-16-monorepo-migration-design.md`

## Global Constraints

- Код приложений, API-контракты, Dockerfile-ы и `compose.prod.yml` не меняются.
- После миграции не должно остаться `.gitmodules`, gitlink-ов (`160000`) и вложенных `.git` в `backend/`, `bot/`, `frontend/`.
- Ветка `feature/reminder-widget-task-meta` из frontend сохраняется (10 уникальных коммитов; ветка отстаёт от `main` на 22 коммита).
- `.env`, `.venv`, `node_modules`, `graphify-out`, `.superpowers` и кэши не коммитятся и не переносятся в git.
- Build-контексты в `compose.prod.yml` остаются `./backend`, `./bot`, `./frontend`.
- Старые GitHub-репозитории в этом плане не архивируются и не изменяются.
- Все команды выполняются из `~/Projects/Milly`, если не указано иное.
- Сообщения коммитов — conventional commits, как в текущем репозитории.
- Секреты не печатать в лог и не коммитить.

## Review Focus

- Свежий clone без `--recursive` должен содержать весь код и deploy-файлы; иначе миграция не решает главную проблему.
- Ветка frontend с 10 уникальными коммитами должна пережить переписывание истории и быть доступной на origin.
- В дереве не должно остаться gitlink-ов, `.gitmodules` и вложенных `.git`; иначе Git снова начнёт вести себя как с submodules.
- Локальные `.env` не должны попасть в git или на сервер через rsync.
- `compose.prod.yml` должен собирать backend, bot и frontend из новых обычных каталогов.
- Worktree должен создаваться и удаляться без повреждения `.git`.

---

### Task 1: Preflight и backup

**Files:**
- No repository files changed.

**Interfaces:**
- Consumes: nothing.
- Produces: clean source state, full backup at `~/Projects/Milly-pre-monorepo`, working `git-filter-repo`.

- [ ] **Step 1: Проверить чистоту всех репозиториев**

Run:

```bash
cd ~/Projects/Milly
git status --porcelain=v1 --branch
for d in backend bot frontend; do
  echo "=== $d ==="
  git -C "$d" status --porcelain=v1 --branch
done
```

Expected: у всех `nothing to commit, working tree clean`, ветки `main` синхронизированы с origin.

- [ ] **Step 2: Зафиксировать ветки и их уникальные коммиты**

Run:

```bash
git -C frontend rev-list --count main..feature/reminder-widget-task-meta
git -C backend rev-list --count main..feature/user-topics
git -C backend rev-parse HEAD
git -C bot rev-parse HEAD
git -C frontend rev-parse HEAD
git rev-parse HEAD
```

Expected: `10`, `0`, затем SHA, совпадающие с разделом 6 дизайна:
`fc726e6814ff6e264ac98205e6c8e2f017a0aa1e`, `2e48b900f954c6d70cd5a20efe53fa0c77473c9a`, `bea2575e53214794a713a1cb5cb198c9f0605a18`, `98efb74a6e7f39693bb7c1d41f5abe26e2c017b4`.

- [ ] **Step 3: Сделать полный backup текущего каталога**

Run:

```bash
cd ~/Projects
rm -rf Milly-pre-monorepo
cp -a Milly Milly-pre-monorepo
du -sh Milly Milly-pre-monorepo
```

Expected: обе директории одного размера; backup включает `.git`, `.env`, `.venv` и `node_modules`.

- [ ] **Step 4: Установить git-filter-repo**

Run:

```bash
pipx install git-filter-repo
git filter-repo --version
```

Expected: печатается версия. Если `git filter-repo` не найден, использовать `~/.local/bin/git-filter-repo` и добавить его в `PATH`.

---

### Task 2: Переписать истории компонентов в подкаталоги

**Files:**
- Create: `/tmp/milly-mono/backend-src/`, `/tmp/milly-mono/bot-src/`, `/tmp/milly-mono/frontend-src/` (временные клоны, не часть репозитория).

**Interfaces:**
- Consumes: clean repositories from Task 1.
- Produces: три переписанных репозитория, где все файлы лежат под `backend/`, `bot/`, `frontend/`; все локальные ветки сохранены.

- [ ] **Step 1: Создать временные клоны**

Run:

```bash
rm -rf /tmp/milly-mono
mkdir -p /tmp/milly-mono
git clone --no-local ~/Projects/Milly/backend /tmp/milly-mono/backend-src
git clone --no-local ~/Projects/Milly/bot /tmp/milly-mono/bot-src
git clone --no-local ~/Projects/Milly/frontend /tmp/milly-mono/frontend-src
```

Expected: три чистых клона без ошибок.

- [ ] **Step 2: Переписать backend**

Run:

```bash
git -C /tmp/milly-mono/backend-src filter-repo --to-subdirectory-filter backend --force
git -C /tmp/milly-mono/backend-src for-each-ref --format='%(refname:short)' refs/heads/
git -C /tmp/milly-mono/backend-src ls-tree --name-only HEAD
```

Expected: ветки `main` и `feature/user-topics`; в дереве один каталог `backend/`.

- [ ] **Step 3: Переписать bot**

Run:

```bash
git -C /tmp/milly-mono/bot-src filter-repo --to-subdirectory-filter bot --force
git -C /tmp/milly-mono/bot-src for-each-ref --format='%(refname:short)' refs/heads/
git -C /tmp/milly-mono/bot-src ls-tree --name-only HEAD
```

Expected: ветка `main`; в дереве один каталог `bot/`.

- [ ] **Step 4: Переписать frontend**

Run:

```bash
git -C /tmp/milly-mono/frontend-src filter-repo --to-subdirectory-filter frontend --force
git -C /tmp/milly-mono/frontend-src for-each-ref --format='%(refname:short)' refs/heads/
git -C /tmp/milly-mono/frontend-src ls-tree --name-only HEAD
```

Expected: ветки `main` и `feature/reminder-widget-task-meta`; в дереве один каталог `frontend/`.

- [ ] **Step 5: Проверить, что деревья не изменились**

Run:

```bash
test "$(git -C ~/Projects/Milly/backend rev-parse 'HEAD^{tree}')" = \
     "$(git -C /tmp/milly-mono/backend-src rev-parse main:backend)"
test "$(git -C ~/Projects/Milly/bot rev-parse 'HEAD^{tree}')" = \
     "$(git -C /tmp/milly-mono/bot-src rev-parse main:bot)"
test "$(git -C ~/Projects/Milly/frontend rev-parse 'HEAD^{tree}')" = \
     "$(git -C /tmp/milly-mono/frontend-src rev-parse main:frontend)"
test "$(git -C ~/Projects/Milly/frontend rev-parse 'feature/reminder-widget-task-meta^{tree}')" = \
     "$(git -C /tmp/milly-mono/frontend-src rev-parse feature/reminder-widget-task-meta:frontend)"
echo "trees match"
```

Expected: `trees match`; команды `test` завершаются с кодом 0.

---

### Task 3: Собрать ветку monorepo-migration

**Files:**
- Modify: index (удаление gitlink-ов), `.gitmodules` (удаление).
- Create: `docs/migration/2026-11-16-submodules-to-monorepo.md`.
- Import: trees `backend/`, `bot/`, `frontend/` из Task 2.

**Interfaces:**
- Consumes: rewritten repositories from Task 2.
- Produces: ветка `monorepo-migration` в `/tmp/milly-mono/milly` с полным деревом и историей; refs `feature/reminder-widget-task-meta`.

- [ ] **Step 1: Клонировать Milly и создать ветку миграции**

Run:

```bash
git clone git@github.com:NYikolay/Milly.git /tmp/milly-mono/milly
cd /tmp/milly-mono/milly
git checkout -b monorepo-migration
```

Expected: свежий clone без инициализированных submodules; текущая ветка `monorepo-migration`.

- [ ] **Step 2: Удалить gitlink-и и .gitmodules**

Run:

```bash
git rm --cached backend bot frontend
git rm .gitmodules
git commit -m "chore: drop git submodules"
```

Expected: коммит создан; `git ls-files -s | awk '$1 == 160000'` ничего не печатает.

- [ ] **Step 3: Импортировать refs трёх репозиториев**

Run:

```bash
git remote add backend-src /tmp/milly-mono/backend-src
git remote add bot-src /tmp/milly-mono/bot-src
git remote add frontend-src /tmp/milly-mono/frontend-src
git fetch backend-src 'refs/heads/*:refs/heads/backend/*'
git fetch bot-src 'refs/heads/*:refs/heads/bot/*'
git fetch frontend-src 'refs/heads/*:refs/heads/frontend/*'
git for-each-ref --format='%(refname:short)' refs/heads/
```

Expected: локальные refs `backend/main`, `backend/feature/user-topics`, `bot/main`, `frontend/main`, `frontend/feature/reminder-widget-task-meta`, `monorepo-migration`.

- [ ] **Step 4: Слить mainlines в монорепозиторий**

Run:

```bash
git merge --allow-unrelated-histories --no-ff backend/main -m "merge: import backend history"
git merge --allow-unrelated-histories --no-ff bot/main -m "merge: import bot history"
git merge --allow-unrelated-histories --no-ff frontend/main -m "merge: import frontend history"
```

Expected: три merge-коммита без конфликтов.

- [ ] **Step 5: Удалить временные main-refs и переименовать feature-ветку**

Run:

```bash
git merge-base --is-ancestor backend/feature/user-topics backend/main && echo "backend feature is merged"
git branch -d backend/main bot/main frontend/main
git branch -d backend/feature/user-topics
git branch -m frontend/feature/reminder-widget-task-meta feature/reminder-widget-task-meta
git remote remove backend-src
git remote remove bot-src
git remote remove frontend-src
git for-each-ref --format='%(refname:short)' refs/heads/
```

Expected: `backend feature is merged`; остаются `monorepo-migration`, `main`, `feature/reminder-widget-task-meta`.

- [ ] **Step 6: Записать migration notes**

Run:

```bash
mkdir -p docs/migration
{
  echo "# Submodules to monorepo migration"
  echo
  echo "Date: 2026-11-16"
  echo
  echo "## Source repositories"
  echo
  echo "| Component | Repository | Original HEAD |"
  echo "|---|---|---|"
  echo "| root | NYikolay/Milly | 98efb74a6e7f39693bb7c1d41f5abe26e2c017b4 |"
  echo "| backend | NYikolay/Milly-backend | fc726e6814ff6e264ac98205e6c8e2f017a0aa1e |"
  echo "| bot | NYikolay/Milly-bot | 2e48b900f954c6d70cd5a20efe53fa0c77473c9a |"
  echo "| frontend | NYikolay/Milly-frontend | bea2575e53214794a713a1cb5cb198c9f0605a18 |"
  echo
  echo "## Merge commits"
  echo
  echo '```'
  git log --oneline --merges -4
  echo '```'
  echo
  echo "## Branches"
  echo
  echo "- feature/reminder-widget-task-meta preserved from Milly-frontend; 10 commits ahead of main, 22 commits behind."
  echo "- backend feature/user-topics was fully contained in main and removed."
  echo
  echo "## Verification"
  echo
  echo "See docs/superpowers/plans/2026-11-16-monorepo-migration.md."
} > docs/migration/2026-11-16-submodules-to-monorepo.md
git add docs/migration/2026-11-16-submodules-to-monorepo.md
git commit -m "docs: record submodule-to-monorepo migration"
```

Expected: файл создан и закоммичен.

---

### Task 4: Проверить целостность дерева и истории

**Files:**
- No repository files changed unless verification finds a defect.

**Interfaces:**
- Consumes: `monorepo-migration` from Task 3.
- Produces: доказательство, что деревья и ветки совпадают с источниками.

- [ ] **Step 1: Проверить отсутствие submodules и gitlink-ов**

Run:

```bash
cd /tmp/milly-mono/milly
test ! -e .gitmodules
test -z "$(git ls-files -s | awk '$1 == 160000')"
test -z "$(find backend bot frontend -name .git -print -quit)"
echo "no submodules"
```

Expected: `no submodules`.

- [ ] **Step 2: Сверить деревья по blob/tree hash**

Run:

```bash
test "$(git rev-parse monorepo-migration:backend)" = "$(git -C /tmp/milly-mono/backend-src rev-parse 'main:backend')"
test "$(git rev-parse monorepo-migration:bot)" = "$(git -C /tmp/milly-mono/bot-src rev-parse 'main:bot')"
test "$(git rev-parse monorepo-migration:frontend)" = "$(git -C /tmp/milly-mono/frontend-src rev-parse 'main:frontend')"
test "$(git rev-parse feature/reminder-widget-task-meta:frontend)" = \
     "$(git -C /tmp/milly-mono/frontend-src rev-parse 'feature/reminder-widget-task-meta:frontend')"
echo "trees match"
```

Expected: `trees match`.

- [ ] **Step 3: Проверить историю и ветку**

Run:

```bash
git log --follow --oneline -- backend/src/backend/main.py | head -3
git rev-list --count monorepo-migration..feature/reminder-widget-task-meta
git log --oneline --graph --all | head -30
```

Expected: `git log --follow` показывает коммиты backend; счётчик равен `10`; на графе видны три mainline.

---

### Task 5: Корневые README, AGENTS, .gitignore и DEPLOY

**Files:**
- Create: `README.md`
- Create: `AGENTS.md`
- Create: `docs/superpowers/specs/2026-11-16-monorepo-migration-design.md` (копия из старого рабочего дерева)
- Create: `docs/superpowers/plans/2026-11-16-monorepo-migration.md` (копия этого плана)
- Modify: `.gitignore`
- Modify: `DEPLOY.md`
- Modify: `docs/superpowers/specs/2026-11-16-production-deployment-design.md`

**Interfaces:**
- Consumes: monorepo tree from Task 3.
- Produces: корневая документация и правила, описывающие монорепозиторий; обновлённый deploy-гайд.

- [ ] **Step 1: Создать README.md**

````markdown
# Milly

Milly — Telegram Mini App для задач, напоминаний, финансов и поддержки.

Репозиторий — монорепозиторий: backend, bot, frontend и production deploy-слой живут вместе и версионируются одним коммитом.

## Структура

| Каталог | Что это |
|---|---|
| `backend/` | FastAPI API, Taskiq workers, SQLAlchemy, Alembic |
| `bot/` | aiogram 3 webhook/polling bot |
| `frontend/` | React Router 8 SSR Mini App |
| `deploy/`, `compose.prod.yml` | production nginx/certbot и Docker Compose |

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
````

- [ ] **Step 2: Создать AGENTS.md**

````markdown
# AGENTS.md

Правила для coding-агентов в монорепозитории Milly.

## 1. Структура

- `backend/`, `bot/`, `frontend/` — независимые сервисы с собственными `AGENTS.md`; они главные для своих поддеревьев.
- `deploy/`, `compose.prod.yml`, `DEPLOY.md` — production deploy-слой.
- `docs/superpowers/` — спеки и планы.
- Submodules не используются. Не добавляй `.gitmodules`, gitlink-и и `git subtree`.

## 2. Изменения

- Кросс-сервисное изменение (API + клиент, контракт, конфиг) делай одним коммитом/PR и проверяй все затронутые сервисы.
- Следуй `backend/AGENTS.md`, `bot/AGENTS.md`, `frontend/AGENTS.md` для их каталогов.
- Не меняй build-контексты `compose.prod.yml` без явной причины: `./backend`, `./bot`, `./frontend`.

## 3. Проверки

```bash
(cd backend && poetry run pytest -q && poetry run ruff check . && \
  poetry run ruff format --check src tests && poetry run mypy src tests)
(cd bot && .venv/bin/python -m pytest && pre-commit run --all-files)
(cd frontend && npm test && npm run typecheck && npm run build)
docker compose --env-file .env.production.example -f compose.prod.yml config -q
```

## 4. Worktrees

Создавай worktrees только в корне: `.worktrees/<name>`; каталог gitignored.

```bash
git worktree add .worktrees/<name> <branch>
```

## 5. Секреты

- `.env`, `.env.production`, токены и ключи не коммить; канонические шаблоны — `*.example`.
- Для OpenCode используй `{env:...}` вместо литеральных ключей.
````

- [ ] **Step 3: Дополнить .gitignore**

Добавить в конец `.gitignore`:

```gitignore
.worktrees/
.idea/
.DS_Store
graphify-out/
.superpowers/
.mypy_cache/
.pytest_cache/
.ruff_cache/
__pycache__/
.venv/
node_modules/
```

- [ ] **Step 4: Обновить DEPLOY.md — источник кода**

В разделе 2 после строки «Скопируйте проект на сервер и перейдите в его корень.» добавить:

````markdown
Репозиторий — монорепозиторий: `backend/`, `bot/` и `frontend/` уже входят в него. Клонируйте один репозиторий:

```bash
git clone https://github.com/NYikolay/Milly.git /opt/milly
cd /opt/milly
```

`git submodule update` не нужен.
````

- [ ] **Step 5: Обновить DEPLOY.md — rsync excludes**

В команду `rsync` в разделе 5 добавить исключения:

```bash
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
```

После команды добавить строку: «Исключения `*/.env` не дают локальным dev-секретам попасть на сервер.»

- [ ] **Step 6: Добавить пометку в production deployment design**

В `docs/superpowers/specs/2026-11-16-production-deployment-design.md` после блока `Scope:` добавить:

```markdown
> Update 2026-11-16: структура репозитория изменена — `backend/`, `bot/`, `frontend/` теперь входят в монорепозиторий Milly. Историческое ограничение в разделе 5 о том, что корень не является git-репозиторием, больше не действует. См. `docs/superpowers/specs/2026-11-16-monorepo-migration-design.md`.
```

- [ ] **Step 7: Скопировать дизайн и план в монорепозиторий**

Run:

```bash
cp ~/Projects/Milly/docs/superpowers/specs/2026-11-16-monorepo-migration-design.md \
   docs/superpowers/specs/
cp ~/Projects/Milly/docs/superpowers/plans/2026-11-16-monorepo-migration.md \
   docs/superpowers/plans/
```

Expected: оба файла лежат в `/tmp/milly-mono/milly/docs/superpowers/`.

- [ ] **Step 8: Закоммитить документацию**

Run:

```bash
git add README.md AGENTS.md .gitignore DEPLOY.md \
  docs/superpowers/specs/2026-11-16-production-deployment-design.md \
  docs/superpowers/specs/2026-11-16-monorepo-migration-design.md \
  docs/superpowers/plans/2026-11-16-monorepo-migration.md
git commit -m "docs: describe monorepo layout and deployment"
```

Expected: коммит создан.

---

### Task 6: Убрать закоммиченный Context7-ключ

**Files:**
- Modify: `.opencode/opencode.jsonc`

**Interfaces:**
- Consumes: current root config.
- Produces: конфиг без литерального секрета; ключ читается из `CONTEXT7_API_KEY`.

- [ ] **Step 1: Заменить литеральный ключ на env-подстановку**

В `.opencode/opencode.jsonc` заменить значение `CONTEXT7_API_KEY` на:

```json
"CONTEXT7_API_KEY": "{env:CONTEXT7_API_KEY}"
```

Не печатать старое значение в терминал.

- [ ] **Step 2: Проверить, что литерала нет в файле**

Run:

```bash
! grep -q 'ctx7sk-' .opencode/opencode.jsonc
echo "no literal key"
```

Expected: `no literal key`.

- [ ] **Step 3: Закоммитить**

Run:

```bash
git add .opencode/opencode.jsonc
git commit -m "chore: load context7 api key from environment"
```

Expected: коммит создан.

- [ ] **Step 4: Ручное действие владельца**

Отозвать старый ключ Context7 и выпустить новый; задать `CONTEXT7_API_KEY` в окружении. Это действие нельзя проверить из репозитория; оно обязательно, потому что ключ остаётся в истории.

---

### Task 7: Отправить ветку и выполнить локальный cutover

**Files:**
- No repository files changed in the old tree; local filesystem moves from submodule layout to monorepo clone.

**Interfaces:**
- Consumes: `monorepo-migration` and `feature/reminder-widget-task-meta` from Task 3.
- Produces: `/home/nyikolay/Projects/Milly` — чистый clone монорепозитория на ветке `monorepo-migration`; backup в `Milly-pre-monorepo`; зависимости установлены.

- [ ] **Step 1: Отправить ветки в origin**

Run:

```bash
cd /tmp/milly-mono/milly
git push -u origin monorepo-migration
git push origin feature/reminder-widget-task-meta
git ls-remote --heads origin
```

Expected: на origin есть `refs/heads/monorepo-migration` и `refs/heads/feature/reminder-widget-task-meta`.

- [ ] **Step 2: Переместить старый каталог и клонировать монорепозиторий**

Run:

```bash
cd ~/Projects
rm -rf Milly-pre-monorepo
mv Milly Milly-pre-monorepo
git clone git@github.com:NYikolay/Milly.git Milly
cd Milly
git checkout monorepo-migration
```

`rm -rf` обновляет backup: в `Milly-pre-monorepo` остаётся актуальное старое дерево с `.env`, а не копия из Task 1. Expected: `~/Projects/Milly` — новый clone; текущая ветка `monorepo-migration`.

- [ ] **Step 3: Перенести локальные .env и локальные конфиги**

Run:

```bash
cp -p ../Milly-pre-monorepo/backend/.env backend/.env
cp -p ../Milly-pre-monorepo/bot/.env bot/.env
[ -f ../Milly-pre-monorepo/.env.production ] && cp -p ../Milly-pre-monorepo/.env.production .env.production
for f in ../Milly-pre-monorepo/frontend/.env*; do
  [ -e "$f" ] || continue
  base=$(basename "$f")
  [ "$base" = ".env.example" ] && continue
  cp -p "$f" "frontend/$base"
done
for d in backend bot frontend; do
  [ -d "../Milly-pre-monorepo/$d/.opencode" ] && cp -a "../Milly-pre-monorepo/$d/.opencode" "$d/.opencode"
done
git status --short
```

Expected: `git status --short` пустой; `.env` и `.opencode` игнорируются.

- [ ] **Step 4: Установить зависимости**

Run:

```bash
(cd backend && poetry install)
(cd bot && poetry install)
(cd frontend && npm ci)
```

Expected: команды завершаются успешно; создаются `backend/.venv`, `bot/.venv`, `frontend/node_modules`.

- [ ] **Step 5: Создать корневой worktree**

Run:

```bash
git worktree add .worktrees/reminder-widget-task-meta feature/reminder-widget-task-meta
git worktree list
```

Expected: в списке есть основной каталог и `.worktrees/reminder-widget-task-meta`.

---

### Task 8: Прогнать проверки компонентов и deploy-слоя

**Files:**
- No repository files changed unless a migration-caused defect is found.

**Interfaces:**
- Consumes: local monorepo from Task 7 with installed dependencies.
- Produces: доказательство, что все компоненты и compose-конфиг работают из новой структуры.

- [ ] **Step 1: Backend**

Run:

```bash
cd ~/Projects/Milly/backend
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
```

Expected: все команды завершаются с кодом 0.

- [ ] **Step 2: Bot**

Run:

```bash
cd ~/Projects/Milly/bot
.venv/bin/python -m pytest
pre-commit run --all-files
```

Expected: тесты и pre-commit проходят.

- [ ] **Step 3: Frontend**

Run:

```bash
cd ~/Projects/Milly/frontend
npm test
npm run typecheck
npm run build
```

Expected: тесты, typecheck и build проходят.

- [ ] **Step 4: Compose config и сборка образов**

Run:

```bash
cd ~/Projects/Milly
docker compose --env-file .env.production.example -f compose.prod.yml config -q
docker compose --env-file .env.production.example -f compose.prod.yml build api frontend bot
```

Expected: `config -q` без вывода; все три образа собираются.

- [ ] **Step 5: Проверить чистоту git**

Run:

```bash
cd ~/Projects/Milly
git status --short
git ls-files | grep -E '(^|/)\.env' || true
```

Expected: `git status --short` пустой; среди tracked-файлов только `*.example` для env.

---

### Task 9: Влить в main, поставить тег и проверить свежий clone

**Files:**
- No repository files changed except tag.

**Interfaces:**
- Consumes: verified `monorepo-migration`.
- Produces: `origin/main` — монорепозиторий; тег `v2026.11.16`; свежий clone проверен.

- [ ] **Step 1: Влить ветку в main и отправить**

Run:

```bash
cd ~/Projects/Milly
git checkout main
git merge --ff-only monorepo-migration
git push origin main
```

Expected: fast-forward merge, push успешен. Если branch protection запрещает push, создать PR из `monorepo-migration` и влить через GitHub UI; не делать force-push.

- [ ] **Step 2: Поставить и отправить тег**

Run:

```bash
git tag -a v2026.11.16 -m "Milly monorepo migration"
git push origin v2026.11.16
```

Expected: тег создан и отправлен.

- [ ] **Step 3: Проверить свежий clone из GitHub**

Run:

```bash
rm -rf /tmp/milly-post-merge /tmp/milly-post-merge-wt
git clone git@github.com:NYikolay/Milly.git /tmp/milly-post-merge
test -f /tmp/milly-post-merge/backend/pyproject.toml
test -f /tmp/milly-post-merge/bot/pyproject.toml
test -f /tmp/milly-post-merge/frontend/package.json
test -f /tmp/milly-post-merge/deploy/nginx/Dockerfile
test ! -e /tmp/milly-post-merge/.gitmodules
git -C /tmp/milly-post-merge worktree add /tmp/milly-post-merge-wt -b post-merge-test
git -C /tmp/milly-post-merge log --follow --oneline -- backend/src/backend/main.py | head -1
git -C /tmp/milly-post-merge rev-list --count main..origin/feature/reminder-widget-task-meta
```

Expected: все `test` проходят; worktree создаётся; `git log --follow` показывает коммит; счётчик равен `10`.

---

### Task 10: Очистка и передача

**Files:**
- No repository files changed.

**Interfaces:**
- Consumes: verified monorepo on `origin/main`.
- Produces: чистое рабочее окружение; backup сохранён до деплоя; отложенные шаги перечислены.

- [ ] **Step 1: Удалить временные каталоги**

Run:

```bash
rm -rf /tmp/milly-mono /tmp/milly-post-merge /tmp/milly-post-merge-wt
```

Expected: временные каталоги удалены.

- [ ] **Step 2: Оставить backup до деплоя**

Run:

```bash
du -sh ~/Projects/Milly-pre-monorepo
git -C ~/Projects/Milly status --short
git -C ~/Projects/Milly worktree list
```

Expected: backup существует; рабочее дерево чистое; worktree на месте. Не удалять backup до успешного production deploy.

- [ ] **Step 3: Зафиксировать отложенные шаги**

Отложено по решению владельца:

- деплой на сервер по обновлённому `DEPLOY.md`;
- deprecation-README и архивация `Milly-backend`, `Milly-bot`, `Milly-frontend`;
- ротация Context7-ключа (ручное действие из Task 6);
- path-filtered CI, корневой `Makefile`/`justfile`, генерация клиентов из OpenAPI.

Критерий завершения миграции: `origin/main` содержит монорепозиторий, свежий clone проходит проверки Task 9, тег `v2026.11.16` отправлен, backup сохранён.
