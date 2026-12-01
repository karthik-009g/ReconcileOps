# Gemini Live Activation & Validation Guide

> **Governance Boundary (`T25`, `T27`, `T36` Remain `BLOCKED`)**:
> Live LLM inference is **disabled by default** (`LIVE_ENABLED=false`, `LLM_MODE=disabled`, empty API keys in `.env.example`). **An API key alone never authorizes inference.**
> Tasks `T25`, `T27`, and `T36` must remain `BLOCKED` in `TASK_LEDGER.csv` until:
> 1. The owner provides an authorized Gemini API key and budget,
> 2. Exact model IDs and per-token pricing are verified and recorded (`bounds_verified=true`),
> 3. An active `REVIEWER`-authorized `campaign_budgets` row exists in PostgreSQL, and
> 4. Actual authorized live runs and independent verifications complete and are archived under `docs/receipts/`.
>
> **Consolidation Cross-Check**: Before running live commands after merging parallel worktrees (`feat/r1-live-provider`, `feat/r2-eval-bench`, `feat/r3-deploy-activation`) into `engineering/controlled-resolution`, cross-check the exact environment variable names in `backend/app/core/config.py` / `backend/app/agent/pricing.py` and the live CLI flags in `scripts/run_benchmark.py`.

---

## 1. Prerequisites & Worker-Only `.env` Configuration

Never place `GEMINI_API_KEY` in `.env.example`, Git-tracked files, `frontend` environment/build args, or logs.

In your local, untracked `.env` file (with `core.autocrlf=false` checkout):

```dotenv
# Keep offline-safe defaults everywhere else; enable only for an authorized live run
LIVE_ENABLED=true
LLM_MODE=enabled
LLM_PROVIDER=gemini

# Worker-only credential (docker-compose.app.yml injects into worker ONLY)
GEMINI_API_KEY=<OWNER_PROVIDED_GEMINI_API_KEY>

# Non-deprecated, tool-capable model ID verified at activation time (leave open until activation)
GEMINI_MODEL=<VERIFIED_GEMINI_MODEL_ID>
GEMINI_MODEL_ALLOWLIST=<VERIFIED_GEMINI_MODEL_ID>

# Editable verified pricing assumptions file (must set bounds_verified=true)
PRICE_ASSUMPTIONS_PATH=<PATH_TO_VERIFIED_PRICING_JSON>

# Non-3000 host loopback UI port (keeps :3000 job_automation_frontend untouched)
FRONTEND_PORT=3100
FRONTEND_ORIGIN=http://127.0.0.1:3100
```

Rebuild/recreate `api` and `worker` and verify `frontend` and `api` containers do **not** receive `GEMINI_API_KEY`:
```bash
docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build --wait
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T frontend env | grep -E 'GEMINI_API_KEY|GROQ_API_KEY' || echo "FRONTEND_ISOLATED_OK"
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T api env | grep -E 'GEMINI_API_KEY|GROQ_API_KEY' || echo "API_ISOLATED_OK"
```

---

## 2. Model Allowlist & Pricing Verification (`bounds_verified=true`)

Before authorizing a campaign:
1. Confirm in Google Gemini API documentation that `<VERIFIED_GEMINI_MODEL_ID>` is non-deprecated and supports structured JSON output and function/tool calling.
2. Record verified per-million-token USD prices (`input_per_million_usd`, `output_per_million_usd`) and `context_tokens`.
3. **Hard constraint (`backend/app/services/campaign_budget.py:61`)**:
   - `caps_json` **must** contain `"synthetic_only": true`.
   - `price_assumptions_json` **must** contain `"bounds_verified": true`.
   - `price_assumptions_json.context_tokens` **must be `<= 1000000`** (`1_000_000` inclusive; values such as `1048576` raise `INVALID_BUDGET`!).
   - `input_per_million_usd` and `output_per_million_usd` must be non-negative decimal strings (up to 12 decimal places).

---

## 3. Conservative Token & Budget Math

Per-job caps enforced by `backend/app/services/job_service.py` and `campaign_budget.py`:
- `FIXED_LIVE`: `models = 1` (second model reservation on the same job is blocked with `BUDGET_EXHAUSTED`), `tools = 0`, `input_tokens <= 24,000`, `output_tokens <= 6,000`, `<= 10s` per HTTP request, `retries = 0`.
- `AGENT_LIVE`: `models <= 6`, `tools <= 12`, `input_tokens <= 24,000`, `output_tokens <= 6,000`, `90s` processing cap, `120s` queue expiry, `30s` lease, max `2` attempts, `<= 10s` per HTTP request, `retries = 0`.

### Held-Out Benchmark (`T36`: 12 Scenarios × 1 Trial) Worst-Case Ceiling

| Arm | Max Model Requests | Max Reserved Input Tokens | Max Reserved Output Tokens |
|---|---|---|---|
| `RULES` (Arm A) | `0` | `0` | `0` |
| `FIXED_LIVE` (Arm B, 12 cases) | `12` | `288,000` | `72,000` |
| `AGENT_LIVE` (Arm C, 12 cases) | `72` | `288,000` | `72,000` |
| **Combined B + C Ceiling** | **`84`** | **`576,000`** | **`144,000`** |
| **Recommended Campaign Cap (with smoke + T25 + T27 buffer)** | **`120`** | **`1,000,000`** | **`250,000`** |

Reservation USD formula (`campaign_budget.py:64-65`):
```text
USD_cap >= (cap_input_tokens / 1,000,000) * P_in + (cap_output_tokens / 1,000,000) * P_out
```
Because reservations deduct worst-case per-call bounds up front (and timed-out/failed calls are not refunded), set `caps_json.usd` above the worst-case token ceiling computed with your verified Gemini rates `P_in` and `P_out`.

---

## 4. Authorizing a `REVIEWER` Campaign Row in PostgreSQL

Only an active `REVIEWER` user belonging to the target merchant can authorize a `campaign_budgets` row (`backend/app/db/models.py:401-418`, `0006_controlled_resolution.py:15-32`, `campaign_budget.py:32-90`).

### 4.1 Synthetic Demo DB (`reconcileops_demo`, merchant `M-001`) for Smoke / `T25` / `T27`

```sql
INSERT INTO campaign_budgets (
  merchant_id,
  authorized_by,
  provider,
  model,
  caps_json,
  price_assumptions_json,
  reserved_json,
  observed_json,
  expires_at,
  status
)
SELECT
  m.id,
  u.id,
  'gemini',
  '<VERIFIED_GEMINI_MODEL_ID>',
  '{"models": 120, "input_tokens": 1000000, "output_tokens": 250000, "usd": "<COMPUTED_USD_CAP>", "synthetic_only": true}'::jsonb,
  '{"bounds_verified": true, "context_tokens": 1000000, "input_per_million_usd": "<VERIFIED_INPUT_USD_PER_1M>", "output_per_million_usd": "<VERIFIED_OUTPUT_USD_PER_1M>"}'::jsonb,
  '{"models": 0, "input_tokens": 0, "output_tokens": 0, "usd": "0"}'::jsonb,
  '{}'::jsonb,
  now() + interval '24 hours',
  'ACTIVE'
FROM merchants m
JOIN users u ON u.merchant_id = m.id
WHERE m.code = 'M-001'
  AND u.role = 'REVIEWER'
  AND u.active = true
LIMIT 1
RETURNING id, merchant_id, authorized_by, provider, model, expires_at, status;
```

> **Test Benchmark Note (`T36`)**: `scripts/run_benchmark.py` runs in `APP_ENV=test` against a disposable `reconcileops_test` database and creates isolated `BENCH-*` merchants per scenario. Check post-M2 `scripts/run_benchmark.py` for how `--campaign-id <authorized-id>` resolves or seeds the authorized `REVIEWER` campaign row on `reconcileops_test`.

---

## 5. Exact Smoke-Test & Remaining Live Validation Commands

### 5.1 Pre-Flight Negative Control (`LIVE_ENABLED=false`)
Before enabling `LIVE_ENABLED=true`, verify that submitting a `FIXED_LIVE` or `AGENT_LIVE` investigation returns `503 LIVE_DISABLED` and zero external requests occur.

### 5.2 Single-Case Live Smoke Test (`FIXED_LIVE`)
1. Open `http://127.0.0.1:3100`, sign in as `ANALYST`, import synthetic `F02`, run `CURRENT`, open case `PO-1001`, select `FIXED_LIVE`, and click **Start investigation** (or call `POST /api/proxy/cases/{case_id}/investigations` with CSRF + `Origin: http://127.0.0.1:3100`).
2. Confirm job reaches `COMPLETED` (or honest `FAILED` / abstention), inspect `investigation_steps` (`MODEL_REQUEST`, `RESULT`), inspect `campaign_budgets.reserved_json` and `observed_json`, and check logs for zero leaked API keys:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.app.yml logs --tail=200 worker api | grep -iE 'AIza|GEMINI_API_KEY' && echo "KEY_LEAK_FOUND" || echo "LOG_CLEAN"
   ```

### 5.3 `T25` Live Validation (Adapter + `FIXED_LIVE` Single-Call Proof)
Run the M1 live provider and `FIXED_LIVE` verification tests/receipt capture against the authorized Gemini environment (confirming `retries=0`, `<=10s` timeout, schema validation, malformed/error controls, and 1-call `FIXED_LIVE` limit), and record the genuine receipt under `docs/receipts/T25/<attempt-id>.json`.

### 5.4 `T27` Live Validation (Paired Evidence Discovery & Perturbation Proof)
Run the M1 live paired evidence-discovery and perturbation verification (`AGENT_LIVE` eligible supported case vs. perturbed abstention case vs. `RULES`, verifying `EvidenceAccessManifest`, independent verifier, and zero source mutations), and record the genuine receipt under `docs/receipts/T27/<attempt-id>.json`.

### 5.5 `T36` Live Validation (3-Arm A/B/C Held-Out Benchmark)
On a disposable `APP_ENV=test` PostgreSQL database (never `reconcileops_demo`):
```bash
cd backend
uv run --locked python ../scripts/run_benchmark.py \
  --suite investigation \
  --split heldout \
  --arms rules,fixed_live,agent_live \
  --campaign-id <authorized-id> \
  --out ../artifacts/reports/live
cd ..
python scripts/verify_benchmark.py artifacts/reports/live
```
Requirements for `T36` acceptance:
- Retain all raw `raw.jsonl` rows across all 12 held-out cases × 3 arms (including all errors, timeouts, and abstentions — never drop failed cases or extrapolate).
- Log frozen `HEURISTIC` ranker metadata and independent metric recomputation output.
- Verify no credentials leaked into artifacts or frontend build:
  ```bash
  python scripts/scan_secrets.py --build frontend/.next
  ```
- Archive the genuine receipt under `docs/receipts/T36/<attempt-id>.json` and update `TASK_LEDGER.csv` / `docs/STATUS.md` only after independent verification passes.
