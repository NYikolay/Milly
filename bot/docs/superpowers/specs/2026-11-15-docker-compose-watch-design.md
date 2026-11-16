# Dev loop: `docker compose watch`

## Intent

Now every code change requires `docker compose up --build`, because the
Dockerfile copies `src/` into the image. The goal is to keep the bot running
in Docker while applying edits without rebuilding the image.

## Goals

- Edit files under `src/` and have the bot restart with the new code
  automatically, with no manual rebuild.
- Change `pyproject.toml` / `poetry.lock` and have the image rebuilt and the
  container recreated automatically.
- Keep the production image and compose setup unchanged in behavior.

## Non-goals

- Hot reload inside the Python process (watchfiles/uvicorn-style reload):
  a full process restart is enough and closer to production.
- Changing the runtime image, entrypoint, or dependencies.
- Watching `.env`: env changes still require `--force-recreate`.

## Approaches considered

- **A. Run the bot locally** (`.venv/bin/python -m src` + Redis in Docker):
  fastest feedback, but leaves Docker for day-to-day runs.
- **B. `docker compose watch`** (chosen): add `develop.watch` to the `bot`
  service; `sync+restart` for `./src`, `rebuild` for `pyproject.toml` and
  `poetry.lock`. Compose v5.6.0 is installed, so this is supported. Watch is
  only active when the user runs `docker compose watch`, so the normal
  `up`/production path is untouched.
- **C. Bind-mount `src` via override file**: minimal, but the override is
  always active and hides stale-image issues.

## Design

`docker-compose.yml`, `bot` service:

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

Dev command becomes `docker compose watch` (optionally
`docker compose watch bot`), replacing `docker compose up --build`.

`AGENTS.md` is updated: section 1 gets the watch command, section 6 notes the
watch rules and the `.env` caveat.

Watch deletes/renames are executed inside the container as its user, so the
runtime stage copies `src` with `--chown=bot:bot`. This changes file ownership
only; command, entrypoint, and dependencies stay the same.

## Left to the builder

- Verify with `docker compose config --quiet`.
- Smoke-test `docker compose watch` with a trivial edit if a `.env` with a
  real token is available; otherwise note that it was not smoke-tested.
