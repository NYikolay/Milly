# Milly: переход от submodules к монорепозиторию

Date: 2026-11-16
Status: approved
Scope: структура репозитория, история, ветки, worktrees, документация и деплой. Код приложений не меняется.

## 1. Intent

Сделать `NYikolay/Milly` единственным источником истины для backend, bot, frontend и deploy-слоя:

- один `git clone` даёт полностью рабочее дерево;
- изменения API, клиентов и деплоя делаются одним коммитом и проверяются одним прогоном;
- `git worktree` снова работает предсказуемо;
- история и существующие ветки всех трёх проектов сохраняются;
- старые репозитории `Milly-backend`, `Milly-bot`, `Milly-frontend` архивируются.

## 2. Why

Сейчас в корне `Milly` лежит deploy-слой (3 коммита), а `backend/`, `bot/`, `frontend/` подключены как gitlink-и (`160000`) с абсолютными URL в `.gitmodules`; у `bot` URL SSH, у остальных HTTPS. Это уже привело к проблемам, описанным в статье «Reasons to avoid Git submodules»:

- свежий `git clone` без `--recursive` даёт пустые каталоги, хотя `compose.prod.yml` собирает образы из `./backend`, `./bot`, `./frontend`;
- в `backend/` и `frontend/` уже есть `.worktrees/`, а в корне — ещё один `.worktrees/`; это ровно сценарий «submodules break worktrees»;
- `frontend` имеет локальную ветку `feature/reminder-widget-task-meta` (10 уникальных коммитов, 22 коммита отставания от `main`), которую нельзя потерять;
- компоненты связаны жёстко: bot ходит в backend по HMAC, frontend — по OpenAPI; `docs/api.md` продублирован в трёх репозиториях;
- CI нигде нет, поэтому цена рассинхронизации версий особенно высока;
- абсолютные URL и смешанные протоколы ломают mirroring/forking;
- у внутренних репозиториев появляется «публичный API», хотя внешних потребителей нет.

## 3. Goals

1. В `Milly` лежат полные истории `backend`, `bot`, `frontend` под одноимёнными каталогами; gitlink-ов и `.gitmodules` нет.
2. Сохранены все ветки; `feature/reminder-widget-task-meta` перенесена и доступна в новом репозитории.
3. `compose.prod.yml` продолжает работать без изменения build-контекстов (`./backend`, `./bot`, `./frontend`).
4. Все проверки компонентов проходят из монорепозитория; свежий clone проверен на чистой машине/каталоге.
5. `DEPLOY.md` и корневая документация описывают новую структуру; у корня появляются `README.md` и `AGENTS.md`.
6. После успешной миграции и подтверждения владельца старые репозитории получают deprecation-README и архивируются (отложенный шаг, не входит в текущее выполнение).
7. Первый релиз монорепозитория помечен аннотированным тегом.

## 4. Non-goals

- Bazel/Buck2/Pants/Please, Nx/Turborepo, uv workspaces, единый пакетный менеджер.
- CI/CD pipeline и автоматический деплой; это отдельный следующий шаг.
- Изменение кода, API-контрактов, Dockerfile-ов или бизнес-логики.
- Генерация клиентов из OpenAPI и устранение дублирования `docs/api.md`.
- Переписывание истории корневого репозитория и старых репозиториев.
- Перенос локальных `.venv`, `node_modules`, кэшей и `graphify-out`.

## 5. Anti-goals

- Оставить `git subtree` как постоянный двусторонний механизм.
- Продолжать пушить в старые репозитории после архивации.
- Потерять ветку `feature/reminder-widget-task-meta` или историю компонентов.
- Вернуться к submodules или заменить их самодельным lock-файлом без атомарных изменений.

## 6. Constraints

- Все три репозитория чистые; неотправленных коммитов в `main` нет. Ветки `feature/*` существуют только локально.
- `backend`: 214 коммитов, ~18.5 MiB объектов. `bot`: 16 коммитов, ~1.1 MiB. `frontend`: 193 коммита, ~16.5 MiB. Для обычного Git это небольшой монорепозиторий; специальный build system не нужен.
- `git-filter-repo` не установлен; доступны `pipx` и Python 3.14. Установка: `pipx install git-filter-repo`.
- `gh` не установлен; архивация — через GitHub UI или установленный `gh`.
- Docker и Compose доступны; для проверки конфига можно использовать `.env.production.example`; `docker compose config -q` с этим файлом уже проходит.
- Все четыре репозитория приватные (GitHub API без авторизации отдаёт `404`). Владелец — `NYikolay`; при включённой branch protection вместо прямого push в `main` используется PR.
- Целевой поиск секретов по всей истории `backend`, `bot`, `frontend` не нашёл совпадений с типовыми шаблонами ключей. В истории корня остаётся Context7-ключ (раздел 9.7).
- Оригинальные HEAD-и для трассировки:
  - root: `98efb74a6e7f39693bb7c1d41f5abe26e2c017b4`
  - backend: `fc726e6814ff6e264ac98205e6c8e2f017a0aa1e`
  - bot: `2e48b900f954c6d70cd5a20efe53fa0c77473c9a`
  - frontend: `bea2575e53214794a713a1cb5cb198c9f0605a18`

## 7. Approaches considered

### A. Настоящий монорепозиторий через переписывание историй (выбран)

Клоны трёх репозиториев переписываются в подкаталоги (`git filter-repo --to-subdirectory-filter`), импортируются в `Milly` с сохранением всех refs и сливаются в `main`.

Плюсы:
- один clone, один `.git`, worktrees работают;
- атомарные изменения и единый прогон проверок;
- история и ветки сохраняются;
- deploy-пути не меняются;
- нет публичного API у внутренних репозиториев.

Минусы:
- SHA импортированных коммитов меняются (оригиналы остаются в архивных репозиториях);
- требуется разовая операция с историей и аккуратная проверка.

### B. Мультирепо + корневой манифест версий

Корень хранит deploy и `repos.lock` с SHA/тегами, скрипт клонирует нужные версии.

Плюсы: независимые remotes.

Минусы: кросс-репозиторные изменения и их тестирование остаются многошаговыми; проблемы из статьи про public API, testing и refactoring сохраняются. Не выбран.

### C. `git subtree` / `git subrepo`

Встраивает репозитории в корень и позволяет пушить обратно.

Плюсы: лучше submodules, есть возможность синхронизации.

Минусы: push/pull обратно болезненный; для first-party кода это лишняя сложность. Годится как временный мост, не как целевое состояние. Не выбран.

## 8. Target structure

```text
Milly/
  .git/
  .gitignore
  .opencode/
  .worktrees/            # локальные worktrees, gitignored
  AGENTS.md              # роутер к AGENTS.md сервисов
  README.md
  DEPLOY.md
  compose.prod.yml
  .env.production.example
  deploy/
  docs/
    superpowers/
  backend/
  bot/
  frontend/
```

`backend/`, `bot/`, `frontend/` сохраняют свои `AGENTS.md`, README, Dockerfile, compose-файлы и `.gitignore`. Их локальные `.env`, `.venv`, `node_modules`, кэши и `.opencode` остаются вне Git.

## 9. Migration procedure

### 9.1. Freeze и backup

1. Убедиться, что в root, backend, bot, frontend нет незакоммиченных изменений и все `main` отправлены.
2. Сохранить ссылки на локальные feature-ветки:
   - `frontend`: `feature/reminder-widget-task-meta` — 10 уникальных коммитов, сохранить;
   - `backend`: `feature/user-topics` — уникальных коммитов нет, после проверки удалить.
3. Сделать полную резервную копию текущего каталога `~/Projects/Milly` (включая `.env` и игнорируемое состояние) в `~/Projects/Milly-pre-monorepo`. Она остаётся до успешной проверки новой копии.

### 9.2. Переписать истории в подкаталоги

Для каждого репозитория — отдельный временный клон:

```bash
mkdir -p /tmp/milly-mono
git clone --no-local ~/Projects/Milly/backend /tmp/milly-mono/backend-src
git -C /tmp/milly-mono/backend-src filter-repo --to-subdirectory-filter backend --force
```

Аналогично `bot` → `bot/`, `frontend` → `frontend/`. `--to-subdirectory-filter` применяется ко всем refs, поэтому переносятся и `main`, и feature-ветки. После переписывания исходные SHA меняются; mapping фиксируется в этом документе (раздел 6) и в сообщении merge-коммита.

### 9.3. Импортировать в Milly

```bash
git clone git@github.com:NYikolay/Milly.git /tmp/milly-mono/milly
cd /tmp/milly-mono/milly
git checkout -b monorepo-migration

git rm --cached backend bot frontend
git rm .gitmodules
git commit -m "chore: drop git submodules"

git remote add backend-src /tmp/milly-mono/backend-src
git remote add bot-src /tmp/milly-mono/bot-src
git remote add frontend-src /tmp/milly-mono/frontend-src

git fetch backend-src 'refs/heads/*:refs/heads/backend/*'
git fetch bot-src 'refs/heads/*:refs/heads/bot/*'
git fetch frontend-src 'refs/heads/*:refs/heads/frontend/*'

git merge --allow-unrelated-histories --no-ff backend/main -m "merge: import backend history"
git merge --allow-unrelated-histories --no-ff bot/main -m "merge: import bot history"
git merge --allow-unrelated-histories --no-ff frontend/main -m "merge: import frontend history"
```

После слияния:

- удалить `backend/main`, `bot/main`, `frontend/main` как отдельные refs (они достижимы из `main`);
- `frontend/feature/reminder-widget-task-meta` переименовать в `feature/reminder-widget-task-meta`;
- `backend/feature/user-topics` удалить после проверки, что `git merge-base --is-ancestor` подтверждает отсутствие уникальных коммитов;
- удалить временные remotes `*-src`;
- закоммитить mapping старых и новых HEAD-ов в `docs/migration/2026-11-16-submodules-to-monorepo.md` (или в сообщении merge-коммита).

### 9.4. Чистый cutover рабочего каталога

Чтобы не тащить вложенные `.git` и не рисковать потерей локального состояния:

1. Оставить старую копию в `~/Projects/Milly-pre-monorepo`.
2. Клонировать монорепозиторий в `~/Projects/Milly` после того, как ветка `monorepo-migration` проверена и влита в `origin/main`.
3. Перенести только локальные секреты/конфиги:
   - `backend/.env`;
   - `bot/.env`;
   - `frontend/.env*`, если есть;
   - локальные `.opencode/`, если в них есть настройки, которых нет в Git.
4. Переустановить зависимости: `poetry install` в `backend` и `bot`, `npm ci` в `frontend`.
5. Проверить, что перенесённые файлы игнорируются (`git status` чистый).

`.venv`, `node_modules`, `graphify-out`, `.superpowers`, кэши не переносятся: они восстанавливаются командами.

### 9.5. Worktrees

После cutover:

```bash
git worktree add .worktrees/reminder-widget-task-meta feature/reminder-widget-task-meta
```

Старые worktrees внутри `backend/.worktrees` и `frontend/.worktrees` не переносятся. В корневом `.gitignore` добавить `.worktrees/`. Ветка `feature/...` может отставать от `main`; её обновление — отдельная задача, не часть миграции.

### 9.6. Документация и корневые файлы

- `README.md`: краткое описание Milly, структура, быстрый старт, ссылка на `DEPLOY.md`.
- `AGENTS.md`: корневой роутер. Указывает, что `backend/AGENTS.md`, `bot/AGENTS.md`, `frontend/AGENTS.md` — источник правил для своих поддеревьев; кросс-сервисные изменения делаются одним коммитом; проверки запускаются по затронутым сервисам; worktrees создаются только в корне.
- `DEPLOY.md`:
  - источник — монорепозиторий, `git clone` без `git submodule update`;
  - rsync дополнительно исключает `.worktrees/`, `*/.env`, `*/.env.*`, кэши и `graphify-out`;
  - build-контексты и команды compose не меняются;
  - при обновлении достаточно обновить один репозиторий.
- В `docs/superpowers/specs/2026-11-16-production-deployment-design.md` добавить в начало пометку, что структура репозитория изменена этим документом (исторический текст не переписывать).
- Корневой `.gitignore`: добавить `.worktrees/`, `.DS_Store`, `.idea/`, `graphify-out/` для корня; правила подкаталогов остаются в их `.gitignore`.

### 9.7. Отдельно: секрет в `.opencode/opencode.jsonc`

В корневом `.opencode/opencode.jsonc` закоммичен API-ключ Context7. Репозиторий приватный, но ключ нужно отозвать/ротировать и убрать литерал из файла (загрузка из окружения или локального конфига). Это не блокирует миграцию, но должно быть сделано сразу после неё. Полный аудит истории остальных репозиториев не требуется: целевой поиск по типовым шаблонам ключей совпадений не дал.

## 10. Verification

Автоматически/локально:

```bash
# нет gitlink-ов и .gitmodules
test ! -e .gitmodules
test -z "$(git ls-files -s | awk '$1 == 160000')"

# свежий clone содержит все компоненты
git clone . /tmp/milly-fresh-clone
test -f /tmp/milly-fresh-clone/backend/pyproject.toml
test -f /tmp/milly-fresh-clone/bot/pyproject.toml
test -f /tmp/milly-fresh-clone/frontend/package.json
test -f /tmp/milly-fresh-clone/deploy/nginx/Dockerfile

# worktree работает в свежем clone
git -C /tmp/milly-fresh-clone worktree add /tmp/milly-fresh-wt -b test-wt

# история доступна
git log --follow --oneline backend/src/backend/main.py
git log --oneline --all --graph | head -50
```

Проверки компонентов:

```bash
(cd backend && poetry run pytest -q && poetry run ruff check . && \
  poetry run ruff format --check src tests && poetry run mypy src tests)

(cd bot && .venv/bin/python -m pytest && pre-commit run --all-files)

(cd frontend && npm test && npm run typecheck && npm run build)
```

Проверка deploy-слоя:

```bash
docker compose --env-file .env.production.example -f compose.prod.yml config -q
docker compose --env-file .env.production.example -f compose.prod.yml build api frontend bot
```

Сверка деревьев: для каждого исходного репозитория сравнить список файлов `git archive HEAD` с `git ls-tree -r --name-only main:<prefix>`. Списки должны совпадать.

Дополнительно проверить, что в отслеживаемых файлах нет `.env`, кроме `*.example`, и что `git status` чистый после cutover.

## 11. Cutover, archive, rollback

Решение владельца: в текущее выполнение входит только монорепозиторий (шаги 1–4). Деплой на сервер и архивация — отдельные отложенные cutover-шаги; внешних потребителей старых репозиториев, кроме локального дерева и сервера, нет.

1. Проверить ветку `monorepo-migration` по разделу 10.
2. Отправить её в `origin`, проверить свежий clone с GitHub.
3. Влить в `main` (fast-forward или merge) и отправить `main`.
4. Поставить аннотированный тег `v2026.11.16`.
5. Опционально: задеплоить сервер из монорепозитория по обновлённому `DEPLOY.md`; проверить `ps`, `curl`, webhook, Mini App. Сервер сейчас получает код через rsync из локального дерева, а не через clone старых репозиториев, поэтому архивация от этого шага не зависит.
6. Перед архивацией проверить внешних потребителей: скрипты на сервере и локальные скрипты, GitHub webhooks/deploy keys/Actions, package-ссылки, открытые PR/issues. Если внешних потребителей нет и владелец подтвердил архивацию:
7. В старых репозиториях добавить в начало README строку «Moved to NYikolay/Milly; repository archived» и отправить коммит.
8. Архивировать: `gh repo archive NYikolay/Milly-backend`, `... Milly-bot`, `... Milly-frontend` (или через GitHub UI).
9. Удалить `~/Projects/Milly-pre-monorepo` после успешного деплоя и периода уверенности.

Rollback:

- до архивации: вернуть предыдущий `main` корня (`98efb74`), старые репозитории не тронуты, `git submodule update --init --recursive` снова работает;
- после архивации: разarchивировать старые репозитории и повторить сценарий выше;
- на сервере: вернуть предыдущее дерево/тег и пересобрать.

## 12. Risks

- `filter-repo` меняет SHA; оригиналы сохранены в архивных репозиториях, mapping зафиксирован.
- Ошибка при импорте refs может потерять feature-ветку; перед миграцией есть backup и проверка количества коммитов (10 для frontend).
- Вложенные `.git` в старом каталоге могут мешать, если делать cutover «на месте»; поэтому выбран чистый clone.
- Локальные `.env` можно забыть перенести; чеклист раздела 9.4 обязателен.
- Внешних потребителей старых репозиториев нет (подтверждено владельцем); перед отложенной архивацией всё равно проверить скрипты на сервере и GitHub-интеграции.
- Секрет Context7 уже в истории; ротация обязательна независимо от миграции.

## 13. Follow-ups (не входят в эту миграцию)

- Path-filtered CI для `backend`, `bot`, `frontend` и deploy-слоя.
- Корневой `Makefile`/`justfile` с командами `check-backend`, `check-bot`, `check-frontend`, `compose-config`.
- Генерация клиентов frontend/bot из `GET /openapi.json`, чтобы убрать дублирование `docs/api.md`.
- Обновление `feature/reminder-widget-task-meta` относительно нового `main`.

## 14. Decisions left to the builder

- Точные сообщения merge/final commit и формат migration notes.
- Нужен ли корневой `Makefile` сразу или после миграции.
- Архивировать сразу после успешного деплоя или выдержать паузу (старые репозитории можно разarchивировать).
