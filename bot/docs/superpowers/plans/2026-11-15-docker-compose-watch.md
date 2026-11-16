# docker compose watch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dev edits under `src/` restart the Dockerized bot automatically, without image rebuilds.

**Architecture:** Add `develop.watch` to the `bot` service in `docker-compose.yml`: `sync+restart` for `./src`, `rebuild` for dependency manifests. `docker compose watch` becomes the dev command; `docker compose up` is unchanged.

**Tech Stack:** Docker Compose v5.6.0, YAML.

**Spec:** `docs/superpowers/specs/2026-11-15-docker-compose-watch-design.md`

## Global Constraints

- Do not change the Dockerfile command, user, or dependencies; the only
  allowed Dockerfile change is `COPY ... --chown=bot:bot` for `src`
  (watch deletions/renames run as the container user).
- Compose file must stay valid: `docker compose config --quiet` exits 0.
- No commits unless the user explicitly asks (project AGENTS.md rule).
- Documentation must reflect reality; keep AGENTS.md sections 1 and 6 accurate.

## Review Focus

- `.env` changes are not picked up by `sync+restart`; docs must say `--force-recreate` is required.
- Dependency changes must trigger `rebuild`, not `sync+restart`.
- Watch must not alter the behavior of plain `docker compose up`.

---

### Task 1: Add watch rules to compose

**Files:**
- Modify: `docker-compose.yml` (`bot` service, after `build`)

**Interfaces:**
- Produces: compose `bot.develop.watch` entries: `sync+restart` → `./src` → `/app/src`; `rebuild` → `./pyproject.toml`; `rebuild` → `./poetry.lock`.

- [ ] **Step 1: Add the `develop.watch` block** to the `bot` service:

```yaml
    develop:
      watch:
        - action: sync+restart
          path: ./src
          target: /app/src
        - action: rebuild
          path: ./pyproject.toml
        - action: rebuild
          path: ./poetry.lock
```

- [ ] **Step 2: Verify compose validity**

Run: `docker compose config --quiet`
Expected: exit 0, no output.

### Task 2: Document the dev loop

**Files:**
- Modify: `AGENTS.md` (section 1 commands, section 6 Docker)

- [ ] **Step 1: Section 1** — add `docker compose watch` as the dev loop command (runs the bot and applies `src/` edits with an automatic restart), noting `.env` edits need `docker compose up -d --force-recreate bot`.
- [ ] **Step 2: Section 6** — note the watch rules (`sync+restart` for `src`, `rebuild` for `pyproject.toml`/`poetry.lock`) and that plain `up` is unaffected.
- [ ] **Step 3: Verify** — re-read both sections; commands and caveats must match the compose file.

### Task 3: Final checks

- [ ] **Step 1:** `docker compose config --quiet` — exit 0.
- [ ] **Step 2:** `pytest` — all tests still pass (bot behavior untouched).
- [ ] **Step 3:** Pre-commit on changed/untracked files: `pre-commit run --files docker-compose.yml AGENTS.md docs/superpowers/specs/2026-11-15-docker-compose-watch-design.md docs/superpowers/plans/2026-11-15-docker-compose-watch.md`.

Note: `docker compose watch` itself is not smoke-tested (needs a real `BOT_TOKEN` and Telegram access); config validation is the check.
