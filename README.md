<div align="center">

# ReconcileOps

**Financial reconciliation with deterministic verification and controlled AI-assisted investigation.**

A full-stack reconciliation workbench for payment operations, exception investigation, and auditable financial corrections.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Status](https://img.shields.io/badge/Status-Development-yellow)

[Overview](#overview) · [Features](#features) · [Architecture](#architecture) · [Evaluation](#evaluation) · [Getting started](#getting-started) · [Documentation](#documentation)

</div>

## Overview

Payment reconciliation requires more than comparing two totals. A payout can appear balanced while containing missing transactions, incorrect references, duplicate bank credits, or events outside the applicable settlement window. Investigating these discrepancies requires connecting evidence across fragmented financial and operational records without compromising accounting integrity.

ReconcileOps addresses this problem through three complementary layers:

- **Deterministic reconciliation** — validates source coverage, monetary amounts, references, currency, settlement cutoffs, and bank-credit uniqueness before classifying a payout.
- **Evidence-assisted investigation** — retrieves scoped evidence, ranks operational notes, and generates structured correction proposals through rules-based or scripted offline investigation.
- **Controlled resolution** — independently verifies and simulates each proposed correction, requires approval from a separate reviewer, and applies authorized changes atomically with an audit trail.

The system deliberately separates probabilistic evidence discovery from authoritative financial decisions.

> [!IMPORTANT]
> ReconcileOps is a development-stage engineering workbench using synthetic data. The current candidate is `NOT_RELEASED`. Live LLM execution is disabled; no external funds are moved, and no real customer data is required or supported for this demonstration.

## Features

| Capability | Description |
| --- | --- |
| Payout reconciliation | Compare transaction components, declared processor payouts and bank credits using explicit financial invariants. |
| Exception management | Investigate unresolved discrepancies through scoped cases and a structured workflow. |
| Evidence discovery | Search permitted operational records through typed, read-only tools; preserve source provenance. |
| Evidence ranking | Compare heuristic ordering with logistic regression and random forest for budget-limited note inspection. |
| Financial verification | Validate proposed event links independently and simulate their effect before application. |
| Maker–checker approval | Separate analyst and reviewer responsibilities; prevent self-approval. |
| Atomic correction | Commit authorized links, revisions, reconciliation outcomes and audit records together. |
| Historical replay | Preserve immutable source facts and revision-aware reconciliation for reproducible investigation. |
| Background processing | Persist investigation jobs in PostgreSQL with lease and fencing controls. |
| Security controls | Enforce scoped authorization, idempotency, stale-state checks, evidence isolation and guarded reset operations. |

## How it works

```mermaid
flowchart TD
    A[Import financial source records] --> B[Deterministic reconciliation]
    B --> C{Financial invariants satisfied?}
    C -->|Yes| D[Matched payout]
    C -->|No| E[Exception case]
    E --> F[Scoped evidence investigation]
    F --> G{Supported correction?}
    G -->|No| H[Abstain / retain exception]
    G -->|Yes| I[Independent verifier and simulator]
    I --> J{Verification passes?}
    J -->|No| H
    J -->|Yes| K[Analyst proposal and separate reviewer approval]
    K --> L{Approved?}
    L -->|No| H
    L -->|Yes| M[Transactional revalidation and apply]
    M --> N[New revision and reconciliation result]
    N --> O[Audit history and replay]
```

### Example reconciliation

The following is an illustrative synthetic scenario, not a measured benchmark.

| Financial component | Amount |
| --- | ---: |
| Gross payments | ₹20,000.00 |
| Refunds | −₹3,500.00 |
| Processing fees | −₹650.00 |
| Recorded net payout | ₹15,850.00 |
| Declared payout | ₹15,650.00 |
| Bank credit | ₹15,650.00 |
| Unexplained difference | ₹200.00 |

The recorded components disagree with the declared payout and bank credit. If authoritative evidence establishes that an existing ₹200 debit adjustment belongs to this payout, the system can propose linking that event. The independent verifier checks the link and its simulated financial effect. A separate reviewer must approve it before the system revalidates and applies the correction.

A matching total alone is insufficient: all other reconciliation invariants must also pass.

## Architecture

See the [source-derived architecture, data dictionary and evidence-budget results](docs/architecture/WORKBENCH.md) for actual interfaces and persisted state.

```mermaid
flowchart LR
    U[Analyst / Reviewer] --> FE[Next.js workbench]
    FE --> API[FastAPI]
    API --> S[Application services]
    S --> D[Financial domain engine]
    S --> DB[(PostgreSQL 16)]
    D --> V[Verifier and simulator]
    D --> DB
    W[Investigation worker] --> DB
    W --> E[Scoped evidence tools]
    W --> R[Evidence ranker]
    E --> DB
    R --> A[Heuristic / JSON model artifact]
```

| Component | Technology | Responsibility |
| --- | --- | --- |
| Frontend | Next.js, TypeScript | Analyst and reviewer workflows, case views, evidence inspection |
| Backend | Python 3.12, FastAPI | API, authentication, application services and business logic |
| Persistence | PostgreSQL 16, SQLAlchemy, Alembic | Source facts, jobs, revisions, approvals, audit records and migrations |
| Investigation | Typed Python tools, offline fixture, Gemini & Groq adapters | Scoped evidence retrieval, mock-verified `FIXED_LIVE`/`AGENT_LIVE` loops, and structured proposals (live API disabled by default) |
| Machine learning | scikit-learn, numeric JSON artifacts | Evidence relevance ranking and reproducible evaluation |
| Infrastructure | Docker Compose, GitHub Actions | Isolated execution, integration tests and verification pipelines |

### Financial integrity and security

- All monetary calculations use signed integer paise with validated bounds; API monetary representations avoid floating-point arithmetic.
- Source facts are immutable and reconciliation history is revision-aware, separating business time from knowledge time.
- Financial classification is derived from the reconciliation engine, not directly assigned by users or investigation agents.
- Investigation tools are read-only and scoped to permitted evidence. Ranking scores cannot establish financial authority.
- The supported correction is `LINK_EXISTING_EVENT`; it does not create or transfer external money.
- Authorization, proposal freshness and financial invariants are checked again during transactional application.
- Live provider execution requires explicit authorization and bounded request, token, tool, time and cost controls. Actual live provider transport remains unverified and disabled.

## Evaluation

### Evidence ranking

Operational notes are useful leads but not authoritative accounting records. ReconcileOps evaluates whether a supervised model can improve the ordering of these notes within a limited inspection budget.

The frozen synthetic corpus contains **120 contexts, 1,076 candidate pairs and 100 positive labels**, with six template families separated across training, validation and test splits. The experimental logistic model uses eight visible-evidence features, standardized inputs and L2 regularization; a shallow random forest serves as an offline challenger.

| Held-out TEST metric | Heuristic | Logistic regression | Random forest | Random baseline |
| --- | ---: | ---: | ---: | ---: |
| Recall@1 | 31.67% | 46.67% | 5.00% | 0.00% |
| Recall@3 | 80.00% | 96.67% | 31.67% | 21.67% |
| Recall@5 | 100.00% | 100.00% | 85.00% | 46.67% |
| MRR | 0.6000 | 0.7306 | 0.3364 | 0.2439 |
| AP (scored pool) | 0.2522 | 0.5709 | 0.1427 | 0.0887 |

Across the 30 positive TEST contexts (10 no-positive contexts are tracked separately without fabricated recall), budget-limited retrieval (`k = 1, 3, 5`) gave:
- **Heuristic (runtime default)**: `20 / 4 / 0` censored failures at `k = 1 / 3 / 5`, `26/30` positive contexts reached at `k = 3`, mean `1.85` inspections among budget-3 successes (`2.13` at `k = 5`).
- **Logistic regression**: `15 / 1 / 0` censored failures at `k = 1 / 3 / 5`, `29/30` positive contexts reached at `k = 3`, mean `1.55` inspections among budget-3 successes (`1.63` at `k = 5`).

The logistic model achieved higher observed test retrieval metrics, including a 16.67-percentage-point improvement in Recall@3. However, both heuristic and logistic ranking achieved 75.00% validation Recall@3 (MRR `0.6452` vs `0.6655`), so the logistic model did not satisfy the predetermined `>= 0.03` validation Recall@3 improvement threshold. **The heuristic remains the selected runtime default**, and test results were not used to override model selection.

**Failure analysis and H1 vs H2 separation:**
- Five concrete budget-3 TEST misses are documented in `docs/evaluation/RANKER_REPORT.md` (`RK-AM-008`, `RK-AM-015`, `RK-AM-019`, `RK-IC-002` under `HEURISTIC`; `RK-AM-011` under `LOGISTIC`), showing both displaced second positives and complete budget-3 misses where negative notes scored `0.5057–0.5794`. High navigation scores never confer accounting authority.
- **H1 (retrieval relevance)**: learned ranking improved observed held-out TEST retrieval metrics in this small synthetic corpus, but failed the validation selection criterion (`NOT_SELECTED`).
- **H2 (adaptive live agent benefit)**: remains **untested** because live provider execution (`T25`, `T27`, `T36`) is disabled and authorization-blocked.

The experimental logistic artifact is stored as strict numeric JSON rather than executable pickle. On the original Linux CI build (`T48`, `bfa8ad4`), reproduction was byte-identical with zero score deviation over 718 train/validation pairs (`2.78e-16` sklearn/JSON parity); in the local Windows Docker clean-clone verification (`T52`, `32516b8`), numerical reproduction passed well within the `1e-8` criterion (`max_learned_score_delta = 1.94e-14`, `byte_identical_ranker = false`), leaving the frozen `ranker-v1` artifact (`4d241687...`) and `HEURISTIC` runtime default unchanged. Missing or invalid model artifacts explicitly fall back to heuristic ordering.

See the [model card](docs/evaluation/MODEL_CARD.md), [ranking report](docs/evaluation/RANKER_REPORT.md), and [evidence-budget table](docs/architecture/WORKBENCH.md#evidence-budget-frozen-ranking-test) for full methodology, metrics, failures and limitations.

### Offline financial investigation

| Metric | Rules-based | Scripted fixture |
| --- | ---: | ---: |
| Initial held-out financial classification | 12/12 | 12/12 |
| Initial valid correction proposals | 0/6 | 0/6 |
| Corrected same-case regression: valid proposals | 6/6 | 6/6 |
| Corrected same-case regression: appropriate abstentions | 6/6 | 6/6 |

The initial negative outcome (`OFFLINE_HELDOUT_V1.md`) is retained unchanged. The corrected regression (`T28`) followed a documented provider-map contract interpretation (`docs/audit/PROVIDER_MAP_COMPATIBILITY.md`) and used the same exposed cases with unchanged labels. It is not independent generalization evidence or proof of live adaptive AI performance.

[Initial held-out evaluation](docs/evaluation/OFFLINE_HELDOUT_V1.md) · [Corrected regression](docs/evaluation/OFFLINE_REGRESSION_RECONCILIATION.md)

### Engineering verification

Local clean-clone candidate evidence as of December 2, 2026 (CP109 runtime candidate `51fa5eb2daffdbeba0f7a85419a70be1e96c0316`, receipt/ledger commit `56e8920634c099253fb4c350f54e1f803f562584`):

| Verification | Recorded result |
| --- | --- |
| Machine & LF checkout preflight (`T01`) | Passed exit `0` (`check_machine_containerized.ps1 -InstallUvInContainer`; Git `2.49.0`, Node `v24.20.0`, npm `11.19.0`, Docker `29.9.2`, Compose `v5.6.1`, `python:3.12-slim` + `uv 0.13.10`) |
| PostgreSQL-backed financial, live-mock & ML regression | **`351` pytest passed** (`7` non-failing warnings; includes mock-HTTP Gemini/Groq adapters, `FIXED_LIVE`/`AGENT_LIVE` under restored `24,000`-token per-job budget & context compaction, and three-arm `RULES`/`FIXED_LIVE`/`AGENT_LIVE` §8.3 benchmark mock tests), Ruff `All checks passed!`, `F02` reversed-sign mutation FAIL→restored PASS, `27` DEV executed cases (`tp=6, fn=0, fp=0, tn=8`), `6/6` offline paired valid proposals and `6/6` abstentions per arm, numerical model reproduction PASS (`1.94e-14`, `HEURISTIC`), `40`-context ranking verification |
| Four-service Compose & browser integration (`T37`/`T39`) | `local_full_ci.ps1` exited `0` on port `3100` (`drill-verdict.txt = PASS`): `api`, `db`, `frontend`, `worker` healthy, migration `0008_reset_scope`, worker `--healthcheck` PASS, `4/4` frontend unit tests, lint/build, `0` high+ `npm audit` vulnerabilities, `4/4` Chromium journeys, independent SQL (`5` imports, `4` links, `1` approval, `1` applied action, `1565000` paise PASS) and rejection/stale negative controls PASS |
| Secret & build artifact scan (`T37`) | `scripts/scan_secrets.py --build frontend/.next` scanned `1,108` files with `0` findings (`exit 0`); `tests/security/test_scan_secrets.py` `5/5` OK |
| Blueprint & strict task receipt audit | `check_blueprint_contract.py` PASS (`52` tasks, `101.5` planned hours, v2.2-A1 hashes unchanged); `audit_receipts.py` verified **40/40** direct recorded PASS receipts (`G1`: `0` BASE / `0` FULL blockers; `G2`: `1` BASE `T29` / `2` FULL `T25, T27`; `G3`: `4` BASE `T29, T41, T42, T44` / `4` FULL `T25, T27, T36, T43`), plus `3` completed checkpoint decisions (`T06`, `T17`, `T30`) and `9` open/blocked tasks (`84.24%` PASS-only / `85.71%` incl. decisions) |
| Live evaluation & release acceptance | **`NOT_RELEASED`**; actual live LLM evaluation (`T25`, `T27`, `T36`) remains `BLOCKED` pending API key & budget authorization (mock-verified only, zero external API calls); human-dependent BASE gates (`T29`, `T41`, `T42`, `T44`, `T45`) and remote CI (`T43`) remain open |

See [Gemini activation guide](docs/GEMINI_ACTIVATION_GUIDE.md), [operational runbook](docs/OPERATIONAL_RUNBOOK.md), and [unseen evaluation protocol](docs/evaluation/UNSEEN_EVALUATION_PROTOCOL.md) for activation and live benchmark commands. Historical remote CI reference: `29/29` GitHub Actions workflows succeeded on historical candidates [`ea57c8dcc1a9c5c7afedb4427301982522c3862d`](https://github.com/karthik-009g/ReconcileOps/actions/runs/46490473446) (Nov 30, 2026) and `146084e` / `2318e5d` (Dec 1, 2026). See the [status log](docs/STATUS.md) and [GitHub Actions](https://github.com/karthik-009g/ReconcileOps/actions).

## Getting started

The complete workbench is currently on the `engineering/controlled-resolution` development branch. The default branch does not yet contain the entire candidate.

### Prerequisites

Git, Docker Desktop with Compose, a running Docker daemon, and port `3000` free. The full local clean-clone drill requires **Node.js `v24.20.0`** and npm (enforced by `scripts/local_full_ci.ps1`). The optional native demo-seeding commands and read-only verification scripts use Python 3.12 and [uv](https://docs.astral.sh/uv/) (for `seed_demo`) or a host Python 3 interpreter (standard-library only for `scan_secrets.py`, `check_blueprint_contract.py`, and `audit_receipts.py`).

### Run the synthetic workbench

On Windows, clone with `-c core.autocrlf=false` so checked-out files preserve canonical LF line endings matching the locked blueprint and receipt SHA-256 digests:

```powershell
git clone -c core.autocrlf=false --branch engineering/controlled-resolution https://github.com/karthik-009g/ReconcileOps.git
cd ReconcileOps
Copy-Item .env.example .env
```

Before starting the services, edit `.env` locally. Replace the sample database password and authentication secrets (`POSTGRES_PASSWORD`, `JWT_SECRET`, `CSRF_SECRET` — 32+ bytes recommended) with distinct random values, keep `DATABASE_URL` (host `localhost`) and `COMPOSE_DATABASE_URL` (host `db`) consistent with the selected password and database (`reconcileops_demo`), set `FRONTEND_ORIGIN=http://localhost:3000`, and leave `LIVE_ENABLED=false`. See the [Compose demo guide](docs/COMPOSE_DEMO.md) for required configuration.

```powershell
docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build --wait
```

Open **http://localhost:3000**. In this Compose overlay, `migrate` runs `alembic upgrade head` once before startup, `db`, `api`, `worker`, and `frontend` are the four steady services, and the API is internal to the Compose network.

To create synthetic analyst and reviewer identities and import the frozen `F02` demo dataset, set distinct local `DEMO_ANALYST_PASSWORD` and `DEMO_REVIEWER_PASSWORD` environment variables (at least 12 characters each), then run:

```powershell
cd backend
uv sync --locked
uv run --locked python -m scripts.seed_demo --import-demo
```

See the [demo guide](docs/COMPOSE_DEMO.md) for account setup and safe installation-bound reset procedures (`scripts/reset_demo.py`). Do not commit `.env` or use real payment data. Avoid `docker compose down -v` unless you explicitly intend to delete the associated volumes.

## Development and testing

On a clean LF Windows checkout (`-c core.autocrlf=false`) with Docker running, Node.js `v24.20.0`, and port `3000` free, run the preflight and isolated verification sequence from the repository root (consistent with `docs/CP83_OWNER_LOCAL_RUNBOOK.md`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_machine_containerized.ps1 -InstallUvInContainer
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1
python scripts/scan_secrets.py --build frontend/.next
python scripts/check_blueprint_contract.py
python scripts/audit_receipts.py --candidate (git rev-parse HEAD) --out "$env:TEMP\receipt-diagnostics.json"
```

The backend-only helper (`.\scripts\local_backend_ci.ps1`) or full drill (`.\scripts\local_full_ci.ps1`) runs locked Python 3.12 / `uv` inside Docker (no native Python/uv needed for the drill itself), exercises PostgreSQL migrations, `351` backend/ML/live-mock tests, the `F02` mutation control, offline evaluation, numerical model reproduction, four-service Compose readiness (port `3100` by default in `local_full_ci.ps1`), frontend lint/unit/build/`npm audit`, and all four Chromium E2E journeys with independent SQL verification. Each helper refuses a dirty checkout, writes logs/artifacts outside the checkout, stops only its own Compose project, and leaves ordinary demo volumes untouched. See [local verification](docs/LOCAL_VERIFICATION.md), [CP83 owner-local runbook](docs/CP83_OWNER_LOCAL_RUNBOOK.md), and [owner-local acceptance](docs/OWNER_LOCAL_ACCEPTANCE.md).

### Demonstration and worked trace

The offline demonstration walks through the frozen `F02` (`PO-1001`) synthetic case (`₹15,700.00` computed from `EV-1` `+₹17,000.00`, `EV-2` `−₹300.00`, `EV-3` `−₹1,000.00` vs `₹15,650.00` declared/bank `BK-1`, `−₹50.00` `AMOUNT_MISMATCH`), contrasts untrusted `NOTE-1` (escaped XSS payload, navigation relevance only under `HEURISTIC` budget 3) against authoritative `MAP-1` (`TYPED_PROVIDER_MAP`), demonstrates `AGENT_LIVE` refusal (`503 LIVE_DISABLED`), executes the `FIXTURE` worker investigation to link `EV-4` (`−₹50.00` reserve) via `LINK_EXISTING_EVENT`, enforces analyst self-approval denial (`403`), applies the verified link atomically as a separate reviewer (`MATCHED` / `RESOLVED_BY_ACTION`, `₹15,650.00` / `1565000` paise, idempotent replay), and verifies negative rejection and stale-revision (`409`) controls in PostgreSQL.

Authentic execution evidence includes a `7.88`-second unedited CI Chromium capture (Run `46448690746`, artifact `15393500852`, candidate `c22dd69`), a `94`-second 1920×1080 paused-frame captioned explanatory draft generated from those stills, and the `22.7`-second local four-journey Playwright execution on `32516b8` (`CP107`). See [demo evidence and scripts](docs/DEMO_CAPTURE.md) for the complete 3-minute and 10-minute presentation outlines, worked trace, and artifact hashes. `T41` remains `IN_PROGRESS` pending `T29` and owner-paced presentation review.

## Repository structure

```text
ReconcileOps/
├── backend/
│   ├── app/
│   │   ├── api/            # HTTP endpoints and authorization
│   │   ├── domain/         # Financial rules and simulation
│   │   ├── services/       # Reconciliation, approvals and jobs
│   │   ├── agent/          # Scoped evidence investigation
│   │   ├── ml/             # Ranking, features and training
│   │   └── evaluation/     # Benchmarks and metrics
│   ├── alembic/            # Database migrations
│   └── tests/              # Backend and ML regression tests
├── frontend/              # Next.js workbench and browser tests
├── datasets/              # Synthetic financial and ranking data
├── evaluation/            # Independent reference implementation
├── artifacts/             # Model artifacts and evaluation outputs
├── scripts/               # Verification and operational utilities
├── docs/                  # Design decisions, reports and evidence
├── .github/workflows/      # CI and verification pipelines
├── docker-compose.yml
└── docker-compose.app.yml
```

## Documentation

| Document | Description |
| --- | --- |
| [Workbench architecture](docs/architecture/WORKBENCH.md) | Source-derived boundaries, data dictionary and evidence-budget table |
| [Local demo](docs/COMPOSE_DEMO.md) | Run, seed and safely reset the synthetic workbench |
| [Demo scripts and trace](docs/DEMO_CAPTURE.md) | Worked `PO-1001` trace, 3/10-minute offline scripts and capture evidence |
| [Local verification](docs/LOCAL_VERIFICATION.md) | Windows LF clean-clone verification helpers and checklist |
| [Owner-local runbook](docs/CP83_OWNER_LOCAL_RUNBOOK.md) | Pinned-SHA console, secret scan and strict receipt commands |
| [Engineering blueprint](RECONCILEOPS_FROM_ZERO_TO_RELEASE.md) | Architecture, implementation scope and acceptance criteria |
| [Architecture decisions](docs/adr/) | Documented technical and financial design decisions |
| [Model card](docs/evaluation/MODEL_CARD.md) | Ranking features, data, model selection and safety constraints |
| [Ranking evaluation](docs/evaluation/RANKER_REPORT.md) | Offline ranking experiment and failure analysis |
| [Current status](docs/STATUS.md) | Candidate-specific verification and outstanding issues |
| [Acceptance ledger](TASK_LEDGER.csv) | Task-level evidence and release dependencies |
| [Remaining issues](docs/audit/T40_REMAINING_ISSUES.md) | Prioritized remaining blockers |
| [Independent review packet](docs/audit/T44_INDEPENDENT_REVIEW_PACKET.md) | Final human review worksheet (not completed) |

## Scope and limitations

Start with [README_FIRST.md](README_FIRST.md), [AGENTS.md](AGENTS.md), and [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md) for the locked scope and acceptance rules.

ReconcileOps currently targets synthetic INR payout reconciliation with one-to-one payout-to-bank matching and one supported internal correction action (`LINK_EXISTING_EVENT`). It is not a banking system, payment processor, or general ledger. Multi-currency settlements, external money movement, grouped bank matching, accepted-exception closure, and production deployment are outside the demonstrated scope.

The observed ranking metrics cannot be extrapolated to real-world analyst productivity, financial accuracy, or calibrated financial confidence; `HEURISTIC` remains the selected runtime default and `H2` (adaptive live investigation) remains untested. The current candidate is `NOT_RELEASED`:

- **Human-dependent BASE gates open**: `T29` (independent developer bug/test exercise, `NOT_STARTED`), `T41` (human explanatory presentation and `T29` dependency, `IN_PROGRESS`), `T42` (independent defense, 33 blueprint questions, manual feature/score calculation and test repair, `NOT_STARTED`), `T44` (final independent human semantic review and final-SHA verification, `NOT_STARTED`), and `T45` (release decision checkpoint, `NOT_STARTED`). (`T40` post-`T39` engineering triage is closed in CP108.)
- **Authorization-dependent FULL gates blocked**: `T25` (actual provider adapter), `T27` (live paired discovery proof), `T36` (authorized held-out live campaign), and `T43` (explicitly authorized push and remote CI on the final candidate).

## Author

**Karthik Gubba**

[GitHub](https://github.com/karthik-009g) · [LinkedIn](https://linkedin.com/in/gubba-karthik)


