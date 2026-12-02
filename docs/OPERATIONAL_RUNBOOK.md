# ReconcileOps Operational Runbook

> **Status Warning (`NOT_RELEASED`)**: ReconcileOps is a **synthetic single-merchant INR reconciliation workbench**. Do not introduce real financial data, real PII, or production payment credentials. Live LLM inference is **disabled by default** (`LIVE_ENABLED=false`, `LLM_MODE=disabled`), and live tasks (`T25`, `T27`, `T36`) remain `BLOCKED` until authorized live runs and human reviews complete.

---

## 1. Prerequisites & LF Checkout Discipline

- **Git line-ending rule (mandatory on Windows)**:
  `C:\ReconcileOps` historically used `core.autocrlf=true`, which breaks SHA-256 parity in `scripts/check_blueprint_contract.py` and `docs/receipts/*`. Any clean clone or worktree used for builds, verification, or receipts **must** disable CRLF conversion:
  ```bash
  git clone -c core.autocrlf=false <repo-url> ReconcileOps-lf
  ```
- **Container & runtime versions**:
  - Docker Desktop / Engine with Docker Compose v2+ (`docker compose`)
  - Pinned images in repository: `postgres:16.16`, `python:3.12.16-slim-bookworm`, `node:24.20.0-bookworm-slim`
  - Local full drill (`scripts/local_full_ci.ps1`): requires `Node v24.20.0` and `npm`

---

## 2. Four-Service Compose Architecture & Non-3000 Port (`3100`)

The Compose stack runs `db` (`docker-compose.yml`) plus four application units (`docker-compose.app.yml`):
1. `migrate`: one-shot `alembic upgrade head` (expects latest revision `0008_reset_scope`); exits `0` before `api` starts.
2. `api`: FastAPI service (`uvicorn app.main:app --host 0.0.0.0 --port 8000`, internal network only; no host port published).
3. `worker`: single PostgreSQL polling worker (`python -m app.worker`), `0.5s` idle poll, heartbeat `/tmp/reconcileops-worker-heartbeat`.
4. `frontend`: Next.js 16 server (`node ... next start --hostname 0.0.0.0 --port 3000` inside container), bound on host loopback **port `3100` by default** (`127.0.0.1:${FRONTEND_PORT:-3100}:3000`).

> **Host Port `3000` Isolation**: Host port `3000` is reserved for the unrelated `job_automation_frontend` container. Never stop, remove, or overwrite its volumes or bind ReconcileOps to port `3000` on this host.

### 2.1 Local `.env` Preparation (Never Commit `.env`)

Copy `.env.example` to `.env` (`.gitignore` excludes `.env`, and `scripts/scan_secrets.py` fails on any tracked `.env*` other than `.env.example`):

1. Generate distinct, strong random `32+` byte values for `POSTGRES_PASSWORD`, `JWT_SECRET`, and `CSRF_SECRET` (do not keep `change-this-` or `replace-with-` placeholders; `signing_key()` rejects `<32` bytes or placeholder prefixes with `503 AUTH_UNAVAILABLE`).
2. Align `DATABASE_URL` (`@localhost:5432/reconcileops_demo`) and `COMPOSE_DATABASE_URL` (`@db:5432/reconcileops_demo`) with `POSTGRES_USER` and `POSTGRES_DB`.
3. Keep live inference disabled by default:
   - `LIVE_ENABLED=false`
   - `LLM_MODE=disabled`
   - `GEMINI_API_KEY=` (empty)
   - `GROQ_API_KEY=` (empty)
   - `CAMPAIGN_MAX_REQUESTS=0`, `CAMPAIGN_MAX_INPUT_TOKENS=0`, `CAMPAIGN_MAX_OUTPUT_TOKENS=0`, `CAMPAIGN_MAX_COST_USD=0`
4. Configure non-3000 loopback port:
   - `FRONTEND_PORT=3100`
   - `FRONTEND_ORIGIN=http://127.0.0.1:3100`

### 2.2 Credential Isolation Contract (`docker-compose.app.yml`)

- Shared non-secret backend variables are grouped under `x-backend-env: &backend-env`.
- `GEMINI_API_KEY` and `GROQ_API_KEY` are injected **only** into `worker`.
- `migrate`, `api`, and `frontend` never receive provider API keys, and `frontend` has zero `build.args` and zero backend/database/JWT secrets.
- Verify isolation on a running stack:
  ```bash
  docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T frontend env | grep -E 'GEMINI|GROQ|JWT_SECRET|DATABASE_URL' || echo "ISOLATION_OK"
  docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T api env | grep -E 'GEMINI_API_KEY|GROQ_API_KEY' || echo "API_KEY_ISOLATION_OK"
  ```

### 2.3 Startup & Synthetic Demo Seeding

```bash
docker compose -f docker-compose.yml -f docker-compose.app.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build --wait
```

To seed synthetic merchants (`M-001`, `M-002`) and fixture `F02` in `development`:
```bash
cd backend
# Set distinct >= 12-char passwords in environment before running:
# DEMO_ANALYST_PASSWORD, DEMO_REVIEWER_PASSWORD
uv run --locked python -m scripts.seed_demo --import-demo
```
Save the printed `Installation ID` UUID — it is required by the guarded reset script (`scripts/reset_demo.py`).

Open the UI at `http://127.0.0.1:3100`.

---

## 3. Fail-Closed Startup & Healthchecks

ReconcileOps fails closed across all boundaries:
- **Database scope & driver (`backend/app/core/config.py`, `db/session.py`)**: requires `postgresql+psycopg` with host and DB; `development` allows only `reconcileops_demo`; `test` allows only `reconcileops_test` or `reconcileops_test_<suffix>`.
- **Auth (`backend/app/core/security.py`)**: `JWT_SECRET` `<32` bytes or starting with `replace-`/`change-` fails with `503 AUTH_UNAVAILABLE`.
- **Proxy & origin guard (`frontend/src/lib/proxy-policy.ts`, `frontend/src/app/api/proxy/[...path]/route.ts`)**:
  - `CSRF_SECRET` `<32` chars or missing `BACKEND_INTERNAL_URL` returns `503 PROXY_UNAVAILABLE`.
  - `resolveFrontendOrigin(FRONTEND_ORIGIN, FRONTEND_PORT)` rejects empty strings, wildcards (`*`), non-loopback `http://` hosts, trailing slashes/paths/userinfo, invalid ports, and `FRONTEND_ORIGIN` vs `FRONTEND_PORT` port mismatches with `503 UNSAFE_ORIGIN`.
  - `POST` requests without exact matching `Origin` header and session-bound `X-CSRF-Token` fail with `403 CSRF_REJECTED`.
- **Live admission gate**: when `LIVE_ENABLED=false` (or live settings/keys/model allowlist/pricing/campaign are invalid or missing), live investigation dispatch fails closed (`503 LIVE_DISABLED` or configuration error) without contacting any external provider.

### Verification Commands

```bash
# Container status and health
docker compose -f docker-compose.yml -f docker-compose.app.yml ps

# API liveness and readiness (SELECT 1)
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3).read().decode())"
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3).read().decode())"

# Worker heartbeat (verifies /tmp/reconcileops-worker-heartbeat mtime <= 100s)
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T worker python -m app.worker --healthcheck

# Migration revision check (expected: 0008_reset_scope)
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version;"
```

---

## 4. Redacted Operational Logging & Failure Diagnostics

- **HTTP sanitization (`backend/app/core/errors.py`)**: every response sets `X-Correlation-ID` (`uuid4`) and `Cache-Control: no-store`. `SQLAlchemyError` returns `503 DATABASE_UNAVAILABLE`; unhandled exceptions return `500 INTERNAL_ERROR` without stack traces, SQL, or credentials. SQLAlchemy engines run with `hide_parameters=True`.
- **Structured logging**: worker and API log sanitized events (without raw API keys, Bearer tokens, or raw payload secrets; structured log redaction is extended in `backend/app/core/logging.py`).
- **Inspecting logs & DB state**:
  ```bash
  docker compose -f docker-compose.yml -f docker-compose.app.yml logs --tail=200 api worker frontend db
  ```
  Query job/step/audit state in PostgreSQL using `X-Correlation-ID` or investigation UUID:
  ```sql
  SELECT id, mode, status, attempts, error_code, created_at, updated_at
  FROM investigations
  ORDER BY created_at DESC
  LIMIT 20;

  SELECT step_index, step_type, status, detail_json->>'code' AS code, created_at
  FROM investigation_steps
  WHERE investigation_id = '<INVESTIGATION_UUID>'
  ORDER BY step_index;
  ```

### Failure Diagnostic Triage

| Symptom / Code | Likely Cause | Action |
|---|---|---|
| `503 UNSAFE_ORIGIN` on frontend proxy | `FRONTEND_ORIGIN` is wildcard/non-loopback HTTP/trailing slash or mismatches `FRONTEND_PORT` | Check `FRONTEND_PORT` and `FRONTEND_ORIGIN` (default `3100` / `http://127.0.0.1:3100`) |
| `503 PROXY_UNAVAILABLE` | `CSRF_SECRET` `<32` chars or `BACKEND_INTERNAL_URL` missing | Regenerate `CSRF_SECRET` and verify `http://api:8000` in Compose |
| `403 CSRF_REJECTED` | Missing/mismatched `Origin` header or stale `X-CSRF-Token` | Ensure browser URL matches `FRONTEND_ORIGIN` (`127.0.0.1` vs `localhost` must match exactly) |
| `503 AUTH_UNAVAILABLE` | `JWT_SECRET` `<32` bytes or placeholder prefix | Replace `JWT_SECRET` with a `32+` byte random secret |
| `503 DATABASE_UNAVAILABLE` / `/health/ready` `503` | `db` unhealthy, wrong `COMPOSE_DATABASE_URL`, or DB scope mismatch | Check `db` container health and `POSTGRES_*` / `COMPOSE_DATABASE_URL` |
| `503 LIVE_DISABLED` | `LIVE_ENABLED=false` (expected default) or live config missing | Normal in offline mode; follow `docs/GEMINI_ACTIVATION_GUIDE.md` only when authorized |
| `409` on approve/apply/import | Stale `proposal_digest` / `expected_revision`, or idempotency key payload conflict | Refresh case view; never bypass stale-version checks |
| Job `FAILED` (`DEADLINE`, `LEASE_LOST`, `CAMPAIGN_UNAUTHORIZED`, `BUDGET_EXHAUSTED`, `CONTEXT_LIMIT`, `PROVIDER_*`) | Worker lease expired (`30s` lease / `90s` processing cap / `120s` queue expiry), budget exhausted, or provider failure | Inspect `investigation_steps` and `campaign_budgets`; check `worker --healthcheck` and network/budget state |

---

## 5. PostgreSQL Backup, Recovery & Guarded Synthetic Reset

> **Windows Binary Dump Trap**: Never pipe `pg_dump -Fc` stdout through PowerShell `>` (`Out-File`), which corrupts binary dumps via UTF-16/newline translation. Write the dump inside the container and copy via `docker compose cp`.

### 5.1 Backup

```bash
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T db \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/reconcileops_backup.dump
docker compose -f docker-compose.yml -f docker-compose.app.yml cp \
  db:/tmp/reconcileops_backup.dump ./reconcileops_backup.dump
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T db \
  rm -f /tmp/reconcileops_backup.dump
```

### 5.2 Restore

```bash
# Stop API and worker so no active DB connections or worker writes remain
docker compose -f docker-compose.yml -f docker-compose.app.yml stop api worker

docker compose -f docker-compose.yml -f docker-compose.app.yml cp \
  ./reconcileops_backup.dump db:/tmp/reconcileops_restore.dump
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T db \
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner /tmp/reconcileops_restore.dump
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T db \
  rm -f /tmp/reconcileops_restore.dump

# Confirm schema revision before restarting services
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version;"

docker compose -f docker-compose.yml -f docker-compose.app.yml start api worker
```

Notes:
- **Alembic downgrade guard**: `0006_controlled_resolution.py` refuses `downgrade` if any `event_payout_links` row exists with `basis = 'APPROVED_ACTION'`.
- **Worker crash recovery**: leased jobs (`30s` lease, `90s` processing cap, max `2` attempts) are automatically reclaimed or expired by the worker sweep without manual SQL edits.

### 5.3 Guarded Synthetic Reset (`scripts/reset_demo.py`)

Never routinely run `docker compose down -v`. Use `scripts/reset_demo.py`, which enforces `fixture_ownership` marker verification, `OTHER_DATABASE_SESSIONS` refusal, `UNEXPECTED_SCHEMA` refusal, and `ACTIVE_INVESTIGATIONS` refusal:

```bash
# 1. Take a backup first (§5.1), then stop api and worker so no idle sessions block reset
docker compose -f docker-compose.yml -f docker-compose.app.yml stop api worker

# 2. Dry-run check
cd backend
uv run --locked python ../scripts/reset_demo.py \
  --target reconcileops_demo \
  --confirm reconcileops_demo \
  --installation-id <INSTALLATION_UUID> \
  --check-only

# 3. Execute guarded truncate + re-seed
uv run --locked python ../scripts/reset_demo.py \
  --target reconcileops_demo \
  --confirm reconcileops_demo \
  --installation-id <INSTALLATION_UUID> \
  --execute
uv run --locked python -m scripts.seed_demo --import-demo
cd ..

# 4. Restart services
docker compose -f docker-compose.yml -f docker-compose.app.yml start api worker
```

---

## 6. Security Limitations & Production-Hardening Gaps

This deployment candidate is scoped for **local synthetic workbench evaluation (`NOT_RELEASED`)** and is **not** hardened for public internet or real financial deployment:

1. **No TLS termination / reverse proxy**: Compose exposes plain HTTP on loopback (`127.0.0.1:3100`). Session cookies set `Secure` only when `FRONTEND_ORIGIN` begins with `https://`.
2. **Static `.env` secrets & symmetric HS256 JWT**: no KMS/HashiCorp Vault secret rotation, no asymmetric JWKS, and no MFA or refresh-token revocation store beyond short-lived JWT TTL + logout cookie clearing.
3. **Single-worker polling & minimal observability**: single `0.5s` DB poll worker without horizontal leader election, Prometheus metrics, OpenTelemetry tracing, or external SIEM log shipping.
4. **Loopback DB port**: `docker-compose.yml` publishes `127.0.0.1:5432:5432` by default; layer `docker-compose.local-app.yml` (`ports: !reset []`) when host DB port exposure is undesirable.
5. **Bounded secret scan**: `scripts/scan_secrets.py` inspects `git ls-files` and built web assets (`frontend/.next`), not historical Git commits or container runtime memory.
6. **Synthetic single-merchant INR scope**: no multi-currency FX, real ledger posting, bank-grade compliance controls, or multi-tenant production RBAC provisioning.
