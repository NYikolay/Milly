# Production Log Viewing (Loki + Grafana) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Поднять отдельный compose-проект `milly-observability` (Loki + Alloy + Grafana + socket-proxy) для сбора, хранения 30 дней и фильтрации production-логов `milly-backend`, не меняя поведение приложения.

**Architecture:** Alloy читает stdout контейнеров проекта `milly-backend` через read-only Docker API socket-proxy и отправляет JSON-логи в single-binary Loki с filesystem storage. Grafana с провижненным datasource и дашбордом публикуется только на `127.0.0.1:3000`; HTTPS завершает reverse proxy владельца. Docker json-file получает ротацию, чтобы не забивать диск.

**Tech Stack:** Docker Compose, Grafana Loki 3.6.20, Grafana Alloy v1.21.3, Grafana 13.3.1, tecnativa/docker-socket-proxy 0.3.0, LogQL.

**Spec:** `docs/superpowers/specs/2026-11-12-prod-log-viewing-loki-grafana-design.md`

## Global Constraints

- Развёртывание на production-сервер не входит: только файлы, README и локальная проверка.
- Образы фиксированы: `grafana/loki:3.6.20`, `grafana/alloy:v1.21.3`, `grafana/grafana:13.3.1`, `tecnativa/docker-socket-proxy:0.3.0`.
- Лимиты памяти: `loki` 256m + `GOMEMLIMIT=192MiB`, `grafana` 256m + `GOMEMLIMIT=192MiB`, `alloy` 128m, `docker-socket-proxy` 32m.
- Retention по умолчанию `720h`; переопределяется `LOKI_RETENTION`.
- Grafana: bind `127.0.0.1:3000`, один общий admin из `.env`, anonymous и sign-up выключены.
- Приложение не меняется: никаких правок `src/`, `tests/`, API, имён событий и полей логов.
- Новые runtime/dev-зависимости Python не добавляются.
- Секреты только в `observability/.env`; он не коммитится. `.env.example` содержит только placeholder.
- WAL Alloy требует `--stability.level=experimental`; это единственная experimental-возможность в конфиге.
- Docker socket proxy обязан разрешать `CONTAINERS`, `EVENTS`, `INFO`, `NETWORKS`, `PING`; без `NETWORKS` discovery падает с `403`.
- У Loki нет healthcheck: образ distroless, `wget`/`curl`/shell отсутствуют. `/ready` в single-binary Loki 3.6 отдаёт `503` при работающем ingestion — на него не опираемся.
- Финальные проверки репозитория: `poetry run pytest -q`, `poetry run ruff check .`, `poetry run ruff format --check src tests`, `poetry run mypy src tests`, `graphify update .`.

## Review Focus

- **Нет `GRAFANA_ADMIN_PASSWORD`:** `docker compose config` должен падать, а не поднимать Grafana с дефолтным паролем.
- **Неполные права socket-proxy:** при отсутствии `NETWORKS=1` цепочка молча не собирает логи; интеграционный тест обязан поймать это по реальным streams.
- **Grafana за HTTPS-прокси:** `GF_SERVER_ROOT_URL`/`GF_SERVER_DOMAIN` должны задаваться из env, иначе ссылки и WebSocket Live ломаются; anonymous/sign-up выключены.
- **Retention через env:** `${LOKI_RETENTION}` должен подставляться с `-config.expand-env=true`; невалидное значение не должно запускать Loki.
- **Ротация Docker-логов:** `api`, `worker`, `scheduler`, `migrate` должны получить `max-size: 10m`/`max-file: 3`, при этом `docker compose config` остаётся валидным.

---

### Task 1: Observability compose scaffold and env contract

**Files:**
- Create: `observability/compose.yml`
- Create: `observability/.env.example`
- Verify only: `.gitignore` (существующие правила уже игнорируют `observability/.env`)

**Interfaces:**
- Produces: compose project `milly-observability`; services `docker-socket-proxy`, `loki`, `alloy`, `grafana`; network `observability`; volumes `loki-data`, `grafana-data`, `alloy-data`; env keys `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`, `GRAFANA_ROOT_URL`, `GRAFANA_DOMAIN`, `GRAFANA_BIND`, `LOKI_RETENTION`.

- [ ] **Step 1: Create `observability/.env.example`**

```dotenv
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=change-me-admin-password
GRAFANA_ROOT_URL=https://logs.example.com
GRAFANA_DOMAIN=logs.example.com
GRAFANA_BIND=127.0.0.1
LOKI_RETENTION=720h
```

- [ ] **Step 2: Create `observability/compose.yml`**

Start the file with `name: milly-observability` so the project name (and therefore
network/volume prefixes) is deterministic regardless of the checkout directory.
Common logging anchor:

```yaml
x-logging: &default-logging
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"
```

Services (all on network `observability`, all with `restart: unless-stopped`, `logging: *default-logging`, `security_opt: ["no-new-privileges:true"]` where the image supports it):

| Service | Image | Key settings |
| --- | --- | --- |
| `docker-socket-proxy` | `tecnativa/docker-socket-proxy:0.3.0` | `CONTAINERS=1`, `EVENTS=1`, `INFO=1`, `NETWORKS=1`, `PING=1`; `/var/run/docker.sock:/var/run/docker.sock:ro`; `read_only: true`; `mem_limit: 32m` |
| `loki` | `grafana/loki:3.6.20` | command `["-config.file=/etc/loki/config.yaml", "-config.expand-env=true"]`; env `LOKI_RETENTION=${LOKI_RETENTION:-720h}`, `GOMEMLIMIT=192MiB`; volumes `./loki/config.yaml:/etc/loki/config.yaml:ro`, `loki-data:/loki`; `mem_limit: 256m`; no healthcheck |
| `alloy` | `grafana/alloy:v1.21.3` | command `["run", "--disable-reporting", "--stability.level=experimental", "--server.http.listen-addr=0.0.0.0:12345", "--storage.path=/var/lib/alloy/data", "/etc/alloy/config.alloy"]`; volumes `./alloy/config.alloy:/etc/alloy/config.alloy:ro`, `alloy-data:/var/lib/alloy/data`; `mem_limit: 128m`; `depends_on: [docker-socket-proxy, loki]` with `condition: service_started` |
| `grafana` | `grafana/grafana:13.3.1` | env `GF_SECURITY_ADMIN_USER=${GRAFANA_ADMIN_USER:-admin}`, `GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD:?}`, `GF_USERS_ALLOW_SIGN_UP=false`, `GF_AUTH_ANONYMOUS_ENABLED=false`, `GF_SERVER_ROOT_URL=${GRAFANA_ROOT_URL:-https://logs.example.com}`, `GF_SERVER_DOMAIN=${GRAFANA_DOMAIN:-logs.example.com}`, `GF_SERVER_PROTOCOL=http`, `GF_ANALYTICS_REPORTING_ENABLED=false`, `GF_ANALYTICS_CHECK_FOR_UPDATES=false`, `GF_NEWS_NEWS_FEED_ENABLED=false`, `GOMEMLIMIT=192MiB`; ports `"${GRAFANA_BIND:-127.0.0.1}:3000:3000"`; volumes `./grafana/provisioning:/etc/grafana/provisioning:ro`, `./grafana/dashboards:/etc/grafana/dashboards:ro`, `grafana-data:/var/lib/grafana`; `mem_limit: 256m`; healthcheck `wget -qO- http://127.0.0.1:3000/api/health` (interval 10s, timeout 5s, retries 6, start_period 30s); `depends_on` Loki with `condition: service_started` |

- [ ] **Step 3: Create local untracked env and verify ignore rules**

```bash
cp observability/.env.example observability/.env
git check-ignore -q observability/.env && echo "env ignored"
git check-ignore -q observability/.env.example || echo "example tracked"
```

Expected: `env ignored` and `example tracked` printed.

- [ ] **Step 4: Verify compose parses**

```bash
docker compose --env-file observability/.env.example -f observability/compose.yml config -q
```

Expected: exit 0, no output.

- [ ] **Step 5: Verify fail-fast on missing password**

```bash
docker compose --env-file /dev/null -f observability/compose.yml config -q
```

Expected: non-zero exit with `required variable GRAFANA_ADMIN_PASSWORD is missing a value`.

- [ ] **Step 6: Commit**

```bash
git add observability/compose.yml observability/.env.example
git commit -m "feat: add observability compose scaffold"
```

---

### Task 2: Loki configuration and local readiness

**Files:**
- Create: `observability/loki/config.yaml`

**Interfaces:**
- Consumes: `loki` service from Task 1.
- Produces: Loki HTTP API on `http://loki:3100` inside the compose network; config accepts `${LOKI_RETENTION}`.

- [ ] **Step 1: Create `observability/loki/config.yaml`**

```yaml
auth_enabled: false

server:
  http_listen_port: 3100
  grpc_listen_port: 9096
  log_level: warn

common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2024-04-01
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h

storage_config:
  tsdb_shipper:
    active_index_directory: /loki/tsdb-index
    cache_location: /loki/tsdb-cache

limits_config:
  retention_period: ${LOKI_RETENTION}
  reject_old_samples: true
  reject_old_samples_max_age: 168h
  max_query_series: 5000
  ingestion_rate_mb: 4
  ingestion_burst_size_mb: 8

compactor:
  working_directory: /loki/compactor
  retention_enabled: true
  delete_request_store: filesystem

analytics:
  reporting_enabled: false
```

- [ ] **Step 2: Validate config with the pinned image**

```bash
docker run --rm -e LOKI_RETENTION=720h \
  -v "$PWD/observability/loki/config.yaml:/etc/loki/config.yaml:ro" \
  grafana/loki:3.6.20 \
  -config.file=/etc/loki/config.yaml -config.expand-env=true -verify-config
```

Expected: exit 0.

- [ ] **Step 3: Start Loki and verify its HTTP API**

```bash
docker compose -f observability/compose.yml up -d loki
LOKI_ID=$(docker compose -f observability/compose.yml ps -q loki)
docker run --rm --network "container:$LOKI_ID" --entrypoint wget grafana/grafana:13.3.1 \
  -qO- http://127.0.0.1:3100/loki/api/v1/status/buildinfo
```

Expected: JSON containing `"version":"3.6.20"`. Do not use `/ready`; it returns `503` in this setup by design.

- [ ] **Step 4: Verify push and query**

```bash
LOKI_ID=$(docker compose -f observability/compose.yml ps -q loki)
NOW=$(date +%s)000000000
docker run --rm --network "container:$LOKI_ID" --entrypoint curl grafana/grafana:13.3.1 \
  -s -o /dev/null -w '%{http_code}\n' -X POST -H 'Content-Type: application/json' \
  --data "{\"streams\":[{\"stream\":{\"job\":\"smoke\"},\"values\":[[\"$NOW\",\"hello loki\"]]}]}" \
  http://127.0.0.1:3100/loki/api/v1/push
START=$(( $(date +%s) - 3600 ))000000000
docker run --rm --network "container:$LOKI_ID" --entrypoint curl grafana/grafana:13.3.1 \
  -s "http://127.0.0.1:3100/loki/api/v1/query_range?query=%7Bjob%3D%22smoke%22%7D&limit=10&start=$START" \
  | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['data']['result'][0]['values'][0][1] == 'hello loki'; print('loki ok')"
```

Expected: first command prints `204`, second prints `loki ok`.

- [ ] **Step 5: Commit**

```bash
git add observability/loki/config.yaml
git commit -m "feat: configure Loki with retention and filesystem storage"
```

---

### Task 3: Alloy + socket proxy log pipeline

**Files:**
- Create: `observability/alloy/config.alloy`

**Interfaces:**
- Consumes: `loki` and `docker-socket-proxy` from Task 1; Loki endpoint `http://loki:3100`.
- Produces: streams labeled `compose_project="milly-backend"`, `compose_service`, `container`, `job="docker"` for app services only (`api`, `worker`, `scheduler`, `migrate`); WAL under `/var/lib/alloy/data`.

- [ ] **Step 1: Create `observability/alloy/config.alloy`**

```alloy
discovery.docker "containers" {
  host = "tcp://docker-socket-proxy:2375"
}

discovery.relabel "app" {
  targets = discovery.docker.containers.targets

  rule {
    source_labels = ["__meta_docker_container_label_com_docker_compose_project"]
    regex         = "milly-backend"
    action        = "keep"
  }

  rule {
    source_labels = ["__meta_docker_container_label_com_docker_compose_service"]
    regex         = "api|worker|scheduler|migrate"
    action        = "keep"
  }

  rule {
    source_labels = ["__meta_docker_container_label_com_docker_compose_project"]
    target_label  = "compose_project"
  }

  rule {
    source_labels = ["__meta_docker_container_label_com_docker_compose_service"]
    target_label  = "compose_service"
  }

  rule {
    source_labels = ["__meta_docker_container_name"]
    regex         = "/(.*)"
    target_label  = "container"
  }
}

loki.source.docker "app" {
  host       = "tcp://docker-socket-proxy:2375"
  targets    = discovery.relabel.app.output
  labels     = { job = "docker" }
  forward_to = [loki.write.local.receiver]
}

loki.write "local" {
  endpoint {
    url = "http://loki:3100/loki/api/v1/push"
  }

  wal {
    enabled = true
  }
}
```

- [ ] **Step 2: Validate with the pinned image**

```bash
docker run --rm -v "$PWD/observability/alloy/config.alloy:/etc/alloy/config.alloy:ro" \
  grafana/alloy:v1.21.3 validate /etc/alloy/config.alloy
```

Expected: exit 0.

- [ ] **Step 3: Start the pipeline components**

```bash
docker compose -f observability/compose.yml up -d docker-socket-proxy loki alloy
docker compose -f observability/compose.yml ps
```

Expected: all three services `running`; Loki may be `health: starting` (no healthcheck is expected).

- [ ] **Step 4: Create a synthetic labeled container and verify delivery**

```bash
docker run -d --name milly-api-smoke \
  --network milly-observability_observability \
  --label com.docker.compose.project=milly-backend \
  --label com.docker.compose.service=api \
  --entrypoint sh grafana/grafana:13.3.1 \
  -c 'while true; do echo "{\"event\":\"http.request.completed\",\"level\":\"info\",\"request_id\":\"req-smoke-1\"}"; sleep 1; done'
sleep 20
LOKI_ID=$(docker compose -f observability/compose.yml ps -q loki)
docker run --rm --network "container:$LOKI_ID" --entrypoint curl grafana/grafana:13.3.1 \
  -s 'http://127.0.0.1:3100/loki/api/v1/query_range?query=%7Bcompose_project%3D%22milly-backend%22%7D&limit=5' \
  | python3 -c "
import json, sys
result = json.load(sys.stdin)['data']['result']
assert result, 'no streams delivered'
stream = result[0]['stream']
assert stream['compose_service'] == 'api', stream
assert stream['container'] == 'milly-api-smoke', stream
assert stream['job'] == 'docker', stream
assert any('req-smoke-1' in line for _, line in result[0]['values']), result[0]['values']
print('pipeline ok')
"
```

Expected: `pipeline ok`.

- [ ] **Step 5: Check Alloy errors and remove the synthetic container**

```bash
docker compose -f observability/compose.yml logs --since 5m alloy 2>&1 \
  | python3 -c "import sys; lines=[l for l in sys.stdin if 'level=error' in l]; assert not lines, lines; print('alloy clean')"
docker rm -f milly-api-smoke
```

Expected: `alloy clean`. WAL `marker segment file does not exist` warnings are benign.

- [ ] **Step 6: Commit**

```bash
git add observability/alloy/config.alloy
git commit -m "feat: ship application logs to Loki with Alloy"
```

---

### Task 4: Grafana provisioning and log dashboard

**Files:**
- Create: `observability/grafana/provisioning/datasources/loki.yaml`
- Create: `observability/grafana/provisioning/dashboards/dashboards.yaml`
- Create: `observability/grafana/dashboards/milly-logs.json`

**Interfaces:**
- Consumes: Loki `http://loki:3100`; env from `observability/.env`.
- Produces: datasource uid `loki` (default), dashboard uid `milly-logs`, Grafana on `127.0.0.1:3000`.

- [ ] **Step 1: Create datasource provisioning**

`observability/grafana/provisioning/datasources/loki.yaml`:

```yaml
apiVersion: 1

datasources:
  - name: Loki
    type: loki
    uid: loki
    access: proxy
    url: http://loki:3100
    isDefault: true
    editable: false
    jsonData:
      maxLines: 1000
```

- [ ] **Step 2: Create dashboard provider**

`observability/grafana/provisioning/dashboards/dashboards.yaml`:

```yaml
apiVersion: 1

providers:
  - name: milly
    orgId: 1
    folder: Milly
    type: file
    disableDeletion: false
    updateIntervalSeconds: 30
    allowUiUpdates: false
    options:
      path: /etc/grafana/dashboards
      foldersFromFilesStructure: false
```

- [ ] **Step 3: Create `observability/grafana/dashboards/milly-logs.json`**

Required top-level values: `"uid": "milly-logs"`, `"title": "Milly logs"`, `"tags": ["milly"]`, `"schemaVersion": 39`, `"refresh": "30s"`, `"time": {"from": "now-6h", "to": "now"}`, `"timezone": "utc"`, `"editable": true`. Every panel/target uses datasource `{"type": "loki", "uid": "loki"}`.

Templating:
- `service`: query variable, query `label_values({compose_project="milly-backend"}, compose_service)`, multi, includeAll, `allValue: ".*"`, current `$__all`.
- `search`: textbox, empty default.
- `request_id`: textbox, empty default.

Panels (id, title, type, gridPos `x,y,w,h`, expression):

| id | title | type | gridPos | expr |
| --- | --- | --- | --- | --- |
| 1 | Log volume by level | timeseries | 0,0,12,8 | `sum by (detected_level) (count_over_time({compose_project="milly-backend", compose_service=~"$service"} \|= "$search" [$__auto]))` |
| 2 | Errors and warnings | logs | 12,0,12,8 | `{compose_project="milly-backend", compose_service=~"$service"} \|= "$search" \| json \| level=~"error\|warning"` |
| 3 | 5xx responses | timeseries | 0,8,12,8 | `sum by (status_code) (count_over_time({compose_project="milly-backend", compose_service="api"} \|= "$search" \| json \| event="http.request.completed" \| status_code >= 500 [$__auto]))` |
| 4 | Slow requests (>1s) | logs | 12,8,12,8 | `{compose_project="milly-backend", compose_service="api"} \|= "$search" \| json \| event="http.request.completed" \| duration_ms > 1000` |
| 5 | Request trace | logs | 0,16,24,8 | `{compose_project="milly-backend"} \| json \| request_id="$request_id" \| request_id!=""` |
| 6 | Reminder delivery | logs | 0,24,12,8 | `{compose_project="milly-backend", compose_service="worker"} \|= "$search" \| json \| event=~"task.reminder_delivery_failed\|task.reminder_dispatch_summary"` |
| 7 | Auth events | logs | 12,24,12,8 | `{compose_project="milly-backend"} \|= "$search" \| json \| event=~"auth.login.failed\|admin.login.failed\|auth.refresh_rejected\|admin.logout"` |
| 8 | Failed tasks | logs | 0,32,24,8 | `{compose_project="milly-backend", compose_service=~"worker\|scheduler"} \|= "$search" \| json \| event="task.finished" \| is_err="true"` |

Logs panels: `"options": {"showTime": true, "wrapLogMessage": true, "sortOrder": "Descending"}`. Timeseries panels: `"fieldConfig": {"defaults": {"unit": "short"}, "overrides": []}`.

- [ ] **Step 4: Start Grafana and wait for health**

```bash
docker compose -f observability/compose.yml up -d grafana
for i in $(seq 1 30); do
  status=$(docker inspect --format '{{.State.Health.Status}}' "$(docker compose -f observability/compose.yml ps -q grafana)")
  [ "$status" = "healthy" ] && break
  sleep 2
done
set -a; . observability/.env; set +a
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" http://127.0.0.1:3000/api/health
```

Expected: `{"database":"ok",...}`.

- [ ] **Step 5: Verify datasource and dashboard provisioning**

```bash
set -a; . observability/.env; set +a
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" http://127.0.0.1:3000/api/datasources \
  | python3 -c "import json,sys; ds=json.load(sys.stdin); assert any(d['uid']=='loki' and d['isDefault'] for d in ds), ds; print('datasource ok')"
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" http://127.0.0.1:3000/api/dashboards/uid/milly-logs \
  | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['dashboard']['title']=='Milly logs'; print('dashboard ok')"
```

Expected: `datasource ok` and `dashboard ok`.

- [ ] **Step 6: Commit**

```bash
git add observability/grafana
git commit -m "feat: provision Loki datasource and log dashboard in Grafana"
```

---

### Task 5: Application log rotation and operations documentation

**Files:**
- Modify: `compose.yml` (add logging anchor and attach it to `migrate`, `api`, `worker`, `scheduler`)
- Modify: `README.md` (new section before `## Тесты и проверки`)

**Interfaces:**
- Produces: json-file rotation `max-size=10m`, `max-file=3` for app services; documented run/query/troubleshooting contract.

- [ ] **Step 1: Add the logging anchor to `compose.yml`**

After the `x-app-environment` anchor:

```yaml
x-logging: &default-logging
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"
```

Add `logging: *default-logging` to `migrate`, `api`, `worker`, `scheduler`.

- [ ] **Step 2: Verify compose config and rotation values**

```bash
docker compose config -q
docker compose config --format json \
  | python3 -c "
import json, sys
services = json.load(sys.stdin)['services']
for name in ('api', 'worker', 'scheduler', 'migrate'):
    options = services[name]['logging']['options']
    assert options['max-size'] == '10m', (name, options)
    assert options['max-file'] == '3', (name, options)
print('rotation ok')
"
```

Expected: `rotation ok`.

- [ ] **Step 3: Add the README section**

Insert `## Логи в production (Loki + Grafana)` immediately before `## Тесты и проверки`. Cover, with exact commands:

- Запуск: `cp observability/.env.example observability/.env`, задать пароль/домен, `docker compose -f observability/compose.yml up -d`; проверка `curl -u ... http://127.0.0.1:3000/api/health`.
- HTTPS reverse proxy: проксировать на `127.0.0.1:3000`, передавать `Host` и `X-Forwarded-Proto: https`, поддержать WebSocket `/api/live/ws`; `GRAFANA_ROOT_URL` должен совпадать с внешним URL.
- Что собирается: контейнеры проекта `milly-backend`, labels `compose_project`, `compose_service`, `container`, `job`; high-cardinality поля (`request_id`, `user_id`, `event`) ищутся через `| json`.
- Примеры LogQL: поиск `request_id`, ошибки/warnings, 5xx, медленные запросы, сбои напоминаний, auth.
- Retention и диск: `LOKI_RETENTION`, проверка `docker system df -v` и `/var/lib/docker/volumes/milly-observability_loki-data/_data`, уменьшение retention при нехватке места.
- Ограничения: no backfill; `/ready` 503 — нормально; at-least-once и редкие дубликаты; WAL требует experimental; при отсутствии логов проверить `NETWORKS=1` и права socket-proxy.
- Ротация app-логов применяется после пересоздания контейнеров `docker compose up -d`.

- [ ] **Step 4: Verify documentation references exist**

```bash
python3 -c "
text = open('README.md').read()
for needle in ('## Логи в production (Loki + Grafana)', 'observability/.env', 'LOKI_RETENTION', 'NETWORKS=1', 'GRAFANA_ROOT_URL'):
    assert needle in text, needle
print('readme ok')
"
```

Expected: `readme ok`.

- [ ] **Step 5: Run repository checks**

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```

Expected: all exit 0.

- [ ] **Step 6: Commit**

```bash
git add compose.yml README.md
git commit -m "feat: rotate application logs and document log operations"
```

---

### Task 6: End-to-end verification with the real application stack

**Files:** none (verification only).

**Interfaces:**
- Consumes: all previous tasks; app compose from Task 5; observability stack.

- [ ] **Step 1: Start both stacks with JSON logging enabled**

The local `compose.override.yml` sets `LOG_JSON: "false"`, while production uses
`LOG_JSON: "true"`. The verification query parses JSON, so start the app stack
with a stdin override that re-enables JSON for `api`:

```bash
docker compose -f observability/compose.yml up -d
for i in $(seq 1 30); do
  status=$(docker inspect --format '{{.State.Health.Status}}' "$(docker compose -f observability/compose.yml ps -q grafana)")
  [ "$status" = "healthy" ] && break
  sleep 2
done
docker compose -f compose.yml -f compose.override.yml -f - up -d --build db pgbouncer nats redis migrate api <<'EOF'
services:
  api:
    environment:
      LOG_JSON: "true"
EOF
for i in $(seq 1 90); do
  curl -fsS http://127.0.0.1:8000/health/ready >/dev/null && break
  sleep 2
done
curl -fsS http://127.0.0.1:8000/health/ready
docker exec milly-backend-api-1 printenv LOG_JSON
```

Expected: `/health/ready` returns 200 and `printenv LOG_JSON` prints `true`.

- [ ] **Step 2: Generate a real request and verify it end-to-end in one shell**

Steps 2 and 3 must run in the same shell so `$RID` is preserved. The guard
rejects an empty id, which would otherwise make `request_id=""` match every
line whose JSON parsing failed:

```bash
set -a; . observability/.env; set +a
RID=$(curl -fsS -o /dev/null -D - http://127.0.0.1:8000/health/ready \
  | python3 -c "import sys; print(next(l.split(':',1)[1].strip() for l in sys.stdin if l.lower().startswith('x-request-id:')))")
[ -n "$RID" ] || { echo "empty request id"; exit 1; }
echo "RID=$RID"
QUERY="{compose_project=\"milly-backend\"} | json | request_id=\"$RID\""
ENCODED=$(python3 -c "import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))" "$QUERY")
for attempt in $(seq 1 18); do
  sleep 5
  if curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" \
    "http://127.0.0.1:3000/api/datasources/proxy/uid/loki/loki/api/v1/query_range?query=$ENCODED&limit=10" \
    | python3 -c "
import json, sys
rid = sys.argv[1]
result = json.load(sys.stdin)['data']['result']
assert result, 'request not found in Loki'
lines = [line for stream in result for _, line in stream['values']]
assert any('http.request.completed' in line and rid in line for line in lines), lines
print('end-to-end ok')
" "$RID"; then
    exit 0
  fi
done
echo "request not found after 90s"; exit 1
```

Expected: `end-to-end ok` within 90 seconds. Alloy rediscovery and WAL flush
are asynchronous and can take ~45 seconds after a container is recreated.

- [ ] **Step 4: Stop the local stacks without deleting data**

```bash
docker compose down
docker compose -f observability/compose.yml down
```

Expected: containers removed; volumes preserved.

- [ ] **Step 5: Report results**

Report the commands run, observed outputs, and any deviations. No commit for this task.

---

## Self-Review

- **Spec coverage:** compose scaffold (Task 1), Loki retention/storage (Task 2), Alloy pipeline and labels (Task 3), Grafana datasource/dashboard (Task 4), app rotation + README (Task 5), real end-to-end (Task 6). HTTPS is owner's responsibility, documented in Task 5. No prod deployment, as required.
- **Step scan:** each step has an exact command and expected result; config contents with exact values are included where guessing would break deployment.
- **Type consistency:** service names, volume names, labels, datasource uid `loki`, dashboard uid `milly-logs`, env keys and image versions match across tasks.
- **Review Focus:** missing password (Task 1 Step 5), socket-proxy permissions (Task 3 Step 4), HTTPS/root URL (Task 5 Step 3), retention env (Task 2 Steps 1–2), rotation (Task 5 Steps 1–2).
- **Proportion:** the plan describes configs, not application code; no Python behavior is implemented.
