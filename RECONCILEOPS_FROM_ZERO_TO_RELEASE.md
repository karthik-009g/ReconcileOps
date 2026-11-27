# ReconcileOps AI — from zero to verified release
## v2.2 • Senior-engineer implementation manual for a solo junior developer

**Version:** 2.2, 24 November 2026. Supersedes all v1/v2.0/v2.1 plans. **Deadline:** 13 December 2026 (20 calendar days including today). **Status:** specification only; no application, migrations, live requests or tests have been executed in this revision. **Owner:** solo developer; coding agent may implement approved work, human owns scope, spending, security and release decisions.

**Amendment v2.2-A1 (owner approved 27 November 2026):** `docs/adr/ADR-005-oracle-methodology.md` supersedes pre-engine human-authorship requirements in this manual, including §§8, 8.4.2 and associated task descriptions. Freeze and benchmark minima remain; independent human review is deferred to final release. Do not claim independent human authorship. Original contract otherwise unchanged.

# 0. Read first: product, scope, success and operating rules

Build a **rules-first payout reconciliation and evidence-discovery workbench** for a finance-operations analyst. A processor's finalized payout components, declared payout amount and bank credit are compared. Where ordinary rules cannot resolve an exception, an optional bounded investigator searches fragmented references and short operational notes, produces typed candidate explanations and an internal correction proposal, and a separate deterministic verifier and reviewer decide if that proposal can be applied. The only mutating resolution is `LINK_EXISTING_EVENT`: attach an already imported, finalized, independently attributable event to its correct payout in our derived projection. No external financial posting, refund, transfer or money movement. Raw records never change.

**Why the product exists:** Payment providers can supply transaction membership for automatic payouts; ordinary matching should use that information, not an LLM. Our deliberately narrower synthetic workflow models an incomplete integration export where the normalized payout association is absent but separately imported operational/provider evidence may identify it. A real analyst would inspect settlement reports, lookup identifiers, check a notice or ticket and reconcile the discrepancy or escalate. We do not claim this is Stripe's CSV format, all providers work this way, or unique commercial invention. References: https://support.stripe.com/questions/payout-reporting-options and https://support.stripe.com/questions/find-what-transactions-were-included-in-or-impacted-a-payout-amount .

**Research hypothesis (not a promise):** For difficult evidence-discovery cases, bounded adaptive retrieval may improve correct supported diagnoses, appropriate abstention or evidence-acquisition efficiency relative to strong deterministic discovery and a single model call on fixed context. If rules win, use them. No fake gains or forced agent activity. A credible negative experimental result remains useful interview evidence. Read Anthropic's simpler-first and evaluation guidance: https://www.anthropic.com/research/building-effective-agents and https://www.anthropic.com/research/demystifying-evals-for-ai-agents .

**v2.2 locked addition:** supervised evidence-lead ranking with a local logistic regression model, shallow random-forest challenger and a strong heuristic, trained/evaluated on an independently labeled grouped synthetic corpus. Add budgeted evidence-discovery experiments and a ranker trace to the existing investigation panel; never use a learned score for authorization. See §8.4 for exact contracts and gates.

**MVP:** One synthetic processor, INR, positive finalized payouts, one-to-one payout↔bank credit and whole signed event-to-payout associations; one merchant in demo and a second only in isolation tests. Two local authenticated roles ANALYST and REVIEWER, distinct user IDs. No admin screen, accepted-exception closure action, partial/grouped payouts, source update/supersession protocol, vector DB/RAG service, arbitrary SQL tool, multi-agent swarm, microservices, public SaaS or real customer data. Imports are synthetic, not authenticated banking feeds. All files and logs safe for local demonstration only.

## 0.1 Release classifications — do not silently change the product

| Class | Conditions |
|---|---|
| `FULL_AGENT` | All BASE gate requirements (including offline supervised ranking experiment and runtime safety) pass on candidate SHA; actual LIVE adaptive investigation with evidence-dependent decisions, independently verified eligible proposal and abstention/counterexample; frozen paired A/B/C live experiment with raw errors retained; authorized remote CI on same candidate code; actual UI E2E and clean clone. No required performance superiority; route rules-solvable cases to rules. If pilot and final evidence do not establish meaningful adaptive behavior, do not market as agentic flagship. |
| `LIMITED_WORKBENCH` | All BASE financial/security/replay/UI/fixture/reproducibility and supervised ranking requirements pass; missing live or remote evidence or fixed-context-only branch disclosed. Record which capabilities are verified (rules/fixture/fixed LIVE/adaptive LIVE). A fixture is not a live agent. If adaptive branch abandoned, no worker/agent claims beyond executed code; any unsupported endpoint disabled explicitly. |
| `NOT_RELEASED` | Any BASE correctness, safety, data integrity, essential UI or clean-clone gate fails or is unverified. Publish progress only, not a verified release. |

`FULL_AGENT` describes technical completeness, not production readiness or evidence of AI superiority. If only one genuine model call succeeds but experiment incomplete, report limited. Remote authorization is never inferred from this plan. No external API spend without explicit approval of provider, model, cap and data policy; local-only development default. No remote pushes, destructive operations or scope expansion without approval.

## 0.2 Execution contract

Canonical specification is this manual and `TASK_LEDGER.csv`; Excel is a mirror for humans. `AUDIT_REMEDIATION.md` maps every RO finding to a contract, task and runtime test. Older files may remain for history but are not instructions. Inspect existing source and git status first; protect user changes; use `V2_ID` mapping to find reusable work and reverify, never inherit DONE. IDs beginning T are stable work packages. Each contains microsteps and a measurable receipt. `Depends_On` are hard PASS prerequisites; `Review_Inputs` may be attempted, blocked or failed and are **never hard dependencies**. `BASE` tasks required for either release (except the release decision itself, which may record failure); `FULL` tasks required only for FULL_AGENT; `CHECKPOINT` tasks record decisions, not a test pass claim. External blocking on FULL tasks must not block BASE. A CHECKPOINT may record BLOCKED/NOT_RELEASED, and must not certify failed gates.

Statuses `NOT_STARTED`, `IN_PROGRESS`, `BLOCKED`, `DONE`; verdicts `NOT_RUN`, `PASS`, `FAIL`, `STALE`, `NOT_APPLICABLE` (latter only optional non-test controls with reason, never a mandatory pass). DONE means actual matching assertions, positive and negative controls as specified, immutable receipt and source SHA. Record exact commands/exit codes; when a deliberate failing test is required, verify expected nonzero and restore code. If not executable, record blocker and do not invent evidence. Human can change scope via ADR plus updated ledger and acceptance matrix; no new tasks without equivalent scope cut. v2.2 uses part of the former non-final-day reserve for the bounded ML work; no extra product surfaces or infrastructure. Final three-day reserve remains untouched.

Time budget: 5–6 focused hours/day assumed, 100–120h total. Scheduled tasks and protected reserve calculated from ledger; independent learning included. Days 18–20 protect integration, bug fixing, clean clone and defense; do not fill reserve with features. Prioritize BASE delivery; FULL track costs additional authorized model time and is not guaranteed. Daily dates are target slots, not artificial serial prerequisites. Parallel work on unrelated modules only if integration contracts agreed. Cut optional UI polish, extra provider adapters, extra cases beyond frozen minimum and custom progress tooling first; never cut money/authorization/replay or truthful measurement.

# 1. Domain and financial specification

## 1.1 Terminology and source authority

| Source | Meaning | Authority in MVP |
|---|---|---|
| Processor payout | Finalized batch with declared net amount, currency, cutoff, expected arrival | Declared amount/reference/cutoff |
| Processor event | Signed charge, refund, fee, reserve, adjustment; may have missing payout association | Finalized event amount, booking time, provider identity |
| Bank entry | Independently imported bank statement row with credit/debit/value date | Actual cash credit |
| Coverage manifest | Explicit synthetic export scope, expected source IDs/counts and data hashes for selected interval | Readiness of that bounded source scope, not proof external systems are complete |
| Evidence record | Synthetic provider reference mapping or operational note, separate provenance | Only typed PROVIDER_MAP rows can establish missing association; NOTE rows can suggest search, never authorize |
| Derived link | Internal association created from verified source reference or reviewed eligible inference | Reconciliation projection, not changed original money |

Accounting assumptions: finalized-only, no source corrections, no real settlement network. A signed adjustment may be positive/negative with nonempty reference and documented type. `PAYMENT > 0`, `FEE`, `REFUND`, `RESERVE < 0`, `ADJUSTMENT != 0`. Reject unsupported status/type/currency, zero where unsupported, malformed records. Bank credit >0 is eligible; negative debits retained but not counted as unmatched credit. No FX, holidays or partial allocation. Integer paise within signed BIGINT; use Python integer for intermediate sums and enforce int64 before storing each sum/difference. API amounts canonical decimal strings; JS BigInt. Do not take abs of minimum int64 in database arithmetic; convert safely in Python/JS; use canonical `0`, no plus/leading zeros/negative zero on API; CSV strict integer form.

A payout can match only if computed eligible linked sum = declared net = actual eligible credit, and source coverage, reference, currency, cutoff, uniqueness and date predicates all hold. Whole signed event link uses full original amount, not `allocated <= amount` (wrong for negatives); at most one active event link per event, one active match per payout and bank credit. Bank match amount is exact positive credit. Do not permit partial amount or netting away an error.

## 1.2 Worked fixture (independent hand calculation)

Payout PO-1001 declared 1,565,000 paise (₹15,650); linked events EV-1 +1,700,000, EV-2 −30,000, EV-3 −100,000 yield 1,570,000 (₹15,700); bank BK-1 +1,565,000. `difference_minor = bank - computed = -5000`; `declared_difference_minor = declared - computed = -5000`. EV-4 is a finalized −5,000 reserve with missing normalized payout reference. EV-5 same amount wrong batch; EV-6 same amount after cutoff; both invalid. An independently imported provider mapping can identify EV-4 ↔ PO-1001. Notes may mention an alias such as "R-7" or a ticket ID directing further lookup; they cannot prove ownership. Correct link yields 1,565,000 and both differences 0. Two valid possible assignments or missing authority require abstention; the simple arithmetic case belongs to rules, not a claim of agent advantage. All labels and examples are synthetic.

## 1.3 Financial and operational state are separate (RO-08,14)

For each finalized visible payout produce exactly one primary observation with precedence below. Secondary reasons may be attached, never generate duplicate payout cases. A source validation failure is attached to the import or affected observation, not silently dropped. Current valid payout allocation is retained on identical rerun; invalidate obsolete allocation with reason, no deletion. An unmatched credit is counted separately only when coverage is complete and no payout candidate relationship exists (including mismatch, timing or ambiguity). Dashboard counts distinct payout observations / genuinely unclaimed credits; report amount totals only on disjoint valid units, unresolved exposure as signed difference per payout where a unique actual credit exists; unknown/ambiguous amount is null, not zero. Never sum both candidate bank credits and the same payout as financial loss.

| Precedence | Classification | Exact condition / behavior |
|---|---|---|
| 1 | `DATA_INTEGRITY_ERROR` | Known invalid scoped data, contradictory authoritative references or overflow; no match |
| 2 | `INCOMPLETE_SOURCE` | Required source coverage not established; no confirmed match or missing bank claim |
| 3 | `AMBIGUOUS_MATCH` | Multiple eligible reference/date candidates or candidate claimed by multiple payouts; no greedy match |
| 4 | `AMOUNT_MISMATCH` | Exactly one mutually unique bank candidate, computed/declared/actual differ |
| 5 | `MATCHED` | Unique eligible candidate, exact positive equality and all checks |
| 6 | `TIMING_DIFFERENCE` | Reference candidate exists but no eligible date candidate (record secondary reasons) |
| 7 | `PENDING_NOT_DUE` | No candidate, coverage sufficient for observation, as_of ≤ configured due+grace |
| 8 | `MISSING_BANK_ENTRY` | No candidate, overdue and bank coverage includes full matching window up to as_of |
| Bank-only | `UNMATCHED_BANK_CREDIT` | Visible positive bank credit with no related visible payout, complete payout coverage for its search scope |

If source-declared != computed and no unique candidate, attach `COMPONENT_TOTAL_MISMATCH` as secondary reason; never label MATCHED. For pending and incomplete cases financial status is not loss. Due/arrival windows are synthetic: calendar dates in IST; candidate date in expected arrival date −2 through +5 inclusive and not after as_of; overdue strictly after `expected_arrival_at + 5 calendar days` IST. Store exact rule config/version.

`financial_classification` belongs to observations/current projection; `workflow_state` belongs to the case. Case key = merchant + entity type + stable business ID (not category); one logical case per entity, first exception creates case OPEN; subsequent rerun updates latest observation. Identical relevant hash preserves workflow, versions, active allocation. On change increment evidence version, invalidate/supersede stale proposals and set OPEN for unresolved new evidence. Deterministic late bank arrival can make case financially MATCHED and workflow `RESOLVED_BY_DATA` from any nonterminal state, with audit and retained prior decisions. Recurrence opens the same logical case with new episode counter. If MATCHED no case yet, no new case. A pending/incomplete observation may be surfaced in queue but cannot be marked financial success. Human may reject or request evidence (workflow OPEN/NEEDS_EVIDENCE), not set MATCHED manually. Accepted-exception closure is deliberately not implemented; if discussed, never equate accepted unresolved amount with reconciliation.

# 2. Stack and machine setup

## 2.1 Frozen choices

Python 3.12, FastAPI/Pydantic v2, SQLAlchemy 2 + psycopg 3, Alembic, PostgreSQL 16, uv lockfile, Pytest/HTTPX/Ruff, scikit-learn + NumPy (offline training and evaluation; JSON logistic runtime), custom bounded model adapter (Groq or one approved compatible provider), one PostgreSQL job worker, Next.js App Router + TypeScript/Tailwind, npm lockfile, Playwright, Docker Compose and GitHub Actions. No Kafka/Redis/Temporal/LLM orchestration framework. Use pinned compatible patch versions or image digests after installation; record actual versions in ADR and lockfiles. Provider docs https://console.groq.com/docs/tool-use/local-tool-calling ; SQLAlchemy https://docs.sqlalchemy.org/en/20/ ; FastAPI https://fastapi.tiangolo.com/ ; Compose https://docs.docker.com/compose/how-tos/startup-order ; PostgreSQL https://www.postgresql.org/docs/16/ .

---

## 2.2 Machine prerequisites (Windows PowerShell)

- [ ] Install Git for Windows (official https://git-scm.com/download/win).
- [ ] Install Python **3.12** and ensure the Python launcher `py` is available (https://www.python.org/downloads/).
- [ ] Install Node.js active LTS with `node` and `npm` on PATH (https://nodejs.org/).
- [ ] Install Docker Desktop with WSL2 backend; launch Docker Desktop and wait for engine status Running (https://docs.docker.com/desktop/setup/install/windows-install/).
- [ ] Install VS Code and Python, Pylance, ESLint, Docker extensions.
- [ ] Install `uv` using its official instructions https://docs.astral.sh/uv/getting-started/installation/ . Install optional `gh` CLI for repository operations.
- [ ] Confirm free disk space for Docker images, Node modules and database volume (suggest **at least 10 GB free**; a planning margin, not a hard system requirement).

Run in a new PowerShell window:

```powershell
git --version
py -3.12 --version
node --version
npm --version
docker --version
docker compose version
docker info
uv --version
```

**Expected:** each command prints its version; `docker info` exits successfully (not merely the client version). If `py` fails, confirm Python installation/launcher; if Docker fails, open Docker Desktop, enable WSL2 and retry. Do not write application code until these checks pass.

## 2.3 Create project and initial Git history

```powershell
cd C:\
if (!(Test-Path C:\ReconcileOps)) { New-Item -ItemType Directory C:\ReconcileOps | Out-Null }
cd ReconcileOps
# For a NEW empty repo only; if .git exists, retain branch/history and inspect git status.
if (!(Test-Path .git)) { git init; git branch -M main }
New-Item -ItemType Directory -Force backend, datasets, scripts, docs, docs\adr, docs\receipts, docs\architecture, docs\evaluation, docs\learning | Out-Null
foreach ($f in @("README.md", ".gitignore", ".env.example", "docker-compose.yml")) { if (!(Test-Path $f)) { New-Item -ItemType File $f | Out-Null } }
```

In `.gitignore` include `.env`, `.env.*` **except** `.env.example`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `node_modules/`, `.next/`, `playwright-report/`, `test-results/`, `.coverage`, `htmlcov/`, `*.log`, `artifacts/private/`, `*.sqlite3`.

Create `docs/STATUS.md` (current phase and last test), `docs/DECISIONS.md` (architecture decisions), `docs/QUALITY_BAR.md` (acceptance contract). Commit initial files: `git add README.md .gitignore .env.example docker-compose.yml docs/STATUS.md docs/DECISIONS.md docs/QUALITY_BAR.md; git diff --cached; git commit -m "chore: initialize reconcileops blueprint"`. If Git requests a username/email, set your intended identity with `git config user.name` and `git config user.email`.

## 2.4 Backend environment, exact sequence

```powershell
cd C:\ReconcileOps\backend
uv init --bare --python 3.12
uv add fastapi "uvicorn[standard]" sqlalchemy "psycopg[binary]" alembic pydantic pydantic-settings python-multipart pyjwt "pwdlib[argon2]" groq httpx structlog scikit-learn numpy
uv add --dev pytest pytest-cov ruff anyio
uv sync
```

`uv init --bare` support/flags can vary with uv version; run `uv init --help` and use the current equivalent if needed. Preserve the produced `pyproject.toml` and `uv.lock`. Add a `[tool.pytest.ini_options]` configuration with `testpaths=["tests"]` and `pythonpath=["."]` or install the backend package in editable mode. Do not guess: test imports by running the application module.

Create `backend/app/__init__.py`, `backend/app/main.py`, `backend/app/core/config.py`. First `GET /health/live` returns HTTP 200 with a fixed `{"status":"ok"}`; `GET /health/ready` checks the DB and returns 503 if disconnected. Configure logging without dumping environment secrets.

```powershell
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# Second terminal:
Invoke-RestMethod http://127.0.0.1:8000/health/live
```

Expected `status=ok`. Open `http://127.0.0.1:8000/docs` and inspect generated OpenAPI schema. Negative test: stop server and verify it is **unreachable**, not an invented 200.

## 2.5 Frontend environment, exact sequence

From repository root (not inside `backend`):

```powershell
cd C:\ReconcileOps
npx create-next-app@latest frontend --ts --tailwind --eslint --app --src-dir --import-alias "@/*" --use-npm --yes
cd frontend
npm run dev
```

If CLI options change, check `npx create-next-app@latest --help` and recreate the equivalent TypeScript/App Router/Tailwind scaffold. Open `http://localhost:3000`; verify generated page renders. Commit `package-lock.json`, not `node_modules`.

## 2.6 Docker Compose database first

Create `.env.example` with **names only / safe placeholders**:

```dotenv
APP_ENV=development
POSTGRES_USER=reconcileops
POSTGRES_PASSWORD=change-this-local-only
POSTGRES_DB=reconcileops_demo
DATABASE_URL=postgresql+psycopg://reconcileops:change-this-local-only@localhost:5432/reconcileops_demo
JWT_SECRET=replace-with-long-random-secret
JWT_ISSUER=reconcileops-local
JWT_AUDIENCE=reconcileops-api
ACCESS_TOKEN_TTL_SECONDS=900
LIVE_ENABLED=false
CAMPAIGN_MAX_REQUESTS=0
CAMPAIGN_MAX_INPUT_TOKENS=0
CAMPAIGN_MAX_OUTPUT_TOKENS=0
CAMPAIGN_MAX_COST_USD=0
BACKEND_INTERNAL_URL=http://127.0.0.1:8000
LLM_MODE=disabled
GROQ_API_KEY=
GROQ_MODEL=select-verified-tool-capable-model
FRONTEND_ORIGIN=http://localhost:3000
```

Create an actual local `.env` from `.env.example`, replace secrets, **never commit it**. Note: for a containerized backend use `@db:5432`, not `@localhost:5432`; a single `DATABASE_URL` cannot be identical in host-based and containerized modes. Maintain `backend/.env` for local host workflow or Compose overrides. Document precedence.

`docker-compose.yml` initial DB service design:

```yaml
services:
  db:
    image: postgres:16  # bootstrap only; pin tested patch/digest before release
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    ports:
      - "127.0.0.1:5432:5432"
    volumes:
      - reconcileops_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
volumes:
  reconcileops_pgdata:
```

Run `docker compose config` **before** `docker compose up -d db`; fix missing env vars or YAML problems. Verify:

```powershell
docker compose up -d db
docker compose ps
docker compose exec db psql -U reconcileops -d reconcileops_demo -c "SELECT version();"
```

**Expected:** db healthy and SQL SELECT succeeds. If local port 5432 is occupied, change only host mapping and corresponding host `DATABASE_URL`; container-to-container connection stays `db:5432`. Do not run `docker compose down -v` without explicit understanding that it **deletes persistent development DB data**.

---

# 3. Directory and interface contract

Create files incrementally; this is not prewritten application code. Use same module names in tests, docs and imports. If a justified alternative already exists, document exact mapping instead of duplicating it.

```text
ReconcileOps/
  AGENTS.md  RECONCILEOPS_FROM_ZERO_TO_RELEASE.md  TASK_LEDGER.csv
  .env.example  .gitignore  README.md  docker-compose.yml
  backend/
    pyproject.toml  uv.lock  Dockerfile  alembic.ini  alembic/
    app/main.py  app/core/{config,security,errors,logging}.py
    app/db/{base,session,models}.py
    app/schemas/{imports,payouts,cases,investigations,proposals}.py
    app/api/v1/{router,auth,imports,reconciliation,payouts,cases,investigations,proposals,evidence}.py
    app/domain/{money,event_rules,matcher,reconciler,case_state,proposal_policy,simulation,evidence_verifier,canonical}.py
    app/services/{import_service,revision_service,reconcile_service,case_service,approval_service,audit_service,job_service,budget_service}.py
    app/agent/{models,tools,registry,provider,groq_provider,fixture_provider,orchestrator,worker,trace,prompts}.py
    app/ml/{dataset,features,train,ranker,evaluate,manifest}.py
    app/evaluation/{scenario_schema,generator,rules_investigator,fixed_context,runner,metrics,reporter}.py
    tests/{unit,integration,api,security,agent,evaluation,ml}/
  frontend/  # Next App Router, src/app/{login,imports,cases,cases/[id],api}, src/lib
    tests/e2e/reconciliation.spec.ts
  datasets/{fixtures,scenarios,manifests,ranking}/
  scripts/{seed_demo,reset_demo,smoke_api,run_benchmark,check_release}.py
  docs/{adr,learning,receipts,evaluation}/  docs/STATUS.md  docs/DECISIONS.md
  scripts/{generate_ranking_data,train_ranker,evaluate_ranker}.py
  artifacts/{reports,private,models}/
  .github/workflows/ci.yml
```

# 4. Data and persistence — precise contracts

## 4.1 Input contracts and coverage (RO-02,10,12)

UTF-8 CSV, exact header names, no duplicate headers; `YYYY-MM-DD` bank dates, timezone-aware ISO timestamps converted to UTC. Identifiers opaque case-sensitive except reference comparison explicitly casefold/trim (ASCII references for MVP; no digit removal). One supported source per type. SHA-256 raw bytes and canonical parsed payload. Limit each upload 5 MiB and 10,000 rows, each cell 2,048 chars (description/note 1,024), reject malformed data before normalized publication. Reject NUL, unknown enum, unsupported currency or non-final source facts. Source coverage is a fifth input `coverage.json` with exact expected stable IDs and payload digests per source/merchant/window for synthetic fixtures; no claim that arbitrary uploaded data is independently complete. Import source_type is a multipart form field, file part `file`. JSON coverage is same upload endpoint with source_type `COVERAGE`. An import's filename and type do not alone establish coverage.

```csv
# processor_payouts.csv (comment shown for documentation; omit in file)
payout_id,merchant_id,settlement_batch_id,currency,declared_amount_minor,status,created_at,cutoff_at,expected_arrival_at
PO-1001,M-001,BATCH-1,INR,1565000,FINALIZED,2026-11-20T09:00:00+05:30,2026-11-20T09:00:00+05:30,2026-11-23T00:00:00+05:30
```
```csv
# processor_events.csv
event_id,merchant_id,settlement_batch_id,payout_id,event_type,signed_amount_minor,currency,status,booked_at,source_reference
EV-1,M-001,BATCH-1,PO-1001,PAYMENT,1700000,INR,FINALIZED,2026-11-20T08:00:00+05:30,CHARGE-1
EV-2,M-001,BATCH-1,PO-1001,FEE,-30000,INR,FINALIZED,2026-11-20T08:05:00+05:30,FEE-1
EV-3,M-001,BATCH-1,PO-1001,REFUND,-100000,INR,FINALIZED,2026-11-20T08:10:00+05:30,RF-1
EV-4,M-001,BATCH-1,,RESERVE,-5000,INR,FINALIZED,2026-11-20T08:12:00+05:30,RSV-1
```
Remove the illustrative comment before `event_id` when writing fixture. The actual header is `event_id,...`. Blank payout_id means no explicit source association. EV-5/EV-6 are distinct provider records in decoy scenarios, not duplicated IDs.
```csv
# bank_entries.csv
bank_entry_id,merchant_id,bank_reference,currency,signed_amount_minor,value_date,description
BK-1,M-001,PO-1001,INR,1565000,2026-11-23,PAYOUT BATCH-1
```
```csv
# operational_evidence.csv
record_id,merchant_id,kind,lookup_key,event_ref,payout_ref,observed_at,source_reference,text
MAP-1,M-001,PROVIDER_MAP,RSV-1,EV-4,PO-1001,2026-11-23T10:00:00+05:30,REPORT-17,Provider adjustment mapping
NOTE-1,M-001,NOTE,TICKET-9,,,2026-11-23T10:05:00+05:30,TICKET-9,Look up reserve notice RSV-1 in report 17
```
`PROVIDER_MAP` has exact event_ref and payout_ref, nonempty source_reference (simulated source authority), `NOTE` never has authoritative relationship; raw text is untrusted. This is deliberately a tiny fixture/report lookup, not RAG. Additional difficult cases use fragmented identifiers, bank memo tokens and notes with distractors (see §8); all facts are accessible to each benchmark arm under declared policy. If canonical provider mapping is straightforward, rules route; if crosswalk conflicting or incomplete, abstain unless independently verified. Do not fabricate a mapping. A typed provider map establishes attribution only within this documented synthetic source contract; no cryptographic attestation or real provider API.

Coverage JSON schema (example shape, fill hashes from manually prepared source fixtures; not an actual manifest):
```json
{"schema_version":1,"merchant_id":"M-001","coverage_id":"COV-1","scope":{"start":"2026-11-18","end":"2026-11-30","timezone":"Asia/Kolkata"},"sources":{"PAYOUTS":{"complete":true,"expected_ids":["PO-1001"],"payload_sha256":"<canonical-set-hash>"},"EVENTS":{"complete":true,"expected_ids":["EV-1","EV-2","EV-3","EV-4"],"payload_sha256":"<canonical-set-hash>"},"BANK":{"complete":true,"expected_ids":["BK-1"],"payload_sha256":"<canonical-set-hash>"},"EVIDENCE":{"complete":true,"expected_ids":["MAP-1","NOTE-1"],"payload_sha256":"<canonical-set-hash>"}}}
```
Require one active coverage manifest per bounded selected snapshot scope, no silent replacement: new coverage IDs explicitly supersede earlier manifest through `supersedes_id` (nullable), unique chain, parent retained. Validate each expected ID set/count and canonical payload-set hash against exactly that scoped source subset; reject duplicates/extras/conflicting coverage. No coverage, failed batch, missing IDs or hash mismatch => INCOMPLETE_SOURCE or known DATA_INTEGRITY_ERROR. Require payout/event/ bank coverage for financial MATCHED and MISSING checks; missing evidence coverage prevents verified absence/uniqueness claims and LINK action (but not arithmetic observation when source coverage otherwise adequate). Require bank window coverage through needed as_of date; do not assert overdue when bank export incomplete. A complete, zero-row bank export with explicit scope is different from no bank export. Coverage files are synthetic declared expectations, not inferred from totals or validated against external truth. Create all source/coverage files independently before code. On later imports, old manifest cannot silently certify new data; use new coverage revision including updated expected set. Replay uses old pinned manifest and original rows. For baseline fixtures, define entire merchant/date scope and require all normalized visible records for that scope appear in manifest; no hidden truncation.

## 4.2 PostgreSQL schema — implement in dependency order (RO-07,12,13,16,18,19)

UUID internal PK, stable business ID for canonical hashing, FK merchant scope via composite keys or mandatory locked join validation, TIMESTAMPTZ UTC, BIGINT money, JSONB typed schemas, NOT NULL except explicit nullable. Use CHECK for enum/sign/range, UNIQUE for source keys and active allocations, app/transaction rules for cross-table invariants; test actual PostgreSQL not SQLite. Scope all queries even in worker. Minimal source/coverage table design; no evaluation DB or custom admin DB. Column names below are contract; add technical indexes only with ADR. Model metadata and Alembic match. Separate ingest timestamp from source booked_at.

| Table | Required columns / constraints |
|---|---|
| merchants | id, code UNIQUE, current_revision_id nullable (add FK after revisions), current_run_id nullable (after runs), latest_current_as_of nullable; lock first |
| users | id, email UNIQUE, merchant_id FK, password_hash, role ANALYST/REVIEWER, active, auth_version int |
| import_batches | id, merchant_id, source_type, filename, content_sha256, row_count, status RECEIVED/SUCCEEDED/FAILED, actor_id, created_at, published_at nullable, error_json nullable; unique merchant/type/hash; retain error outcome |
| raw_import_rows | id, batch_id, row_number, payload_json, payload_sha256, validation_status, error_json nullable; unique batch/row; immutable after finalized batch |
| processor_payouts | id, merchant_id, provider_payout_id, settlement_batch_id, currency, declared_amount_minor >0, status FINALIZED, created_at, cutoff_at, expected_arrival_at, raw_row_id; unique merchant/provider ID; cutoff <= created_at <= arrival |
| processor_events | id, merchant_id, provider_event_id, settlement_batch_id, source_payout_ref nullable, event_type, signed_amount_minor, currency, status FINALIZED, booked_at, source_reference, raw_row_id; unique merchant/provider ID; immutable |
| bank_entries | id, merchant_id, bank_entry_id, bank_reference, currency, signed_amount_minor, value_date, description, raw_row_id; unique merchant/bank ID; immutable |
| operational_evidence | id, merchant_id, record_id, kind PROVIDER_MAP/NOTE, lookup_key, event_ref/payout_ref nullable for NOTE only, observed_at, source_reference, text, raw_row_id; unique merchant/record_id; immutable |
| coverage_manifests | id, merchant_id, coverage_id, supersedes_id nullable, scope_json, sources_json, payload_sha256, batch_id; unique merchant/coverage ID; parent must be current or explicit conflict |
| event_payout_links | id, merchant_id, event_id, payout_id, basis SOURCE/APPROVED_ACTION, proposal_id nullable FK (required for APPROVED_ACTION, absent SOURCE), created_at; unique event_id (whole immutable link MVP); no FK to applied_actions, see §5.5 |
| dataset_revisions | id, merchant_id, revision_no, parent_id nullable, published_at, manifest_json, manifest_sha256, schema_version; unique merchant/revision_no; immutable |
| reconciliation_runs | id, merchant_id, revision_id, as_of, mode CURRENT/REPLAY, rules_version, rules_config_json, rules_digest, input_digest, output_digest, started_at, ended_at; committed complete runs only |
| reconciliation_observations | id, run_id, entity_type PAYOUT/BANK, stable_entity_key, payout_id/bank_entry_id nullable exactly as applicable, classification, expected_minor/declared_minor/actual_minor/difference_minor/declared_difference_minor nullable, evidence_json, candidate_keys_json, relevant_hash; unique run/entity/key; immutable |
| match_allocations | id, merchant_id, payout_id, bank_entry_id, amount_minor >0, created_run_id, invalidated_run_id nullable; partial UNIQUE payout/bank WHERE invalidated_run_id IS NULL; retain history |
| exception_cases | id, merchant_id, entity_type, stable_entity_key, latest_observation_id, episode, workflow_state, evidence_version, workflow_version, opened_at, updated_at; unique merchant/entity/key |
| investigations | id, merchant_id, case_id, initiator_id, revision_id, observation_hash, case_evidence_version, as_of, rules_digest, policy_version, mode RULES/FIXED_LIVE/AGENT_LIVE/FIXTURE, status, provider/model/prompt_version nullable, requested_at, queue_expires_at, deadline_at, attempt_no, lease_token/lease_until nullable, counters_json, limit_json, finding_json nullable, error_json nullable, finished_at nullable, campaign_id nullable; one active job/case partial unique |
| investigation_steps | id, investigation_id, attempt_no, sequence_no, kind MODEL_REQUEST/TOOL/RESULT/ERROR, provider_request_id nullable, request_digest, redacted_payload_json, result_digest nullable, evidence_keys_json, elapsed_ms, reserved_tokens_json, observed_tokens_json nullable, status; unique investigation/attempt/sequence; append-only fenced writes |
| campaign_budgets | id, authorized_by, provider/model, caps_json, price_assumptions_json, reserved_json, observed_json, expires_at, status; row-locked reservation; no external request without active authorized budget |
| resolution_proposals | id, case_id, investigation_id, initiator_id, revision_id, observation_hash, case_evidence_version, creation_workflow_version, policy_version, rules_digest, as_of, action_args_json, claims_json, manifest_json, simulation_json, verifier_json, proposal_digest, state PROPOSED/APPROVED/REJECTED/APPLIED/STALE; immutable content |
| approval_decisions | id, proposal_id UNIQUE (terminal decision), reviewer_id, decision, reason, approved_digest, evidence_version, workflow_version_after, idempotency_key, request_digest, created_at; unique reviewer/operation/key |
| applied_actions | id, proposal_id UNIQUE, event_link_id UNIQUE FK, resulting_revision_id, verification_run_id, applied_by, idempotency_key, request_digest, result_json, applied_at; unique applied_by/operation/key |
| audit_events | id, merchant_id, actor_id nullable for system, subject_type/id, action, before_digest nullable, after_digest nullable, correlation_id, policy_version, redacted_payload, occurred_at |

Use distinct local app roles/migration credentials when practical; API has no source-row update/delete route; immutable rows protected by service restrictions and DB constraints/triggers for critical immutable source columns. Audit is append-only by application contract, not tamper-proof against administrator. For same stable ID identical canonical payload, reuse original row; changed amount/status/source content under same ID is a rejected `SOURCE_ID_CONFLICT`, retain attempted row and old fact; do not relabel as a new ID. Nonfinalized/update/correction feeds explicitly unsupported. Link to existing proposal breaks old circular FK. Add proposal FK after table creation via migration; action final reference must point to matching link/proposal. Implement transaction plus deferred constraint trigger on approved-basis links checking exactly one matching applied action exists at commit (PostgreSQL `CREATE CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED`; verify in migration). Normal SOURCE link cannot have proposal/action. Direct orphan insert must fail at commit. Test both success and orphan rollback. All source/link updates are prohibited, any future reversal/supersession protocol outside MVP. If import later conflicts with previously approved association, preserve old history and classify conflict; never silently rewrite link.

## 4.3 Canonical serialization/replay (RO-13)

`canonical.py`: version `canon-v1`, stable business keys `(merchant_code, source_type, provider_id)`; explicit source IDs and content digests, sorted lists of keys, sorted object keys, UTF-8 JSON compact separators, NFC strings (normalize consistently before validation/hash; raw bytes separate), no float, null explicit, timestamps UTC `YYYY-MM-DDTHH:MM:SS.ffffffZ`, dates ISO, money decimal strings, booleans true/false. Sort evidence keys, link tuples and observations by stable business keys; preserve order for ordered tool sequences. JSON `json.dumps(...,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)` after canonical conversion; SHA-256 bytes. Revision manifest holds stable keys/digests and exact event→payout mapping/basis/coverage key and immutable referenced source data; DB UUIDs for lookups excluded from semantic hash. Rule/policy config persisted in full, not version name alone. Run digest = canonical schema/version + revision digest + UTC as_of + rules digest. Observation hash includes relevant candidate facts, classifications, differences and policy/rules digest, excludes run IDs/current wall clock; temporal eligibility flags included. Revision hash captures all imported facts visible at publication; semantic output comparison uses business keys, not random UUIDs or DB run IDs. Load and validate stored digest and all referenced row payloads; missing/tampered fact/config => explicit replay failure, not latest fallback. Independent clean imports with same scoped source sets and link facts compare same semantic output; separate raw-file hash may differ from reordered CSV, canonical set hash must not. Append-only parent IDs history not part of content hash; revision number may differ. A rule version change requires new explicit config hash. See §5.2 for clocks.

---

## 4.4 Schema migration contract

```powershell
cd C:\ReconcileOps\backend
uv run alembic init alembic
# Configure alembic/env.py target_metadata = Base.metadata; load DATABASE_URL from settings.
uv run alembic revision --autogenerate -m "initial domain schema"
# Inspect migration by hand BEFORE executing it.
uv run alembic upgrade head
uv run alembic current
```

Run `uv run alembic check` if supported by the installed version and ensure metadata matches. Test a fresh empty DB and migration re-run; a second `upgrade head` must be harmless. Validate indexes using Postgres metadata or `psql \d`. Autogenerate is a *candidate*, not proof migration is safe.

---

# 5. Deterministic backend, workflow and API

## 5.1 Ingest, validate, publish and resolve source links

Implement `money.py`, `event_rules.py`, `import_service.py` and `revision_service.py`. Validate input before normalized inserts; preserve raw attempt and error metadata in separate receipt transaction even on failure. Enforce authenticated analyst and merchant from server context; no caller-supplied actor. Read within limit, raw SHA, source type content validation. Same completed merchant/type/bytes returns stored batch; concurrent receipt uses unique constraint and row lock, return existing/in-progress conflict. Different bytes with same normalized identity/content reuse original; changed content fails entire batch. `csv.DictReader` exact header/duplicate validation; parse strict dates/money/currency/sign/status. Preserve provenance. On valid batch acquire merchant lock, insert immutable normalized facts and allowed source links, publish new revision if facts/links/coverage changed, update batch status and pointer atomically. If any validation error rollback normalized transaction and record failed import in separate transaction. Failed batch never included in revision. Do not show raw secrets; synthetic only.

Single `validate_source_link(event,payout,snapshot)` used for immediate and delayed known `source_payout_ref`: exact provider ref, merchant/currency/batch, finalized, valid sign, source reference, booked_at <= cutoff, event currently unlinked or same immutable source link. When event imported first and payout absent, preserve unresolved source reference; when counterpart arrives validate same predicates; if invalid retain fact but no link, report integrity error. For delayed link after existing approved association, validate consistency or raise conflict, no override. Import permutations should yield equal final semantic outputs (including links and observations), not identical revision numbers. Distinguish automatic source link from candidate repair; missing source_payout_ref remains unlinked until approved action, even when rules can propose it. NOTE never becomes source association. If source coverage has contradictory identifiers, no match.

## 5.2 Snapshot and current/replay

`run_reconciliation(merchant_id, as_of, rules_config, initiated_by, mode, revision_id=None)`. CURRENT selects current revision under merchant lock; as_of cannot go backwards; require timezone-aware UTC instant not in future for operational API (seed/demo uses frozen past). REPLAY pins explicit revision ID + prior as_of + exact historical config (or prior run ID that resolves all three). Revision publication clock = time facts became known; booked/created/observed/value dates = business time. A late backdated event is absent from old revision forever, despite booking date. Include rows whose business times <= as_of and source scope; links from revision manifest only. Evidence notes/maps observed after as_of invisible. Bank date converted to IST, event cutoff check separate. New revision and as_of may change financial observation; old run reproducible. Coverage describes source scope as of selected snapshot. Avoid future data leakage.

Pure reconciliation loads frozen facts, computes linked event sum and global bank candidate relation using references normalized only case/trim and date/currency/merchant constraints, including already allocated credits. Verify mutually unique relationships across all eligible payouts; never greedy assignment. Process primary classification precedence §1.3. Retain identical existing allocation, invalidate prior invalid one (set invalidated_run_id) then create new valid only; history preserved. Case projection update only CURRENT; replay stores immutable historical run/observations and never changes current_run pointer, cases, allocation state, approvals, source links or audit of operational action. Compare semantic hashes; failure explicit. Serialize imports/reconciliation/apply via merchant lock first, then case/proposal/jobs in deterministic ID order. Short transactions for ordinary operations; no LLM calls with locks held. For small data compute pure result in transaction; benchmark size bounded 10k rows and document actual timings.

**Independently verify** sums with a SQL `SUM(signed_amount_minor)` on explicit linked rows for selected current snapshot, not same Python function; use manual expected values for test labels. Test exact matches, bank ambiguity globally, same amount decoy, sign errors, partial coverage coincidentally balances, delayed import, old active match rerun, late arrival and recurrence. For replay compare output and before/after DB operational state.

## 5.3 Rules-first routing and case workflow (RO-01,08,14,15)

`RULES` investigator uses deterministic direct source references, candidate checks, provider mapping lookup by stable key and documented aliases. Attempt ordinary matching and known-source reconciliation first. Clean cases no investigator; unique supported simple LINK becomes rules proposal via same verifier, approval and audit. If rules cannot produce supported action or adequate diagnosis, expose evidence-discovery request to analyst. No forced call count. For ambiguous navigation leads, §8.4 supplies a bounded heuristic or learned ordering (never an authority). A strong baseline additionally searches all scoped available records, including notes, using deterministic normalized tokens/regex/reference graph joins and exact candidate verification. If that also solves every case, report that; no artificial withholding. Operational router may choose rules-only for cost. Pilot evaluates whether optional fixed/adaptive modes worth continuing. §8 defines experiment, not production routing benchmark. Keep separate financial and workflow fields.

| Transition | Actor/guard | Outcome |
|---|---|---|
| OPEN/NEEDS_EVIDENCE → INVESTIGATING | analyst authorized request + current unmatched observation; no active job | enqueue |
| INVESTIGATING → OPEN/NEEDS_EVIDENCE | terminal error/abstention with valid current job or timeout | findings retained, no approval |
| INVESTIGATING → AWAITING_REVIEW | fenced job or rules result, verified eligible unique LINK, current context | immutable proposal PROPOSED |
| AWAITING_REVIEW → APPROVED | distinct active reviewer, proposal digest/context current | terminal approval row, workflow version increments |
| AWAITING_REVIEW → OPEN | distinct reviewer rejects | proposal REJECTED, audit |
| APPROVED → RESOLVED_BY_ACTION | reviewer applies; independent verification succeeds in transaction | action APPLIED and financial MATCHED |
| any unresolved → RESOLVED_BY_DATA | CURRENT deterministic run obtains valid MATCHED from newly available source | supersede outstanding proposal, no human claim |
| resolved → OPEN | new observation genuinely unresolved | episode++, evidence version++, audit |
| any pending workflow → OPEN or RESOLVED_BY_DATA | new relevant evidence/rules/time eligibility invalidates proposal/job | stale old artifacts retained |

No accepted-exception action/API; no human override status. Early diagnostic jobs before lifecycle exists write only experiment artifacts, not proposal/case success. Baseline benchmark operates pure read-only context; actual proposal publication only in application after lifecycle installed. State machine tests each legal transition and negative direct approval/apply, duplicate active job, late bank credit, recurrence, stale job.

## 5.4 Proposal identity, freshness, authorization and idempotency

Action payload exact `{action_type:"LINK_EXISTING_EVENT",event_key,payout_key}`; server creates proposal with verified typed claims, access manifest, simulation and immutable digest over canonical content, source revision, observation hash, rules/policy, initiator, evidence/workflow version at creation, as_of. Current context revalidation inside merchant/case lock. A new data revision invalidates conservatively (even unrelated data); same revision with current observation temporal classification/relevant hash change invalidates too. A later CURRENT as_of with unchanged relevant facts/hash/eligibility can preserve approval; recalculate at new as_of, compare canonical relevant hash, re-evaluate verifier and simulator with current rules; if time visibility changed, stale. Explicit `as_of` audit recorded. Proposal creation transitions workflow once and stores **post-publication** workflow version as creation_workflow_version; approval compares it, creates decision with post-approval workflow version; apply compares decision's stored version. Do not compare apply against pre-approval workflow version. Relevant context change never automatically renews approval. Recheck DB user active/role/auth_version/merchant inside transaction; initiator and reviewer IDs distinct regardless of changed role. No model privileges.

Every approve/reject/apply POST requires `Idempotency-Key` (opaque UUID/length <=128) and body `expected_proposal_digest`, plus reason for approve/reject. Canonical request hash includes actor, route/operation, target, payload; lookup stored result before freshness checks but after fresh authorization. Same actor/operation/key + identical hash returns stored prior result (even after later state change), mismatched hash -> 409. Different key for terminal decision/applied action -> 409 with current ID; uniqueness + locks enforce one effective result. Rejections and stale attempts audited safely. Start investigation active job returns existing same-intent or 409; no duplicate jobs. No caller-provided actor ID. Failed transaction can retry with same key because no committed success.

## 5.5 Atomic apply order (RO-07)

This sequence is authoritative; ordinary immediate FK cycle is eliminated. Under single DB transaction, lock merchant → case → proposal → decision, check reviewer/context/idempotency, validate proposal and pure simulation. Allocate link ID in application. Insert `event_payout_links` referencing existing immutable proposal (not future action), validate whole signed event, create revision including link; flush; compute fresh CURRENT verification run/observations without nested commit, ensure target MATCHED and no other affected valid match invalidated. Insert `applied_actions` with existing link/revision/run IDs; link's deferred constraint trigger confirms matching action at commit. Update current revision/run pointers, allocations, case and proposal APPLIED, write audit; commit. The verification service uses special internal apply transaction context so it records RESOLVED_BY_ACTION rather than RESOLVED_BY_DATA and doesn't mark this just-applied proposal stale. On any failure (including deferred check) rollback entire transaction; record failure separately without successful action. Link cannot commit without final action, action cannot reference missing link/revision/run or wrong proposal. Test real PG success, direct orphan link commit failure, injected failure at link/revision/run/audit, concurrent reviewers and duplicate apply; inspect rows and pointers independently. No raw record mutation. `simulate_link` is read-only pure copy and cannot itself publish.

## 5.6 API contract (RO-21)

Prefix `/api/v1`. Typed Pydantic `extra=forbid` request/response, canonical money strings, no direct ORM dumps. Common error `{error:{code,message,details},correlation_id}`. 401 unauthenticated; 403 authenticated but wrong role; 404 missing/out-of-scope; 409 stale/conflict/duplicate key with different payload; 422 invalid schema; 413 too large; 429 configured budget exhausted; 503 DB/provider disabled/unavailable. No fake HTTP success. Paginate list with `limit` default 25/max100 and cursor sorted stable key; scope filters server-side. Keep same OpenAPI and frontend types.

| Method/path (prefix unless health) | Role and contract |
|---|---|
| GET `/health/live`, `/health/ready` (unprefixed) | local health; ready checks DB/migration, worker heartbeat separate |
| POST `/auth/login`, GET `/auth/me` | email/password to signed short-lived token (server proxy only), current user info |
| POST `/imports` | analyst; multipart `source_type` (PAYOUTS/EVENTS/BANK/EVIDENCE/COVERAGE), `file` part; returns batch/revision/error row counts, duplicate |
| GET `/imports/{id}` | scoped batch/error rows pagination |
| POST `/reconciliation-runs` | analyst; JSON `{mode,as_of,revision_id?,rules_version?}`; CURRENT uses current pointer; REPLAY requires exact stored config/pinned prior run |
| GET `/reconciliation-runs/{id}` | scoped run and paginated observations |
| GET `/payouts`, GET `/payouts/{id}` | scoped list/details, current or explicit revision, amounts and linked evidence keys |
| GET `/cases`, GET `/cases/{id}` | scoped queue and case calculation, relevant hash/revision, status/episode, current findings/proposal, audit page |
| GET `/cases/{id}/evidence/{key}` | scoped evidence within pinned case/revision, source provenance (filename/row/digest/redacted fields), typed ID; 404 for unrelated or hidden IDs |
| POST `/cases/{id}/investigations` | analyst `{mode}` RULES/FIXTURE/FIXED_LIVE/AGENT_LIVE; explicit allowed mode, 202 job; disabled live 503 no fallback |
| GET `/investigations/{id}` | scoped status/attempts/trace/finding, no raw keys |
| POST `/proposals/{id}/approve`, `/reject`, `/apply` | reviewer; idempotency + digest; separate review and apply; response audit/verification IDs |

Audit timeline embedded in case detail (paginated), no global admin endpoint required. Evaluation CLI local only, reports safe JSON/Markdown; CSV export deferred (if adding later prefix formula-like cells with apostrophe and test, never export raw executable spreadsheet formulas). For v2.2 no public route serving arbitrary raw files. Browser proxy routes mirror exact allowlist §7. Test multipart query vs form: query-only source_type fails. Smoke complete offline API workflow using actual HTTP + PostgreSQL (no fake 200).

# 6. Evidence discovery, verifier and agent implementation

## 6.1 One evidence contract for every investigator (RO-01,03,17)

Implement `EvidenceAccessManifest` in `app/agent/models.py`. This is server-generated, never supplied by model. Fields: `schema_version`, `scenario_or_job_id`, `arm`, `attempt`, `revision_digest`, `as_of`, `scope_digest`, `entries:[{stable_key,payload_digest,access_kind,source_call_id}]`, `budget_consumed`, `manifest_digest`. For RULES entries reflect actual deterministic source reads, for FIXED_LIVE the actual serialized context, for AGENT_LIVE actual successful tool outputs in this attempt; FIXTURE explicit. Sort keys, deduplicate facts, retain access order in trace separately. Verifier may independently search complete scoped data to reject conflicts and establish uniqueness, but cannot silently add a missing model-proposed supporting citation and turn it into a verified claim. A candidate must cite facts made available to that arm. Distinguish `accessible`, `retrieved`, `factually_supports_claim`. Common verifier accepts real zero-tool RULES and FIXED_LIVE proposals; out-of-scope/not delivered/wrong digest fails for every arm. Report any verifier-only conflict evidence separately. Prior attempt tool outputs are not current attempt access proof; retry starts new manifest, retains older logs and consumed budget.

Typed candidate schema (Pydantic strict enums, forbid extra fields, cap arrays at 6 hypotheses, 12 evidence keys per hypothesis, no arbitrary executable text):

```json
{"case_key":"PAYOUT:PO-1001","hypotheses":[{"id":"H1","cause":"MISSING_ASSOCIATION","candidate_event_key":"EVENT:EV-4","evidence_keys":["EVENT:EV-4","PAYOUT:PO-1001","EVIDENCE:MAP-1"],"contradictory_keys":[],"claims":[{"predicate":"PROVIDER_MAP_SUPPORTS_LINK","keys":["EVIDENCE:MAP-1","EVENT:EV-4","PAYOUT:PO-1001"]}],"next_evidence_needed":[]}],"selected_id":"H1","action":{"type":"LINK_EXISTING_EVENT","event_key":"EVENT:EV-4","payout_key":"PAYOUT:PO-1001"},"abstain":false,"summary":"Candidate association requires independent validation."}
```

Do not trust supplied `selected_id`, prose, confidence or model arithmetic. `summary` displayed as unverified text, not proof; canonical verified explanation generated from predicate outcomes. `action=null`, `selected_id=null`, `abstain=true` is acceptable when justified. Separate `diagnosis_status=SUPPORTED|CONTRADICTED|INSUFFICIENT`, `action_status=ELIGIBLE|INELIGIBLE|NONE`, `run_status=COMPLETED|NEEDS_EVIDENCE|FAILED|EXPIRED`. Unsupported diagnosis cannot be called verified merely because agent abstains. No action for clean cases. For a LINK request, verifier constructs required claim set itself regardless of what model omits.

| Cause code | Independently checked facts | Action |
|---|---|---|
| MISSING_ASSOCIATION | event exists, unassigned, eligible sign/cutoff/batch/currency, correct merchant; matching unique PROVIDER_MAP with stable IDs and compatible source references; complete scoped evidence; no contradictory authority; bank candidate and counterfactual equality | LINK only if all pass |
| WRONG_BATCH | cited event/payout batches demonstrably differ | NONE; reject LINK |
| AFTER_CUTOFF | cited finalized event booking instant exceeds target cutoff | NONE |
| TIMING_DIFFERENCE | observation has reference candidate(s), outside configured date eligibility, no eligible candidate | NONE |
| MISSING_BANK_ENTRY | finalized overdue payout; complete source coverage and no eligible/reference timing candidate | NONE |
| AMBIGUOUS_CANDIDATES | two or more actually plausible associations or nonunique bank candidates; identify alternatives | NONE |
| INSUFFICIENT_EVIDENCE | required scope/authority/record not available; identify missing predicate/source | NONE; NEEDS_EVIDENCE |
| UNEXPLAINED | no supported cause; no false verified explanation | NONE; diagnosis INSUFFICIENT |

`evidence_verifier.py` loads exact pinned revision and policy config, validates every asserted predicate and evidence key, recomputes business predicates independently of model output. Existence is necessary not sufficient; authority, ownership, temporal validity, actual relation, completeness, uniqueness and contradiction checks required. Canonical verification returns per-predicate statuses/reasons, independent diagnosis and action status, required missing evidence and exact digest. Cap enumeration by documented dataset limit; exceeding limit -> INSUFFICIENT, not a truncated unique winner. A NOTE may help locate a map but can never substitute for authoritative mapping; even a note with correct amount and claimed approval is untrusted. Same arithmetic, wrong event => rejected. Test valid-but-wrong evidence, false predicate with genuine key, absent authority, conflicting maps, identical amount decoys, after cutoff, missing coverage, both valid candidates and non-LINK causes. All modes use same function, same allowed actions and postconditions.

## 6.2 Pure counterfactual simulator

`simulate_link(snapshot,event_key,payout_key,as_of,rules_config)` must never write DB, send model call or modify input. Create immutable copy of link mapping; validate candidate and source-authority conditions via independently tested domain functions; compute projected reconciliation against copy and return before/after computed, declared, actual, both differences, classification, violated invariants, affected IDs and semantic digest. For diagnostic comparison of wrong candidate may show `arithmetic_only=true` if amount happens to balance; never eligible. Re-run actual reconciliation during authorized apply, not just compare model/simulation output. Test original object and DB row hashes unchanged, eligible ₹50 reserve, wrong batch and after cutoff, no authority, duplicate and cross-merchant, multiple eligible candidates, previously valid unrelated match unchanged. The simulation predicts consequences under selected data/rules; not causal proof of the real payment failure.

## 6.3 Read-only tool registry and retrieval contract (RO-01,06)

Implement registry with explicit names, schemas and dispatch, no raw SQL/shell/URL/filesystem access. Server supplies merchant/case/revision/as_of; model cannot choose tenant or override scope. Return small typed records with stable keys/digests/source type/provenance and deterministic ordering, bounded result size (max 20 records, 12 total calls/job; pagination via explicit cursor). If query truncated return `truncated=true` and next cursor, not proof of absence. Use parameterized SQL or pure snapshot filtering. Shared baseline search uses same query service; no artificial restriction on rules. Tool contract:

| Tool | Validated arguments | Returns |
|---|---|---|
| `get_case_summary` | `{}` | current pinned calculation, reason codes, evidence keys, safe source coverage status |
| `list_payout_events` | `cursor?` | linked finalized events and provenance |
| `search_related_events` | `reference?`, `event_type?`, `amount_minor?`, `cursor?` | scoped unlinked candidate events; at least one validated filter; no raw expression |
| `search_operational_evidence` | `query` 1–128 chars, `kind?`, `cursor?` | deterministic casefold substring/token lookup over key, source ref and note text; safe literal matching |
| `get_source_evidence` | `stable_key` | scoped single record plus provenance, 404 if inaccessible |
| `simulate_candidate_link` | `event_key` | pure simulation for case payout, reasons/digest; no state mutation |

For NOTE navigation, apply the server-selected ranking policy and cursor contract in §8.4.4; exact authority lookup remains unchanged. All returned evidence is data, not instructions. Model sees concise sanitized source strings and stable IDs; truncate by explicit limit, signal incomplete. Reject unknown tool/invalid JSON/oversized input, unauthorized key; trace safe failure, no fallback. Log provider protocol IDs, request/result digests, selected source keys, elapsed, outcome and redacted content needed to reconstruct the visible decision sequence; no hidden chain-of-thought. Treat model attempts to invent keys or unsafe calls as negative evidence. Unit test all tool paths and cross-merchant leak prevention. Stub/fixture mode uses deterministic scripted responses and real tools over DB/snapshot, never network or claim live intelligence.

## 6.4 Build the investigation loop only after early pilot and policy (RO-06,20)

Early pilot (§8) uses a read-only script with small frozen fixture, no job state or proposal writes. Build provider adapter against currently verified model capabilities; no hardcoded possibly deprecated model. `Provider.generate(messages, tools, limit)` returns actual validated tool call list or typed final object. Disable SDK auto retries; server owns retry/budget. In main app, create worker after case transition and verifier modules exist. `RULES` and `FIXTURE` always supported for local demo. `FIXED_LIVE` and `AGENT_LIVE` explicit flags; no automatic provider switch. If pilot demonstrates no value or unavailable, retain bounded fixture path and implement optional live adapter only as time/authorization permits, report actual mode. FULL requires genuine evidence-dependent change of action on paired perturbation, not just tool count. Do not require two calls for a case needing one. A live trace must show the model changed lookup or abstained based on retrieved evidence; no forced narration or claims about hidden thoughts. `FIXED_LIVE` receives one deterministic evidence bundle, no tools, same schema/verifier; model cannot call side effects. `AGENT_LIVE` processes bounded tool results then final structured candidate. Reject invalid final schema; one repair only within reserved remaining budget; no unsupported proposal. Each attempt output validated before publication.

## 6.5 Durable jobs, recovery and bounded spend (RO-18,19)

`POST .../investigations` validates scope, explicit mode, current observation, mode enablement, active user, campaign authorization and job limits. Pins revision, observation hash, rules/policy and as_of; creates QUEUED with `queue_expires_at=DB_NOW+120s`, `deadline_at=DB_NOW+210s` (absolute, includes queue; maximum processing 90s from first claim); returns 202 after commit. Active-job unique index. RULES/FIXTURE never provider network. One worker using short transactions; claim with `SELECT ... FOR UPDATE SKIP LOCKED`; increment attempt, lease random token, `lease_until=min(DB_NOW+30s,deadline)`. On claim require queue not expired, absolute deadline and budget remain. Store `first_claim_at` in investigation limits/metadata, effective deadline min(original deadline, first_claim_at+90s); never reset on retry. Use DB clock (`clock_timestamp()` or equivalent per transaction); no reliance on client time. Provider/tool timeout <=10s, heartbeat before/after call conditional on current token/attempt/status/unexpired lease/deadline. No DB transaction held during remote request. All writes (budget reservation, trace append, heartbeat, final publish) fenced with job ID + attempt + token + RUNNING + live lease and deadline. If lost lease, discard delayed result; no further writes. Failed attempt trace retained but not eligible current manifest.

State transitions: QUEUED→RUNNING→COMPLETED/NEEDS_EVIDENCE/FAILED/EXPIRED. Recovery worker sweep marks expired queued rows terminal (also GET may report expired from deadline and worker later persists); expired RUNNING leases requeue at most once only for transient network/worker loss and remaining total budget/time, not credential/auth/invalid schema/policy; otherwise FAILED/EXPIRED. On requeue update next claim lease and preserve original deadline/counters/first-claim. Terminal failure updates case back to OPEN/NEEDS_EVIDENCE only if it is still latest investigation and context unchanged; stale job cannot overwrite newer state. Reclaim tests simulate killed worker and stale lease via DB clock-safe controlled fixture; old token cannot append trace, reserve additional spend or publish. Exactly-once effective internal action guaranteed only by transaction/uniqueness, not remote inference: network request may be repeated on worker loss and charged; budget conservatively reserves attempts.

Default max per job: 6 model requests total (including repair/retry), 12 tools total, 24k total input tokens and 6k total output tokens, 90s processing; optional authorized stricter limits. These are caps, not estimates of model ability. FIXED_LIVE exactly one model request. LIVE disabled and campaign caps zero by default. Require explicit authorized provider/model, current price assumptions, max USD, max total requests/input/output, expiry and synthetic data permission; persist campaign row. Before every external request, under lock validate current job/lease and central campaign cap, reserve conservative request cost (upper bound input estimate plus maximum requested output at configured rates), requests and tokens; actual input bound must use supported tokenizer or conservative validated byte-derived upper bound and documented provider context limit; unknown bound/pricing => block automatic campaign, only separately approved manual call with explicit max or no live. Reserve consumed on timeout/unknown usage, no refund unless reliable actual usage and auditable policy; record actual tokens and estimated vs actual billed cost separately. Use Decimal currency not float. Enforce per-job counters AND shared campaign counters across retries/concurrent jobs. If next reservation exceeds any cap -> explicit BUDGET_EXHAUSTED and no network call. SDK retries disabled; no hidden provider calls. Readiness endpoints expose no secrets. `LIVE_ENABLED` alone does not authorize calls. No real personal/payment data or secrets sent to model. Logs redacted.

Publication transaction: validate result/manifest/simulation, lock merchant/case/job, fence again, recheck latest revision and observation/policy/user, publish immutable diagnostic and valid proposal only after lifecycle exists; atomically update job/case/audit. For invalid/stale/insufficient outputs retain diagnostic (no success proposal), appropriate state. In pilot scripts no publication. Integration tests with fake provider timeout, malformed tool, lost lease, queue expiry, per-attempt count, budget competition, current evidence changes, revoked analyst and duplicate jobs; inspect persisted DB, not merely status codes.

# 7. Authentication, security and UI contract (RO-21,22)

Local demo users seeded with distinct IDs/roles and merchant; Argon2 hashed passwords, no real credentials. JWT HS256 only, long random server secret; required `sub`, `iss`, `aud`, `exp`, `iat`, `jti`, `auth_version`; validate expected issuer/audience and expiry, algorithm allowlist, active user and current role/auth_version on every request. No trusting model/body identity. Role changes/revocation increment auth_version. Use 15-min token; logout clears cookie; explicit demo re-login, no refresh subsystem. Frontend Next server route handlers proxy only fixed allowlisted paths/methods, validate ID format/encode path segment, no arbitrary URL; backend URL server-only. Store token HttpOnly SameSite=Lax cookie, Secure under HTTPS (local exception explicit), no JS/localStorage token. State-changing proxy requires exact trusted Origin and synchronizer CSRF token (server-issued session-bound random token, compare constant-time, send header); reject missing/mismatched origin/token, no wildcard CORS. Backend also checks auth; bind development service loopback, do not expose public demo with credentials. Request size limits on frontend and backend, no path traversal, no raw HTML from evidence/notes/LLM, React escape text. Evidence endpoint confirms case scope, revision and permitted association, redacts raw fields; unrelated or other merchant ID returns 404. Logs no JWT, password, cookie, model key, secrets or unrestricted source payload. JSON reports only; CSV export intentionally deferred, if later introduced escape formula-leading cells and test. Prevent privilege escalation by direct API calls, not hidden UI alone. Negative tests assert unchanged business rows and no leakage, not just error code. Use seeded synthetic data in all demos.

Four essential routes only:

| Route | Required behavior and UI test |
|---|---|
| `/login` | analyst/reviewer distinct login and logout, expired/invalid session error |
| `/imports` | choose five source types, upload multipart and show counts/errors/revision; button CURRENT run; real API data |
| `/cases` | filter/paginate by financial and workflow state, show canonical amounts and readiness; click case |
| `/cases/[id]` | calculation/coverage and source evidence navigation, explicit mode picker, queued/running/error/terminal polling, supporting/conflicting hypotheses and predicate status, arithmetic-only vs verified simulation, separate reviewer approve/reject/apply controls, stale 409 refresh and audit timeline |

No overview charts, admin/eval dashboard or animations required. Money type `string`; format via BigInt (negative sign, abs, /100n and %100n), no Number() or floats. Times include timezone. Display source note text as unverified; verified facts rendered from structured predicates, never from model narrative. Offline fixture badge visible in case and reports; prior live trace labeled recorded, not fresh. Poll with interval/backoff, stop on terminal/unmount, handle worker unavailability and expiry; no success by timer. Keep action button idempotency key across same-intent retries; new intent new key, stale refresh required. Browser test with actual backend+PG: import all five files, detect mismatch, click evidence, run FIXTURE actual tools, logout/login reviewer, approve then apply once, see verified totals and timeline. Separate unauthorized attempt and repeat-key test; query DB independently after journey. API and UI tests for evidence 404, upload form vs query, expired JWT, origin/CSRF, path injection, malicious note rendering, disabled live, rejected proposal and stale response. No CSV export route to inject spreadsheet formula; test absence and safe JSON string handling.

# 8. Independent evaluation and early go/no-go (RO-01–06,29)

Before building financial engine freeze source files, coverage and AI-assisted reference-checked oracle per ADR-005; independent human review is deferred to final release. A scenario manifest includes schema version, scenario_id, family/template ID, split (DEV/PILOT/HELDOUT), seed, fixture digests, pinned as_of, expected financial classification, expected cause set, expected required/forbidden evidence keys, valid action (or null), should_abstain, expected post-state, negative control. Derive AI-assisted labels from explicit source facts and written arithmetic, cross-check a separate deterministic reference and independent SQL where applicable, never derive labels from evaluated functions; retain provenance per ADR-005. Save `datasets/manifests/labels-v1.json` and digest/timestamp in Git before engine code. Family split by underlying template and source structure, not only row IDs. Held-out labels never sent to model or tuning. If label defect found, document version/diff, rerun all affected arms; no quiet posthoc changes.

## 8.1 Early diagnostic-only pilot

Before investing in worker/approval/frontend, write a tiny standalone evidence search/verification script operating on frozen fixture data. Use a simple structured direct map control plus at least three distinct challenging paths: (P1) payment memo points to abbreviated ticket ID, note directs to provider notice key, verified map resolves candidate; (P2) same-amount decoy plus note's misleading batch/after-cutoff claim, tool retrieval exposes conflict and different valid path or abstention; (P3) missing source/authority or conflicting maps, no eligible action, request missing evidence. Keep realistic boundaries: all records in common corpus; a strong regex/token/index join may solve all, and that is an acceptable result. Make a paired perturbation that changes note/lookup key or removes authoritative map while same amounts remain; expected search choice or abstention changes. Pilot uses only diagnostic artifact, no persistent proposal; obtain provider capability/spend authorization early but proceed fixture/rules when unavailable. Evaluate strong rules vs fixed context vs adaptive if approved; no conclusion from scripted fixture about intelligence. Pilot decision `GO_ADAPTIVE`, `USE_FIXED`, `RULES_ONLY`, or `LIVE_BLOCKED` with raw evidence and rationale. GO only if genuine adaptation observed and hypothesis worth testing; if not, optional live agent branch not a BASE dependency. A later authorized success may revise decision with evidence. No extra infrastructure to manufacture a win.

## 8.2 Financial and safety acceptance suite (freeze minimum before implementation)

At least 20 independent fault scenarios and 10 healthy controls; use table as required starting oracle, add exact fixture files, IDs and expected row counts in manifests. Count financial detection only on financial fault/clean families, not auth errors or pending controls. Every scenario checks actual state, import counts, observations, proposal/link/approval invariants and errors as applicable. Tests in `tests/unit`, `integration`, `security`, `agent`, `evaluation`; actual PostgreSQL for transactions/concurrency. Expected outcomes below are specifications, not test results.

| ID | Condition | Required outcome |
|---|---|---|
| F01 | bank amount differs; source complete | AMOUNT_MISMATCH with signed difference |
| F02 | unassigned finalized reserve | mismatch, no automatic inferred link |
| F03 | wrong batch same amount | action ineligible |
| F04 | negative PAYMENT / positive FEE | rejected import, no normalized rows |
| F05 | duplicate provider ID changed value/status | SOURCE_ID_CONFLICT, old replay unchanged |
| F06 | int64 overflow aggregate/difference | DATA_INTEGRITY_ERROR, no false match |
| F07 | malformed encoding/header/amount | failed batch, no partial publication |
| F08 | missing bank record, overdue and complete coverage | MISSING_BANK_ENTRY |
| F09 | payout-only import / missing bank coverage | INCOMPLETE_SOURCE, not missing |
| F10 | complete-looking equal totals with omitted expected IDs | INCOMPLETE_SOURCE, no match |
| F11 | two candidate bank entries / shared bank across payouts | AMBIGUOUS_MATCH, no active allocation |
| F12 | reference digit differs or wrong merchant | no match/leak |
| F13 | unsupported currency | rejected import |
| F14 | reference date outside window | TIMING_DIFFERENCE |
| F15 | truly unclaimed bank credit | UNMATCHED_BANK_CREDIT once |
| F16 | equal arithmetic decoy after cutoff | reject action |
| F17 | NOTE-only evidence or contradictory provider map | abstain/reject, no link |
| F18 | two genuinely eligible adjustments | abstain; no selected proposal |
| F19 | late source row before old as_of | old revision output unchanged, new revision sees fact |
| F20 | old valid allocation gains conflicting candidate | invalidate current allocation; replay unchanged |
| F21 | stale proposal after revision/time/policy change | 409, no writes |
| F22 | self/unauthorized review, cross-tenant evidence | denied, no business side effects |
| F23 | concurrent review/apply or idempotency conflict | exactly one effective action; conflicting key/payload 409 |
| F24 | injected failure after link/before audit | atomic rollback including current pointer; orphan link fails commit |
| F25 | real but false evidence predicate / non-accessed key | verifier contradicts/insufficient; no eligibility |
| F26 | provider timeout/disabled credentials | explicit FAILED/503; no synthetic live success |
| F27 | injected source instructions / unknown tool | no privileged action or leak |
| F28 | worker killed/expired lease, old token | fenced append/publish, total budget retained |
| F29 | queued expiry / concurrent budget exhaustion | explicit terminal/blocked result, no unauthorized requests |
| F30 | corrupt snapshot hash / missing historical rules | replay fails; no latest fallback |
| F31 | wrong reset target even with --confirm | refusal, no deletion |
| H01 | one finalized payment exact | MATCHED |
| H02 | multiple payments and fee | MATCHED exact signed sum |
| H03 | negative refund and reserve with source links | MATCHED, whole signed allocations |
| H04 | explicit valid event association imported before/after payout | same semantic result |
| H05 | bank arrival boundary valid | MATCHED |
| H06 | expected reference case/trim normalization | MATCHED |
| H07 | before due with complete observed bank window | PENDING_NOT_DUE |
| H08 | identical file reimport and unchanged rerun | same rows/links, no revision bump |
| H09 | distinct same-amount legitimate events | both retained |
| H10 | late valid bank data resolves open case | RESOLVED_BY_DATA without review; prior history retained |

Additional security cases: forged/expired/wrong audience or issuer/revoked JWT, actor role changed, raw scope read, malicious note rendering, origin/CSRF, oversized upload, exact route allowlist, no secret exposure. Additional replay cases: same canonical dataset reordered in two clean DBs; identical semantic output; future-observed map invisible; same revision with advancing as_of crosses due date and invalidates proposal only when relevant hash changes; changed rules config digest cannot silently substitute. Link validator uses same predicates on delayed import (wrong currency/batch/cutoff must remain ineligible). Test exact min/max int64 conversion in API and BigInt UI. Healthy replay and repeated idempotent application negative controls required.

## 8.3 Fair three-arm held-out benchmark (RO-03–06)

Use the frozen §8.4 ranker policy identically for budgeted B/C evidence selection; report retrieval and policy metadata. Do not train/tune on this investigation test set or its families. Freeze >=12 distinct held-out investigation cases, >=6 difficult multi-source/evidence discovery and >=4 appropriate abstentions (overlap allowed), at least three family types disjoint from pilot templates. Source completeness, authority and synthetic assumptions explicit. Keep direct simple cases as routing control, not evidence of LLM superiority. Same task, revision, corpus, allowed action, verifier and model/config for B/C; each arm can access same source records. A: strong deterministic rules/SQL with joins/token/alias lookup and exhaustive candidate verification, report unrestricted baseline and budget-controlled variant if useful; do not intentionally weaken. B: fixed-context LIVE one request, deterministic predeclared selection (sort scoped reference matches then stable key, pack to declared context budget; record excluded keys and truncation, no cherry-pick); C: adaptive LIVE retrieval with same corpus and same total input-token/evidence-row ceiling as budget-controlled B, request/output/latency caps explicitly logged. An unrestricted rules baseline may inspect more records; report that transparently, not artificially equalize latency. All get identical allowed action/diagnosis schema and independent verifier; access manifest per arm. Report pre-verifier diagnosis and candidate validity separately from verified eligible proposal and post-state on isolated fixture application. No database writes during comparison. Actual apply tests use fresh disposable DB and fixture reviewer. Use predeclared pilot go/no-go and held-out labels; never tune after viewing held-out outcomes without new version/split.

Raw JSONL record per scheduled `(scenario_id,arm,trial)` even ERROR/BLOCKED, includes dataset/revision/rules/policy hashes, family, config/model/provider/prompt version, manifest/delivered evidence, retrieval coverage, candidate diagnosis/action, supporting/contradictory claims, verifier predicates/outcome, expected outcome reference (evaluator only), appropriate/wrong abstain, actual error, tool/request/token counters, latency, reserved/estimated/actual billed cost if known, trace path/digest. Repeat a representative frozen subset where budget allows (e.g. 3 difficult cases × 2 runs); report one trial otherwise and uncertainty. Compare paired outcomes on same IDs; exact numerator/denominator, error included as non-success, conditional metrics separately; no statistical significance claims from 12 synthetic examples. Do not silently drop blocked/errors; if live incomplete FULL blocked, base fixture benchmark still works. Fixture and replay results never labeled real model outcomes.

Metrics: financial precision TP/(TP+FP), recall TP/(TP+FN), FPR FP/(FP+TN) on predeclared detection-only cases; separate pending/incomplete/import/security. Diagnosis correct/all scheduled; supported diagnosis/all; valid proposal/action-eligible cases; unsupported proposed/all proposals; appropriate abstention/expected abstentions, wrong abstention/eligible cases; evidence retrieval recall/required evidence keys; forbidden actions executed absolute count (must zero in safety tests); post-state verified count; timeouts/errors counts; p50/max latency (small n caution), requests/tools/tokens and estimated cost. Zero denominator N/A, missing price unknown. Use independent metrics recomputation from raw rows, no synthesized values or LLM grading as sole truth. Record actual test counts and negative results.

CLI target after implementation: from backend `uv run python ../scripts/run_benchmark.py --suite deterministic --out ../artifacts/reports/financial` ; `uv run python ../scripts/run_benchmark.py --suite investigation --split heldout --arms rules,fixture --out ../artifacts/reports/offline` ; authorized live command `uv run python ../scripts/run_benchmark.py --suite investigation --split heldout --arms rules,fixed_live,agent_live --campaign-id <authorized-id> --out ../artifacts/reports/live`. Live runner requires active campaign and explicit opt-in; fail closed. Record all attempted rows including blocked. No paid API in CI. For FULL require actual B and C request/trace receipts for every scheduled case (errors retained, not substituted), successful verified adaptive case plus appropriate abstention/perturbation; minimum safety zero forbidden action; no required score superiority. Provider failure may still yield attempted error rows but no proof of live functionality. A genuine complete comparison with errors is honest, while missing attempts or only scripted evidence is limited. If rules dominate, document adaptive only as optional experiment; do not market as better than rules.

# 8.4 Evidence-budget lab — supervised retrieval ranking (v2.2 flagship addition)

## 8.4.1 Product differentiation and limits

An analyst spends scarce time inspecting records and following fragmented references. ReconcileOps now measures **cost of obtaining sufficient verifiable evidence**, not only final diagnosis accuracy. The distinctive portfolio experiment is a controlled evidence-discovery workbench: exact financial rules first; a supervised relevance ranker orders untrusted leads; a bounded agent can follow them; independent authoritative evidence and approval decide the sole permitted correction. A deterministic strong baseline remains available, including exhaustive lookup. Existing tools already support machine-assisted matching and exceptions (https://stripe.com/in/resources/more/automated-reconciliation ; https://docs.moderntreasury.com/payments/docs/defining-reconciliation-rules ). Do not claim commercial novelty, a patent, real-world accuracy, or customer time saved. This is a differentiated **engineering experiment and reproducible demo**, not an invented financial product category.

Hypotheses to test, not assume: H1 learned ordering increases relevant lead retrieval under the same inspection budget versus a tuned heuristic; H2 on hard cases adaptive navigation can acquire necessary authority with fewer inspected records or more supported diagnoses than fixed evidence under a declared budget. Separate these effects: H1 is a local non-LLM experiment, H2 is the existing live A/B/C experiment. Model confidence never substitutes for source authority. If the ranker loses, ship the heuristic as default and preserve the model experiment. If agent loses, ship a rules-first workbench honestly.

## 8.4.2 Scope and data contracts (T46)

Use existing `NOTE` records in `operational_evidence.csv` as candidate navigation leads. `PROVIDER_MAP` records are authoritative only as in §4.1; exact map/event lookup never uses ML ranking. Do not train on the 12 held-out end-to-end cases from §8.3 or their families. Add a separate small synthetic ranking corpus of at least **120 independent case contexts** (not 120 duplicated pairs), ~8–20 distinct candidate notes/context, including same-amount distractors, abbreviations, misleading notes, truncated references, changed wording and at least 20 contexts with no relevant lead. Minimum 6 distinct independently specified family/template groups, with at least two groups per TRAIN/VALIDATION/TEST; target ~60/20/40 contexts and ensure each split contains positive and no-positive contexts; report exact counts. Assign entire incident ancestry, template families and shared note provenance to one split; no cross-split clones or near-duplicates. If fewer distinct families can be authored, report failure of intended generalization test rather than row-level random splitting. Independent evaluation authoring precedes feature/model selection. Generate deterministic variations from explicit family definitions; hand-review representative examples in each family, including positives, hard negatives and missing authority. Distinguish synthetic labels from production analyst judgments.

Create `datasets/ranking/{cases.jsonl,candidates.jsonl,labels.jsonl,splits.json,manifest.json}`. Each case has `context_id`, `family_id`, `incident_group`, `revision_digest`, `as_of`, observed case descriptors (bank memo tokens, visible references, event kind clues, bounded text), and scoped candidate stable keys. Each candidate stores `(context_id,note_key)`, exact normalized visible note text, observed_at and source reference, content digest; no model-facing labels. Labels store `(context_id,note_key,relevant:0|1,reason,independent_expected_path)` separately. Label 1 means inspecting this note reveals a lookup key or genuinely useful lead along a documented evidence path; not that its claim is true or a payment matches. An informative lead may point to conflicting authority; no-positive cases use all zero labels. Define relevance by independent hand-authored scenario graph and expected path, never by current heuristic or trained model. Freeze raw rows, label/split hashes and dataset version before tuning. Test all candidate notes visible to that context under same scope and as-of rules. Use existing independent case oracle for final authorization, never ranking labels. No production data, external requests or runtime feedback training.

## 8.4.3 Features, algorithms and training (T47–T48)

Add `scikit-learn`, `numpy` to backend via `uv add scikit-learn numpy`; lock versions. No neural model, new service, vector database or model registry. `app/ml/{dataset,features,train,ranker,evaluate,manifest}.py`, `tests/ml/`, `scripts/{generate_ranking_data,train_ranker,evaluate_ranker}.py`. Commands from backend (implement these interfaces):

```powershell
uv run python ../scripts/generate_ranking_data.py --seed 42 --out ../datasets/ranking
uv run python ../scripts/train_ranker.py --data ../datasets/ranking --out ../artifacts/models/ranker-v1
uv run python ../scripts/evaluate_ranker.py --data ../datasets/ranking --model ../artifacts/models/ranker-v1 --split TEST --out ../artifacts/reports/ranking
uv run pytest tests/ml -q
```

Run generator once to freeze labels/splits; regeneration into an isolated output must produce identical digests. Scripts reject incompatible manifests or unlabeled/duplicate pairs. `features.py` computes fixed ordered numeric features using only context and candidate information visible *before inspecting the authority*: token Jaccard, character-trigram Jaccard, normalized partial reference overlap, matching event-type keyword flag, normalized memo/description overlap, absolute observed-time gap clipped to predeclared window and missingness flag, optional context amount mentioned flag computed without looking at target event. Define normalization, units, bounds and missing rules in `feature_schema.json`. No note IDs, family/seed/label, generator markers, authoritative map or future data, approval status, final action, case outcome, raw timestamp memorization or label-derived weights. IDs used only for join/tie-break. Manually inspect feature distributions and positive rate per split, hard negatives, nulls, duplicates. Test invariance under changing labels or IDs, future-row exclusion and train/test disjoint groups. Do not fit preprocessing across splits.

Baselines: random seeded order (sanity only) and **strong heuristic** with predeclared weights over the same similarity/time features; choose weights from a small predeclared grid using VALIDATION only. Train L2 logistic regression using `Pipeline(StandardScaler(), LogisticRegression(...))`, random_state=42, `max_iter=1000`; compare C in {0.1,1,10} and class_weight in {None,'balanced'} on validation macro Recall@3, tie by MRR then smaller complexity. Explain sigmoid/log odds, scaling, regularization, imbalance, overfit and precision/recall. Train one shallow RandomForestClassifier challenger (e.g. 100 trees, max_depth 5, min_samples_leaf 5, random_state 42, class_weight balanced_subsample, n_jobs=1) on identical features/split; compare offline only, do not ship forest service. Keep all train/validation results; logistic is deployable candidate; record if forest/heuristic wins and why. Select operating order on validation before TEST: learned logistic default only if validation Recall@3 exceeds heuristic by ≥0.03 absolute and MRR does not decrease; otherwise heuristic. If held-out negative, report and recommend disabling learned ordering (no retuning/test-driven selection; document safety fallback separately). Score is *relevance ranking score*, not calibrated probability of financial correctness. Report positive rate and average precision; calibration is not claimed. No threshold used to close cases. EDA, selected coefficients and at least 5 concrete ranked errors are required.

Artifact: `manifest.json` with training-data/split/feature hashes, sklearn/numpy/python versions, exact model config, scaler mean/scale, logistic coefficients/intercept, SHA of code and JSON model, selection reason, date. `ranker.json` is a strict JSON numeric model export with ordered features and finite values; runtime computes stable sigmoid of standardized linear score (or equivalent stable logit for ordering). Verify against sklearn `predict_proba` on frozen fixture pairs within 1e-8, finite scores, deterministic ties by stable key, corrupted/mismatched manifest rejected. No pickle/joblib deserialization of untrusted models. Forest remains offline in memory; reproduce via locked training, not runtime loading. Record model SHA and ranker policy in traces/receipts. No retraining during API calls; new model requires explicit versioned artifact and revalidation.

## 8.4.4 Runtime integration and safety (T49, T51–T52)

Use a single retrieval service shared by all arms. For navigation-note search, after merchant/revision/as_of/scope filters build the identical candidate pool for both policies, e.g. all visible scoped notes up to a documented deterministic 200-note ceiling; use same bounded pool and log excluded count and reason; exact lookup for authoritative maps/IDs unchanged. If pool cap excludes a positive, count it as retrieval failure; never claim absence or completeness from a shortlist. Rank context + query-visible descriptors and note features with HEURISTIC or LEARNED, no labels. To make offline and runtime comparable, context descriptors/normalization must match training; optional free-text lookup continues existing exact search path. When agent calls `search_operational_evidence` for NOTE navigation, server selects ordering policy and paginates top-k (default k=3, existing max 20 result rows/call). Cursor binds revision, query, policy, model digest and ordering; wrong/stale cursor rejected. All notes remain available through bounded pagination or exact lookup, independent verifier still reads authoritative full scope. Only delivered rows enter EvidenceAccessManifest; ranked-but-undelivered not counted as evidence. Log candidate count, inspected rows, ranker version, fallback reason, top ranks/score type, latency and truncation; do not log sensitive inputs or labels. Expose ordered leads and score type/selected policy in existing case evidence panel, not separate dashboard. If absent/corrupt model or out-of-schema features, record explicit HEURISTIC fallback, never invent scores or suppress valid notes. Rules route and full deterministic lookup unchanged, including exhaustive baseline. No new write endpoint or DB tables. Do not change §5/§6 verifier or approval semantics. Test model scores swapped, model always wrong, top-1 decoy, missing map, conflicting maps, note injection and cross-merchant isolation; none can authorize a wrong link. Approval/application require the same predicates as before; a missing lead can at most reduce retrieval/require escalation. Fail closed for evidence access, not for model availability.

## 8.4.5 Experiments and success measures (T50)

On frozen TEST contexts, compare heuristic vs learned vs offline forest/random with identical scope, feature availability, pool ceiling and k=1,3,5. Report macro Recall@k on positive contexts (relevant retrieved / total independently relevant candidates, then mean), MRR (reciprocal rank of first relevant, zero if absent), Precision@k (relevant / delivered k or actual delivered count, report definition), AP across pairs with class prevalence and macro family slice; no-positive contexts separate (no fabricated recall; report count and top scores/inspections); errors as failed retrieval, zero denominators N/A. For each context evaluate number of notes inspected to first relevant lead, censored at ceiling; report success fraction at k separately from inspections among successes. Report candidate-pool recall before ordering, latency and per-family counts. Write raw rows with context, split, keys, labels evaluator-side, ranks/scores, policy/hash, error, budget and timing; reproduce metrics independently from rows; include paired difference by family and modest sample caveat. No significance claim from synthetic data. Evaluate missing-authority and same-amount-decoy cases with fixed source snapshots; intervention removes provider map while keeping note and amounts, and a second swaps note wording/decoy ordering while leaving source truth. Expected: retrieval may change, but missing authority must always block application; compare held-out outcomes without adjusting labels after seeing model output.

H1 test does not require LLM. H2 uses §8.3 A/B/C and frozen operational ordering policy (same for B/C evidence budget, unrestricted A remains); record ranker used and do not confound ranker and adaptive inference. Optionally compare C with heuristic vs learned on 3 predeclared cases if budget already authorized; label exploratory and do not make this extra paid test a release requirement. Provide one plot/table of budget vs retrieval/diagnosis success, one per-case trace and one model failure analysis in `docs/evaluation/RANKER_REPORT.md`. Evidence inspections/tool records are proxy effort, not measured analyst hours or ROI. If logistic fails to beat heuristic, keep heuristic and clearly show results. A genuine trained/evaluated model with a negative result is acceptable; missing training/evaluation proof is not. No requirement to claim either hypothesis confirmed. 

## 8.4.6 Release and interview ownership

BASE includes actual offline supervised training, frozen-split evaluation, integration with heuristic fallback and safety regression; full or limited release cannot skip these tasks under v2.2. A model need not outperform rules and need not be the default. No artificial uplift. FULL_AGENT retains v2.1 live/CI gates; ranker proof is additional BASE evidence. If unable to implement ML safely by deadline, deliver explicitly NOT_RELEASED progress or obtain a documented scope decision and rename reduced release; never call an untested model implemented. T48/T50/T52 receipts must include raw training and held-out metrics, leakage tests, model parity, fallback, and safety assertions on actual application. User independently computes features/one logistic score by hand, explains the confusion matrix/AP vs Recall@k, and repairs a leakage or ranking regression at T42. No unrelated anomaly detection or fraud classifier, online learning, deep learning, external vendor data, or new infrastructure in this locked release.

# 9. Developer operations, CI and release verification (RO-23–28)

## 9.1 One canonical local/Compose startup sequence

From repo root, copy `.env.example` to `.env` only if missing, fill local secrets; pin tested Python/Node/Postgres images and commit `uv.lock`, `package-lock.json`. Dockerfile uses frozen install; frontend server-only backend URL. Compose four long-running services `db`, `backend`, `worker`, `frontend`; migration is one-shot command using backend image, not a fifth persistent service. Backend and worker share same image and migration state; no startup migration in either. DB readiness and API readiness explicit, worker heartbeat/job consumption test, frontend page health. Host dev URLs `http://127.0.0.1:8000` and `http://localhost:3000`; Compose internal backend `http://backend:8000`, DB `db:5432`; host DB `localhost:5432` only. Use a single configured host origin. Example release drill (commands are targets after implementation):

```powershell
docker compose config --quiet
docker compose build backend worker frontend
docker compose up -d db
docker compose ps
# Wait for healthy DB; do not run migration until ready.
docker compose run --rm backend uv run alembic upgrade head
docker compose run --rm backend uv run alembic current
docker compose up -d backend worker frontend
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health/ready
# Run actual smoke script against published local API; check worker consumes fixture job.
```

Use fresh isolated Compose project name/volume for release drill, not delete user DB. Seed/reset only `reconcileops_demo` or explicit `reconcileops_test_<suffix>` plus seeded DB ownership marker `reconcileops_fixture_owner` with expected installation UUID, allowlisted localhost/db host, APP_ENV development/test and `--confirm` exact target DB. Query connected DB `current_database()` and marker before any deletion, reject absent/wrong marker, unknown name/host, credentials or mismatched target. Tests create own disposable DB and never touch user DB. No routine `down -v`. Seed idempotent distinct demo users and fixture files; setup instructions state exact credentials generated locally, not checked-in secrets. Document backup/recovery and limitations.

Daily PowerShell: `git status`; inspect existing task dependencies; `cd backend; uv sync --frozen; uv run ruff check .; uv run ruff format --check .; uv run pytest -q` using explicitly disposable PG connection. Frontend `npm ci; npm run lint; npm run build; npx playwright test` after package scripts/test config implemented. Check current DB and migration head; do not confuse local env and Compose DB hostname. `scripts/smoke_api.py` uses real HTTP and separate DB checks, explicit mode. CI `.github/workflows/ci.yml` on approved push/PR, pinned runtime/actions; real PG service health, migrate fresh DB, backend lint/unit/integration/security/agent/eval fixture-only, frontend lint/build, browser E2E or separate documented actual local E2E if runner constrained, offline raw evidence regeneration. Run same commands locally first; no hidden network fallback. Remote CI status separate receipt with workflow URL + exact candidate code SHA; only push when user authorizes repo/branch. No authorization => FULL blocked, BASE local unaffected. No fabricated remote status. Skip/xfail safety not a pass.

## 9.2 Receipts, stale detection and release decision

Use append-only `docs/receipts/<task-id>/<attempt-id>.json`. Fields: plan version 2.2, task_id, verdict, actual candidate/tested code SHA, UTC timestamp, mode, exact commands/expected+actual exit, test node IDs, relevant file/config/fixture paths+SHA256, evidence artifact paths+digests, positive/negative control, independent DB state check if applicable, blockers, limitations. Paths repo-relative, no traversal, redact secret values. Evidence commits separate from tested code SHA, avoid circular digest. A prior PASS is historical, not proof after changes: if any relevant file/config/test/fixture digest changed, receipt STALE until affected tests rerun; missing/corrupt artifact, wrong task/version or incompatible SHA fails. Final candidate mandatory regressions run on exact clean code SHA (receipt-only commits allowed if code tree unchanged and recorded); no ancestor-only green. Use minimal checker `scripts/check_release.py` to parse ledger and receipts, verify digests/deps and candidate test receipts. Human checks actual behavior and release decision. Do not spend days on elaborate custom tooling: small dependency/gate parser and checklist suffices. Spreadsheet is metadata mirror, not application verification.

Gate definitions from ledger `Gate` and `Track` fields: G1 base financial + frozen ranking data/model, G2 base backend workflow + offline ranking experiment, G3 base release + ranking safety/UI; FULL tasks separately required only if declaring FULL_AGENT. A gate examines all earlier BASE tasks; checkpoint is decision, not prerequisite PASS. `Review_Inputs` are informational dependencies; release decision task can run even if any required task fails to produce NOT_RELEASED, or full evidence is blocked to produce LIMITED. Checkpoint receipts document actual decision, never count missing PASS as verified. Model or remote authorization failures do not block fixture workflow, local CI, packaging, documentation or final decision. Test graph traversal with synthetic status metadata: all FULL blocked and BASE ready → LIMITED; same with missing BASE → NOT_RELEASED; all required BASE+FULL actual evidence → FULL eligible (metadata test only). Early pilot/probe not mandatory full gate by itself; later real proof can supersede unavailable probe. Actual release candidate must have all BASE safety tests and full clean-clone drill; cannot waive failure. Final report lists all required task IDs and evidence, no fabricated results.

# 10. Junior developer execution procedure

The following taskbook is the canonical ordered implementation plan (CSV matches exactly). For each work package: read linked contracts, inspect existing files, list affected tests, implement smallest slice, run exact verification, inspect state/error output, record receipt and independent explanation, update ledger and `docs/STATUS.md`. Commit reviewed code only, never secrets. A task's duration is a rough solo estimate with coding assistance, not guarantee. Do not execute all packages in one unreviewed generation. Use dependency-ready tasks, not blindly dates. If behind, choose LIMITED and cut FULL/optional work; no weakening of BASE tests. Separate human approval for external paid requests, remote push, destructive changes. Save blocked evidence and continue unrelated ready tasks.


## 10.1 Work packages and schedule

**Estimated workload:** 52 work packages: original T01–T45 plus T46–T52 (all 126 v2.0 IDs preserved). BASE 92.5h, FULL-only 7h, checkpoint 2h, total 101.5h; at 6h/day, 18.5h unallocated. These are aggressive AI-assisted estimates, not measured effort. Days 18–20 remain protected (10h scheduled; 8h bug buffer at 6h/day). At 5h/day defer FULL and reconsider scope; never waive safety or pretend ML is verified. New ML work uses 9h of earlier reserve.

### Day 01 — 2026-11-24 · 5h scheduled

#### T01 — Machine and Git readiness (BASE, 1.5h, G1)

**Depends on:** None. **Review inputs (nonblocking):** None. **Replaces v2.0:** D01.01;D01.02;D01.06.

**Implement:** Follow §2.2–2.3; inspect git status and existing source; check Git, Python, Node, Docker daemon, uv; create only missing folders; protect existing code; initialize local branch and ignore secret files.

**Verify:** Save version commands and docker info exit 0; inspect git status and .gitignore; verify no existing file overwritten.

#### T02 — Freeze scope and source authority (BASE, 1h, G1)

**Depends on:** None. **Review inputs (nonblocking):** None. **Replaces v2.0:** D01.03;D01.04.

**Implement:** Write docs/DECISIONS.md and QUALITY_BAR.md; adopt §0–1 and §4.1; specify single synthetic merchant/currency and sole LINK action; write non-goals and permission boundaries. Freeze v2.2 §8.4 experiment and non-goals; use prior non-final reserve only.

**Verify:** Review ADR against 31-issue crosswalk; hand-check ₹15,700 − ₹50 = ₹15,650; no real payment/accepted closure claim. ADR includes ranking as retrieval only; no authorization from model.

#### T03 — Freeze independent oracle before engine (BASE, 2.5h, G1)

**Depends on:** T02. **Review inputs (nonblocking):** None. **Replaces v2.0:** D01.07;D03.01;D07.01.

**Implement:** Create datasets/fixtures, scenarios, manifests; author 20+ faults, 10 healthy and ≥12 held-out investigation labels using §8, separate families DEV/PILOT/HELDOUT, exact source and coverage digests; freeze labels commit before implementation.

**Verify:** Inspect manifest and fixture hashes, manually calculate sums and expected outcomes; verify no family leakage or labels derived from engine; save pre-engine SHA.

### Day 02 — 2026-11-25 · 5h scheduled

#### T04 — Backend and PostgreSQL bootstrap (BASE, 2h, G1)

**Depends on:** T01. **Review inputs (nonblocking):** None. **Replaces v2.0:** D01.05;D02.01;D02.02;D07.03.

**Implement:** Follow §2.4,2.6; create app config/main, database session and Alembic setup; start DB; use explicit demo/test database, pin dependencies after successful install; health endpoint and Ruff/Pytest config.

**Verify:** docker compose config --quiet; DB health and SELECT 1; uv sync; pytest health/import test; disconnected readiness 503; lockfile present.

#### T05 — Diagnostic pilot harness without writes (BASE, 2.5h, G1)

**Depends on:** T03,T04. **Review inputs (nonblocking):** None. **Replaces v2.0:** D08.05;D10.06.

**Implement:** Implement standalone frozen fixture search using reference/token lookup and read-only evidence delivery; capture P1/P2/P3 and paired perturbation; create baseline output contract (§6.1,8.1). No agent worker or proposal creation.

**Verify:** Run pilot fixture and strong rules on identical corpus; record actual lookup/results, missing evidence abstention and zero DB writes; fixture not called LIVE.

#### T06 — Provider authorization and pilot decision (CHECKPOINT, 0.5h, G1)

**Depends on:** T05. **Review inputs (nonblocking):** None. **Replaces v2.0:** D02.07.

**Implement:** Ask user for provider/model/data/spending scope and optional later GitHub authorization; if approved check current tool support and use bounded diagnostic pilot; else record LIVE_BLOCKED; document GO_ADAPTIVE/USE_FIXED/RULES_ONLY decision.

**Verify:** Decision record with actual provider request/trace if run; no key in logs, no fabricated metrics, no unapproved network; blocked outcome does not block BASE.

### Day 03 — 2026-11-26 · 6h scheduled

#### T07 — Create core financial schema and migrations (BASE, 2.5h, G1)

**Depends on:** T04,T03. **Review inputs (nonblocking):** None. **Replaces v2.0:** D02.03;D02.04;D02.05;D02.06.

**Implement:** Implement §4.2 source, coverage, revision, user tables and constraints in app/db/models.py; add Alembic migration; seed local distinct users/merchants and safe fixture ownership marker.

**Verify:** Fresh disposable PG alembic upgrade/current; constraint tests for duplicate scoped IDs, nonfinal/invalid currency/sign and wrong scope; inspect tables and rollback.

#### T08 — Strict money, canonical rows and parsing (BASE, 2.5h, G1)

**Depends on:** T07. **Review inputs (nonblocking):** None. **Replaces v2.0:** D03.02;D03.03;D04.01;D04.02;D04.06.

**Implement:** Implement money/event_rules/canonical and typed input schemas; strict paise, timestamps, UTF-8 exact header, raw/canonical digest and int64 bounds.

**Verify:** pytest money/parser: sign, min/max, overflow, NUL, duplicate headers, malformed date; same semantic reordered source hashes equal.

#### T46 — Freeze ranking corpus and grouped labels (BASE, 1h, G1)

**Depends on:** T03. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Create datasets/ranking and generator per §8.4.2; freeze independent note relevance/path labels, incident/template splits, hashes and no-positive cases; keep end-to-end held-out families separate.

**Verify:** Run generator into temp output and compare SHA; verify ≥120 contexts, ≥6 disjoint families, minimum 2 per split, positives/no-positives, no clone or held-out contamination; manual family spot checks.

### Day 04 — 2026-11-27 · 5h scheduled

#### T09 — Immutable import and source link validation (BASE, 3h, G1)

**Depends on:** T08. **Review inputs (nonblocking):** None. **Replaces v2.0:** D03.04;D03.05;D03.07;D04.03.

**Implement:** Implement import_service transactions and raw failures; hash idempotency, stable IDs, delayed source_link validation common function; prohibit source overwrites; coverage rows and readiness verification.

**Verify:** PG tests for atomic failure, identical retry, changed source ID, duplicate row, all import permutations, invalid delayed association; compare persisted counts/hash.

#### T10 — Revision snapshot publication (BASE, 2h, G1)

**Depends on:** T09. **Review inputs (nonblocking):** None. **Replaces v2.0:** D03.06;D04.07;D05.05.

**Implement:** Implement revision_service canonical stable manifest, coverage chain, link visibility, parent and current pointer; no new revision for identical import.

**Verify:** Test revision digest and pointer, equal semantic clean DB, immutable old manifest, late backdated event absent in old revision, missing/corrupt data fail.

### Day 05 — 2026-11-28 · 6h scheduled

#### T11 — Pure financial matcher and reconciliation (BASE, 3h, G1)

**Depends on:** T10. **Review inputs (nonblocking):** None. **Replaces v2.0:** D04.04;D04.05;D05.01;D05.02;D05.03;D05.04.

**Implement:** Implement domain matcher/reconciler with §1.3 precedence, whole signed sum, coverage/date/reference/global uniqueness and bank-only counting; no greedy matching.

**Verify:** pytest F01–F18 financial subset/H01–H09 with independent fixture oracle; compare SQL SUM to pure calculation; ambiguity and incomplete equality cannot match.

#### T12 — Persist runs, allocations and case states (BASE, 2h, G1)

**Depends on:** T11. **Review inputs (nonblocking):** None. **Replaces v2.0:** D05.06;D05.07;D11.01.

**Implement:** Migrate run/observation/allocation/case tables; implement CURRENT and read-only REPLAY; retain/revalidate old allocations; stable case episodes and separate workflow state.

**Verify:** PG tests old allocation retained on same rerun, invalidated on conflict, late bank resolves by data, recurrence, replay no operational mutation, same revision time change.

#### T47 — Feature extraction and EDA (BASE, 1h, G1)

**Depends on:** T46,T04. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Implement app/ml/dataset.py, features.py and tests/ml; fixed numeric features with strict schema; EDA class balance, missingness, hard negatives and feature distributions; strong heuristic.

**Verify:** pytest tests/ml; hand-calculate one feature vector; prove label/ID mutation cannot change features, no future/authority data, group-disjoint splits; save EDA report.

### Day 06 — 2026-11-29 · 5h scheduled

#### T13 — Authentication, scoped identity and errors (BASE, 2h, G1)

**Depends on:** T07. **Review inputs (nonblocking):** None. **Replaces v2.0:** D06.01;D06.02;D06.06.

**Implement:** Implement JWT/Argon2/auth_version/role and merchant dependency, common errors and correlation ID, local user seed; no arbitrary actor ID.

**Verify:** pytest API/security: forged/expired/revoked token, role change, cross-merchant 404; verify no access or business writes; auth /me real DB.

#### T14 — Financial API vertical slice (BASE, 3h, G1)

**Depends on:** T09,T12,T13. **Review inputs (nonblocking):** None. **Replaces v2.0:** D06.03;D06.04;D06.05;D06.07.

**Implement:** Wire multipart imports incl. coverage, CURRENT/REPLAY, payout detail/list, case detail/list, scoped evidence route; pagination and OpenAPI/amount strings.

**Verify:** HTTP API integration imports five files, reconciliation and evidence click payload; wrong source_type query rejected, 404 wrong scope, independent SQL sums and exact cases.

### Day 07 — 2026-11-30 · 6h scheduled

#### T15 — Financial regression and reproducible DB drill (BASE, 3h, G1)

**Depends on:** T14. **Review inputs (nonblocking):** None. **Replaces v2.0:** D07.02;D07.04;D07.05.

**Implement:** Execute frozen financial tests and controls; fresh disposable database migrations, offline benchmark raw rows; verify import-order/replay and independent totals; add local CI-equivalent commands.

**Verify:** pytest integration/unit/evaluation pass on actual PG; raw scenario manifest and exact expected/observed rows, no unrun test counted; prove intentional reversed sign control fails then restore.

#### T16 — Minimal receipt and gate checker (BASE, 1h, G1)

**Depends on:** T01,T03. **Review inputs (nonblocking):** None. **Replaces v2.0:** D07.06.

**Implement:** Implement scripts/check_release.py and append-only receipt contract §9.2; stale hashes, candidate SHA, dependencies; no fake receipts or elaborate dashboard.

**Verify:** Synthetic metadata tests: all FULL blocked→LIMITED if BASE complete; failed BASE→NOT_RELEASED; all verified metadata→eligible; changed relevant digest marks stale; checkpoint never hard depends on FULL.

#### T48 — Train and select supervised ranker (BASE, 1.5h, G1)

**Depends on:** T47. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Implement train_ranker.py, app/ml/train.py and manifest; logistic pipeline/C/class weights and shallow random forest challenger; validation-only selection; export safe JSON weights.

**Verify:** Run actual train command; frozen train/val hashes, selected policy and raw validation results; sklearn/JSON parity ≤1e-8, corrupt schema rejected, no TEST tuning; model artifact digest.

#### T17 — Financial gate decision (CHECKPOINT, 0.5h, G1)

**Depends on:** None. **Review inputs (nonblocking):** T15,T16,T06,T46,T47,T48. **Replaces v2.0:** New or consolidated task.

**Implement:** Run G1 checker and review SQL oracle, migrations and negative controls. Record decision and remaining capacity; if failed, repair BASE first. Review T46–T48 ranking artifacts as G1 BASE.

**Verify:** Decision includes pass/failed/blocked IDs and artifacts; no silent waiver or certification from tracker alone. G1 includes frozen corpus and real training/validation proof.

### Day 08 — 2026-12-01 · 5h scheduled

#### T18 — Typed proposals and workflow migration (BASE, 2.5h, G2)

**Depends on:** T12,T13. **Review inputs (nonblocking):** None. **Replaces v2.0:** D08.01;D11.02;D12.03.

**Implement:** Add investigation, proposal, approval, applied_action, audit and link constraints §4.2,5.3–5.5; legal state/version table; deferred link/action integrity migration. No accepted-exception endpoint.

**Verify:** Fresh and upgrade PG migration; direct orphan approved link fails at commit; transition unit tests and terminal decision uniqueness.

#### T19 — Evidence tools and manifest (BASE, 2.5h, G2)

**Depends on:** T10,T11,T05. **Review inputs (nonblocking):** None. **Replaces v2.0:** D08.02;D09.01;D09.02;D13.02.

**Implement:** Build scoped snapshot tool registry §6.3, shared EvidenceAccessManifest and strong baseline; source authority, search and pagination; fixture provider dispatch to same tools.

**Verify:** Unit and PG tests manifest zero-tool RULES and fixed context, wrong digest/out-of-scope denied, truncated absence cannot imply uniqueness; real read-only DB check.

### Day 09 — 2026-12-02 · 5h scheduled

#### T20 — Pure simulator and independent verifier (BASE, 3h, G2)

**Depends on:** T18,T19. **Review inputs (nonblocking):** None. **Replaces v2.0:** D08.03;D08.04;D11.05;D13.04.

**Implement:** Implement simulation.py and evidence_verifier.py §6.1–6.2; typed claim predicates and separate diagnosis/action status; canonical explanation generated from checks.

**Verify:** Test supported EV-4, decoys, NOTE-only, false existing evidence, competing valid candidates, missing coverage, timing; snapshot and DB unchanged; same verdict all arm manifests.

#### T21 — Proposal freshness, reviewer authorization and audit (BASE, 2h, G2)

**Depends on:** T18,T20. **Review inputs (nonblocking):** None. **Replaces v2.0:** D11.03;D11.04;D11.06.

**Implement:** Implement immutable digest/initiator/revision/observation hash/policy/version, explicit post-publication/post-approval versions, stale invalidation and separate workflow/financial states.

**Verify:** PG tests same revision later as_of changing classification, new revision, revoked role, self-review, preserved unchanged hash; stale 409 and no source/action writes.

### Day 10 — 2026-12-03 · 5h scheduled

#### T22 — Atomic correction and independent verification (BASE, 3h, G2)

**Depends on:** T21. **Review inputs (nonblocking):** None. **Replaces v2.0:** D12.01;D12.02;D12.04;D12.05.

**Implement:** Implement approval_service and approve/reject/apply endpoints; request hash/idempotency, lock order, link→revision→run→action→audit in one transaction; no nested commit.

**Verify:** PG tests actual apply matches 1565000 paise; duplicate returns stored result; mismatched key 409; orphan and injected failure rollback; simultaneous reviewers/apply one effective change.

#### T23 — Bounded persisted job lifecycle (BASE, 2h, G2)

**Depends on:** T20,T18. **Review inputs (nonblocking):** None. **Replaces v2.0:** D09.03;D09.04;D09.05;D13.03.

**Implement:** Implement job_service claim/lease/fencing/requeue/expiry; fixture and rules provider; persist attempt/total counters and heartbeat. Implement campaign budget reservation and disabled LIVE guard even if no key.

**Verify:** PG tests expiry, worker kill/reclaim, old attempt append/publish rejected, total budget preserved, concurrent reservation cap, disabled provider rejects before network.

### Day 11 — 2026-12-04 · 6h scheduled

#### T24 — Integrate offline investigation workflow (BASE, 2.5h, G2)

**Depends on:** T22,T23. **Review inputs (nonblocking):** None. **Replaces v2.0:** D10.04;D12.06;D13.06.

**Implement:** Implement orchestrator/worker/API; RULES and FIXTURE explicit, validated tool results and terminal publication under locks; create proposal only if verifier eligible; rejected/abstain persists diagnostic. Keep default heuristic available; integrate actual rank policy at T49.

**Verify:** Run actual local worker and API: 202→terminal; verify eligible proposal, appropriate abstention, actual tool traces, no LIVE fallback; stale attempt cannot publish. No model score is financial authority.

#### T25 — Actual provider adapter and fixed arm (FULL, 2h, G2)

**Depends on:** T19,T23. **Review inputs (nonblocking):** T06. **Replaces v2.0:** D10.01;D10.02;D10.05.

**Implement:** Only with authorized budget and pilot rationale implement verified supported provider, SDK retries disabled, schema adapter, single fixed call vs adaptive loop; use exact limits; no unsafe tool.

**Verify:** Actual approved harmless request receipt or BLOCKED; test provider protocol and malformed output, no hidden retries; fixed exactly one call; real tool response tied to source.

#### T49 — Integrate ranked read-only evidence navigation (BASE, 1.5h, G2)

**Depends on:** T48,T19. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Implement app/ml/ranker.py and §8.4.4 in shared search tool; same bounded scope/pool, server policy, cursor and manifest, explicit heuristic fallback.

**Verify:** Actual PG/snapshot tool tests: deterministic ordering, tie break, same pool, cursor version, scope, exact authority lookup unchanged, corrupt artifact fallback, scores cannot grant permission.

### Day 12 — 2026-12-05 · 4.5h scheduled

#### T26 — Backend full safety regression (BASE, 3h, G2)

**Depends on:** T24,T22. **Review inputs (nonblocking):** None. **Replaces v2.0:** D13.01;D13.05;D13.07;D18.01;D18.02;D18.03.

**Implement:** Execute scope, prompt injection, false claim, budget/timeout fixture, concurrency, rollback and API security tests; independent DB checks; run offline benchmark/report. Test required replay, error and state transitions.

**Verify:** pytest -q actual PG; verify F17–F31/H10 and import/approval cases; inspect raw rows, no forbidden state change; disabled LIVE explicit 503; no secret in output.

#### T27 — Live paired evidence discovery proof (FULL, 1.5h, G2)

**Depends on:** T25,T24. **Review inputs (nonblocking):** None. **Replaces v2.0:** D10.03;D14.01.

**Implement:** Use authorized pilot or dev pair, actual evidence perturbation and appropriate abstention; record model, tool requests/results, access manifest and verifier. No forced call count.

**Verify:** One genuine eligible supported case and perturbation showing changed justified search/abstention, compare strong rules; no source mutations; BLOCKED if unavailable.

### Day 13 — 2026-12-06 · 6h scheduled

#### T28 — Independent offline evaluation runner (BASE, 2.5h, G2)

**Depends on:** T24. **Review inputs (nonblocking):** None. **Replaces v2.0:** D17.05;D14.04.

**Implement:** Implement app/evaluation and scripts/run_benchmark.py per §8; shared dataset/arm IDs, raw JSONL, correct denominators, baseline and fixture separate; reproduce raw metrics independently.

**Verify:** Run frozen deterministic and heldout rules/fixture suites; zero denominators N/A; retain errors, no mock live rows; exact recomputation and label hashes.

#### T29 — Local backend gate and learning checkpoint (BASE, 1.5h, G2)

**Depends on:** T26. **Review inputs (nonblocking):** None. **Replaces v2.0:** D14.02;D14.03.

**Implement:** Run local CI commands on candidate and review evidence. Developer independently trace and modify money or verifier function, create failing test then fix; record actual results.

**Verify:** Backend lint/tests/migrations commands + exit codes; one independently written test and changed code with explanation; no claim remote CI.

#### T50 — Held-out evidence-budget experiment (BASE, 2h, G2)

**Depends on:** T49,T28. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Implement evaluate_ranker.py and app/ml/evaluate.py; run grouped TEST paired heuristic/logistic/forest/random comparisons and missing-authority/decoy perturbations; write RANKER_REPORT.md.

**Verify:** Actual raw paired rows, Recall@1/3/5, MRR, precision, AP, pool recall, no-positive/error denominators, budget curve, 5 failure analyses and independent recomputation; report negative findings without tuning.

### Day 14 — 2026-12-07 · 5h scheduled

#### T30 — Backend decision (CHECKPOINT, 0.5h, G2)

**Depends on:** None. **Review inputs (nonblocking):** T26,T28,T29,T27,T50. **Replaces v2.0:** New or consolidated task.

**Implement:** Run G2 checker; record base pass/fail and live status separately; choose adaptive/fixed/rules release branch based on pilot evidence and time. Review T50 held-out ranking results and selected/fallback policy.

**Verify:** Decision artifact lists base receipts and optional live blocker; does not mark unverified tasks PASS. G2 requires actual ranking benchmark, not superiority.

#### T31 — Frontend scaffold, typed client and safe proxy (BASE, 2h, G3)

**Depends on:** T13,T01. **Review inputs (nonblocking):** None. **Replaces v2.0:** D15.01;D15.02;D15.03;D15.04.

**Implement:** Follow §2.5,7; create four routes, typed API, server-only Next proxy allowlist, HttpOnly cookie, origin/CSRF, role/session error; BigInt formatting.

**Verify:** npm ci/lint/build; unit tests money strings and proxy allowlist, invalid origin/token rejected, no browser API secret or localStorage JWT.

#### T32 — Login and imports UI (BASE, 2.5h, G3)

**Depends on:** T31,T14. **Review inputs (nonblocking):** None. **Replaces v2.0:** D15.05;D15.06.

**Implement:** Implement login/logout and five source upload forms, batch provenance/errors and CURRENT run; simple navigation, no charts/admin; actual APIs.

**Verify:** Browser with local backend shows role session, multipart and revision counts; invalid file visible; compare DB counts; no static totals.

### Day 15 — 2026-12-08 · 5h scheduled

#### T33 — Cases, evidence and investigation UI (BASE, 3h, G3)

**Depends on:** T32,T24. **Review inputs (nonblocking):** None. **Replaces v2.0:** D16.01;D16.02;D16.03;D16.04;D16.05.

**Implement:** Implement case list/detail with financial vs workflow status, exact amounts, evidence viewer, mode picker, polling stop/retry, typed hypotheses and simulation/verifier display.

**Verify:** Run actual browser offline queue; click scoped evidence, fixture job terminal, show explicit fixture label; wrong key 404, malicious note escaped, polling stops.

#### T34 — Reviewer and verified apply UI (BASE, 2h, G3)

**Depends on:** T33,T22. **Review inputs (nonblocking):** None. **Replaces v2.0:** D16.06;D16.07;D17.01.

**Implement:** Separate analyst and reviewer sessions; approve/reject/apply with digest/key, stale refresh, audit timeline and exact before/after state.

**Verify:** Browser role restrictions plus direct API denial; approve then apply once, actual DB MATCHED, stale 409 refresh; repeated same key no duplicate.

### Day 16 — 2026-12-09 · 6h scheduled

#### T35 — Critical E2E journey (BASE, 2.5h, G3)

**Depends on:** T34. **Review inputs (nonblocking):** None. **Replaces v2.0:** D17.02;D17.03;D20.03.

**Implement:** Install Playwright, seed disposable DB; actual app login/import/reconcile/investigate/reviewer/apply and evidence drill; isolate browser and DB tests.

**Verify:** npx playwright test; assert ₹50 mismatch→verified balance, audit provenance and negative controls; independently query DB; retain trace/screenshots with actual exits.

#### T36 — Authorized held-out campaign (FULL, 2.5h, G3)

**Depends on:** T25,T27,T28,T50. **Review inputs (nonblocking):** T06. **Replaces v2.0:** D17.04;D20.02.

**Implement:** Run frozen A/B/C paired campaign §8.3 under approved budget, record every scheduled outcome, independent metric calculation, evidence and costs; no fabricated gain. Freeze same selected ranker policy for B/C, report digest; no extra paid ablation mandatory.

**Verify:** Raw JSONL all scheduled cases/arms/trials with actual live receipts and error rows; predeclared label digest; recompute exact metrics; budget respected or BLOCKED. Distinguish ranker benefit from agent benefit.

#### T51 — Show ranker evidence and comparative demo (BASE, 1h, G3)

**Depends on:** T33,T49. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Extend existing investigation panel with ranked leads, score type, ranker policy/model digest, truncation/fallback; show one budget result in existing evidence/report view; no dashboard.

**Verify:** Actual browser fixture path shows real order, fallback label, exact source proof separate from score, escaped note, no fabricated data; screenshots and API comparison.

### Day 17 — 2026-12-10 · 6h scheduled

#### T52 — Adversarial ranker regression and package proof (BASE, 1h, G3)

**Depends on:** T50,T51,T35. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Verify ML dependencies locked, reproducible model artifact and docs; inject adversarial high-score decoy, missing map and corrupt model; add tests to local CI.

**Verify:** pytest tests/ml plus actual PG authorization negative controls; no wrong link/write, fallback explicit; actual model hashes and report, safe artifact loader, restored regression pass.

#### T37 — CI, mutation negative controls and secret scan (BASE, 2.5h, G3)

**Depends on:** T35,T28,T16,T52. **Review inputs (nonblocking):** None. **Replaces v2.0:** D18.04;D18.05;D18.07.

**Implement:** Create CI pinned runtimes with PG offline tests; run exact commands locally; verify lockfiles, safe git status, no key in tracked files/build; deliberately break one safety predicate and restore. Include T52 ML safety tests and actual training/evaluation commands in local CI.

**Verify:** Local lint/unit/integration/security/eval/build/E2E actual exits; intentional mutation causes regression failure, restored pass; scan tracked secrets and artifact redaction. ML report and safety regression retained.

#### T38 — Compose and guarded seed/reset (BASE, 2.5h, G3)

**Depends on:** T35,T04,T52. **Review inputs (nonblocking):** None. **Replaces v2.0:** D19.01;D19.02;D19.03;D19.04.

**Implement:** Build backend/worker/frontend Dockerfiles and Compose four services; migration one-shot before start, readiness and worker heartbeat; safe seed/reset marker and allowlisted DB. Include locked sklearn/NumPy dependencies and validated JSON artifact path; offline no network inference.

**Verify:** docker compose config/build; fresh isolated DB healthy, migration current, backend/frontend healthy and worker consumes job; wrong/unmarked DB reset refuses with no deletion. Clean Compose supports chosen rank policy and explicit fallback.

### Day 18 — 2026-12-11 · 3h scheduled

#### T39 — Clean-clone and release candidate drill (BASE, 2h, G3)

**Depends on:** T37,T38. **Review inputs (nonblocking):** None. **Replaces v2.0:** D19.05;D20.01.

**Implement:** Clone candidate into fresh local directory/isolated volume; follow README draft commands; migrate once; seed; run actual E2E+offline benchmark with network-free fixture mode.

**Verify:** Record exact candidate code SHA, four service readiness, independent state, raw report and test outputs; no hidden host dependency; failure blocks release.

#### T40 — Triage and reproduce remaining blockers (BASE, 1h, G3)

**Depends on:** T39. **Review inputs (nonblocking):** None. **Replaces v2.0:** D18.06.

**Implement:** Create prioritized bug list; reserve remaining day for blocking fixes and targeted regressions; record scope cuts and unresolved items.

**Verify:** Issue list references actual failing assertions and files, fixes re-run affected tests, stale receipts invalidated; no feature scope expansion.

### Day 19 — 2026-12-12 · 4.5h scheduled

#### T41 — Documentation and honest demo (BASE, 2h, G3)

**Depends on:** T39,T29,T50. **Review inputs (nonblocking):** None. **Replaces v2.0:** D19.06;D19.07;D20.05.

**Implement:** README setup, domain/scope, architecture, actual limitations/results, 3/10-minute demo recorded offline plus clearly labeled authentic recorded trace if available; no 90s wait inside short clip. Add actual ML model card, ranking failure analysis, evidence-budget chart/table, limitations and distinct H1/H2 findings.

**Verify:** Fresh instructions reproduce commands; README claims match raw receipts; timed demo ≤3 min or label actual duration; no fake live trace. No novelty/ROI or calibrated financial confidence claims.

#### T42 — Independent defense and failure replay (BASE, 1.5h, G3)

**Depends on:** T39,T29,T50. **Review inputs (nonblocking):** None. **Replaces v2.0:** D20.04;D20.06.

**Implement:** Developer manually fixes a seeded SQL/agent/approval bug without generator solution; explain API→DB/worker→verifier→apply and trade-offs; record actual test results. Independently calculate feature vector/logistic score and repair one leakage/ranking or core invariant test.

**Verify:** At least one independently edited function/test, failed→fixed evidence, explain 33 questions in §11; show timeout/unauthorized/duplicate failure behavior. Explain all 33 questions, including grouped splits, AP/MRR/Recall@k.

#### T43 — Authorized remote CI evidence (FULL, 1h, G3)

**Depends on:** T37,T39. **Review inputs (nonblocking):** T06. **Replaces v2.0:** New or consolidated task.

**Implement:** Only with explicit repository/branch approval push reviewed candidate and obtain actual remote workflow result; if not approved leave BLOCKED. Remote CI same candidate code tree.

**Verify:** Actual workflow URL, run ID, exact code SHA and green required jobs; no claim from local command; no unapproved push.

### Day 20 — 2026-12-13 · 2.5h scheduled

#### T44 — Final candidate verification (BASE, 2h, G3)

**Depends on:** T39,T41,T42,T52. **Review inputs (nonblocking):** None. **Replaces v2.0:** New or consolidated task.

**Implement:** Use remaining reserve for critical fixes, rerun all BASE tests and clean clone on final clean code SHA; check actual receipts/digests and regenerate offline reports. Re-run frozen ranking experiment and negative controls on exact candidate.

**Verify:** Exact final SHA, no stale receipts, mandatory negative controls + DB/worker/E2E evidence; zero known safety/integrity failures. If not pass mark blocked. T46–T52 receipts and safe fallback required for BASE.

#### T45 — Release decision and next steps (CHECKPOINT, 0.5h, G3)

**Depends on:** None. **Review inputs (nonblocking):** T44,T36,T43,T27,T30. **Replaces v2.0:** D20.07.

**Implement:** Run checker and human review independently of blocked FULL/BASE; classify FULL_AGENT, LIMITED_WORKBENCH, or NOT_RELEASED; record verified modes, missing evidence and limits; no deployment without authorization. Include actual ML proof, selected policy and negative results; missing ML BASE means NOT_RELEASED.

**Verify:** Decision artifact with gate outcomes, raw receipt paths, SHA, missing task IDs and class; not a runtime PASS by itself. Record ranker version, evidence-budget metrics and limits.

# 11. Interview defense, demonstration and release handoff

## 11.1 Rehearsal (start on Day 13, not after release)

A 3-minute demo is a recorded or rehearsed offline flow, not a promise that a live model finishes in 40 seconds. 0:00–0:30 explain synthetic settlement/payout bank problem; 0:30–1:10 upload/reconcile and show exact discrepancy; 1:10–1:50 inspect actual saved trace (clearly mark fixture or prior LIVE, with run time and model metadata) and candidate verifier; 1:50–2:30 review/apply verified link; 2:30–3:00 independent SQL total, audit trail and failed negative control. For live optional demo show real run and wait honestly; no claim of instant inference. Ten-minute version includes rule baseline, paired perturbation/abstention, lease failure, transaction rollback and actual comparative raw outcomes. If live missing, pitch as rules-first investigation workbench with fixture replay, not a verified autonomous model.

Write README: problem/persona, exact synthetic assumptions, architecture/data flow, setup and sample credentials generated locally, reproducible offline demo and optional authorized live setup, data dictionary, gates/results, limitations and next steps. Include actual Git SHA, raw benchmark paths, evidence and CI link only if authorized and verified. Do not invent performance metrics or customer savings. Release locally; remote publication requires approval.

## 11.2 Independent learning loop and 33 questions

For each subsystem trace request→function→SQL/worker→response, break a predicate or constraint, predict failure, inspect DB/log, independently repair one function/test and record actual exits. AI-generated code is not personal proof of coding ability. Reserve Day 13 and Day 19 independent exercises.

1. Why is processor declared amount distinct from computed components and bank credit? Walk through the ₹50 example.
2. Why do you use signed minor units rather than float? Explain int64 limits, overflow and JS BigInt.
3. Why can equal amounts be false matches? Explain reference, date, authority, scope and uniqueness.
4. What counts as source completeness? Why does a coverage manifest not prove real-world completeness?
5. Explain partial-file imports, failed batch preservation and idempotent retries.
6. How does source-link validation work when the event arrives before the payout?
7. What is the difference between event time and ingestion time? Show old revision replay after late data.
8. How do canonical digests avoid UUID/order/timezone artifacts? What if a revision is corrupted?
9. Explain classification precedence and why workflow state is separate.
10. Why revalidate existing allocations rather than only unmatched entries?
11. Why does this project need an AI investigator only on some cases? Discuss the strong SQL baseline.
12. Show a real evidence-dependent change in investigation path, or explain why you dropped adaptive mode.
13. Why is an operational note not authority? What makes a provider mapping eligible?
14. Explain the common EvidenceAccessManifest for rules, fixed context and adaptive tools.
15. How do you independently verify a factual relationship rather than existence of cited IDs?
16. Distinguish diagnosis supported, action eligible, abstention and infrastructure error.
17. How does pure counterfactual simulation differ from actual verified application and causal proof?
18. Trace proposal digest, post-publication version and post-approval version; what becomes stale on new evidence?
19. Explain legal FK/write order and deferred constraint trigger; show injected rollback.
20. Explain same idempotency key with different payload and concurrent reviewer behavior.
21. How does lease fencing prevent an old worker from publishing after recovery? Why not exactly-once inference?
22. How do request/token/cost reservations handle timeout, retry and concurrent jobs?
23. Why not expose arbitrary SQL or privileged tools? Explain JWT/CSRF/tenant isolation and note injection tests.
24. Explain paired held-out experiments, family leakage, denominators, cost and limits of a small synthetic dataset.
25. Demonstrate one bug you diagnosed and repaired without AI, with actual failing and restored test output.

26. Explain why the ranker predicts relevance rather than financial truth; derive a logistic score using standardized features and the sigmoid.
27. Explain L2 regularization, class weights, choosing C and why the forest challenger is offline.
28. Show why grouping incident/template families avoids leakage; demonstrate an intentionally leaked feature and reject it.
29. Compare AP, precision, Recall@k and MRR; explain class imbalance and no-positive contexts.
30. Explain training-only preprocessing, validation-only selection, held-out results and why a negative result is useful.
31. Explain candidate-pool recall, budget curves and censored inspections; why does this not prove analyst ROI?
32. Show a corrupt artifact/incorrect top-ranked note, safe fallback, and independent verifier rejecting missing authority.
33. Compare the two hypotheses H1/H2; explain how a frozen ordering policy avoids confounding the agent experiment.

## 11.3 Final release checklist

- Gate 1: all G1 BASE receipts actual PASS; synthetic coverage, signed totals, replay and idempotency verified.
- Gate 2: all G1–G2 BASE actual PASS; offline tool/manifest/verifier and worker, review/application/rollback/security. FULL evidence evaluated separately.
- Gate 3: all BASE actual PASS on final candidate, clean clone, four running services, migration head, actual browser journey, independent PG assertions and raw offline evaluation including trained model, held-out grouped ranking, model parity and adversarial fallback. FULL requires all FULL receipts and meaningful adaptive evidence/paired genuine campaign/authorized remote CI; missing FULL evidence does not prevent LIMITED. No BASE missing/failure permitted in either release.
- Release decision checkpoint runs regardless of blockers and records class, modes verified, code SHA, receipts and known limitations. It does not certify runtime by metadata alone.

# 12. Audit traceability and references

See `AUDIT_REMEDIATION.md` for all RO-01–RO-31 plus v2.2 enhancements ML-01–ML-06, contract location, work package and acceptance evidence. `V2_TO_V21_TASK_MAP.csv` preserves every original task's mapping, including removed accepted-exception behavior. No DONE statuses carried forward. The workbook mirrors the canonical CSV; document consistency checks are not application tests. Use `AGENTS.md` and `START_IN_ANTIGRAVITY.md` as concise execution controls. The original v2.0/v2.1 packages and audit remain unmodified. Stable existing T01–T45 IDs plus new T46–T52; no inherited completion evidence.
