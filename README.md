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
| Investigation | Typed Python tools, offline fixture provider | Scoped evidence retrieval and structured proposals |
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

| Held-out TEST metric | Heuristic | Logistic regression | Random forest |
| --- | ---: | ---: | ---: |
| Recall@1 | 31.67% | 46.67% | 5.00% |
| Recall@3 | 80.00% | 96.67% | 31.67% |
| Recall@5 | 100.00% | 100.00% | 85.00% |
| MRR | 0.6000 | 0.7306 | 0.3364 |
| AP | 0.2522 | 0.5709 | 0.1427 |

The logistic model achieved higher observed test retrieval metrics, including a 16.67-percentage-point improvement in Recall@3. However, both heuristic and logistic ranking achieved 75% validation Recall@3. The logistic model did not satisfy the predetermined validation improvement threshold, so **the heuristic remains the selected runtime default**. Test results were not used to override model selection.

The experimental logistic artifact is stored as strict numeric JSON rather than executable pickle. Its reproduction was byte-identical with zero observed score deviation over 718 train/validation pairs. Missing or invalid model artifacts explicitly fall back to heuristic ordering.

See the [model card](docs/evaluation/MODEL_CARD.md) and [ranking report](docs/evaluation/RANKER_REPORT.md) for methodology, metrics and limitations.

### Offline financial investigation

| Metric | Rules-based | Scripted fixture |
| --- | ---: | ---: |
| Initial held-out financial classification | 12/12 | 12/12 |
| Initial valid correction proposals | 0/6 | 0/6 |
| Corrected same-case regression: valid proposals | 6/6 | 6/6 |
| Corrected same-case regression: appropriate abstentions | 6/6 | 6/6 |

The initial negative outcome is retained. The corrected regression followed a documented source-map contract interpretation and used the same exposed cases. It is not independent generalization evidence or proof of live adaptive AI performance.

[Initial held-out evaluation](docs/evaluation/OFFLINE_HELDOUT_V1.md) · [Corrected regression](docs/evaluation/OFFLINE_REGRESSION_RECONCILIATION.md)

### Engineering verification

Recorded development-candidate evidence as of November 30, 2026:

| Verification | Recorded result |
| --- | --- |
| PostgreSQL-backed financial regression | 306 tests passed; 7–8 non-failing warnings across fresh runs ([CI execution](https://github.com/karthik-009g/ReconcileOps/actions/runs/46490473294)) |
| Browser integration | 4 journeys passed, including independent persisted SQL verification ([CI execution](https://github.com/karthik-009g/ReconcileOps/actions/runs/46448690746)) |
| Four-service Compose integration | Passed on an earlier candidate ([CI execution](https://github.com/karthik-009g/ReconcileOps/actions/runs/46186779868)) |
| Strict task evidence audit | 36/36 direct recorded PASS receipts verified ([CI execution](https://github.com/karthik-009g/ReconcileOps/actions/runs/46490473340)) |
| Release acceptance | Not released; local and independent review gates remain open |

All 29 workflows succeeded on candidate `ea57c8dcc1a9c5c7afedb4427301982522c3862d`, including the [remote clean-candidate drill](https://github.com/karthik-009g/ReconcileOps/actions/runs/46490473446). These are historical, candidate-specific synthetic results, not a claim that all checks are green on the latest branch head. See the [status log](docs/STATUS.md) and [GitHub Actions](https://github.com/karthik-009g/ReconcileOps/actions) for current execution details.

## Getting started

The complete workbench is currently on the `engineering/controlled-resolution` development branch. The default branch does not yet contain the entire candidate.

### Prerequisites

Git, Docker Desktop with Compose, and a running Docker daemon. The optional native demo-seeding commands require Python 3.12 and [uv](https://docs.astral.sh/uv/). The Windows verification drill additionally requires Node.js and npm as specified in the local verification guide.

### Run the synthetic workbench

```powershell
git clone --branch engineering/controlled-resolution https://github.com/karthik-009g/ReconcileOps.git
cd ReconcileOps
Copy-Item .env.example .env
```

Before starting the services, edit `.env` locally. Replace the sample database password and authentication secrets with distinct random values, keep both database URLs consistent with the selected password, set `FRONTEND_ORIGIN=http://localhost:3000`, and leave `LIVE_ENABLED=false`. See the [Compose demo guide](docs/COMPOSE_DEMO.md) for required configuration.

```powershell
docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build --wait
```

Open **http://localhost:3000**. The application API is internal to the Compose network in this configuration. Database migrations run as a one-shot prerequisite.

To create synthetic analyst and reviewer identities and import the demo dataset, set distinct local `DEMO_ANALYST_PASSWORD` and `DEMO_REVIEWER_PASSWORD` environment variables (at least 12 characters each), then run:

```powershell
cd backend
uv sync --locked
uv run --locked python -m scripts.seed_demo --import-demo
```

See the [demo guide](docs/COMPOSE_DEMO.md) for account setup and safe reset procedures. Do not commit `.env` or use real payment data. Avoid `docker compose down -v` unless you explicitly intend to delete the associated volumes.

## Development and testing

On a clean Windows checkout with the required tools installed, run the isolated verification drill from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1
```

The drill is designed to exercise backend tests, PostgreSQL migrations, financial mutation controls, offline evaluation, model reproduction, container readiness, frontend checks and Chromium journeys. It uses isolated Compose resources and does not delete the ordinary demo database. Final owner-local execution remains an acceptance requirement.

The full drill uses the locked Python/uv environment in Docker; native Python and uv are not required for that drill. It refuses a dirty checkout, writes evidence outside the checkout, stops only its own Compose projects and retains isolated volumes. Keep port 3000 free. See [local verification](docs/LOCAL_VERIFICATION.md) and [owner-local acceptance](docs/OWNER_LOCAL_ACCEPTANCE.md) for detailed requirements and expected evidence.

A 7.88-second authentic unedited automated browser capture is documented in [demo evidence](docs/DEMO_CAPTURE.md). It is not an explanatory presentation or final owner-local proof.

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
| [Local demo](docs/COMPOSE_DEMO.md) | Run and seed the synthetic workbench |
| [Engineering blueprint](RECONCILEOPS_FROM_ZERO_TO_RELEASE.md) | Architecture, implementation scope and acceptance criteria |
| [Architecture decisions](docs/adr/) | Documented technical and financial design decisions |
| [Model card](docs/evaluation/MODEL_CARD.md) | Ranking features, data, model selection and safety constraints |
| [Ranking evaluation](docs/evaluation/RANKER_REPORT.md) | Offline ranking experiment and analysis |
| [Current status](docs/STATUS.md) | Candidate-specific verification and outstanding issues |
| [Acceptance ledger](TASK_LEDGER.csv) | Task-level evidence and release dependencies |
| [Remaining issues](docs/audit/T40_REMAINING_ISSUES.md) | Prioritized remaining blockers |
| [Independent review packet](docs/audit/T44_INDEPENDENT_REVIEW_PACKET.md) | Final human review worksheet (not completed) |

## Scope and limitations

Start with [README_FIRST.md](README_FIRST.md), [AGENTS.md](AGENTS.md), and [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md) for the locked scope and acceptance rules.

ReconcileOps currently targets synthetic INR payout reconciliation with one-to-one payout-to-bank matching and one supported correction type. It is not a banking system, payment processor, or general ledger.

Live provider integration, fresh independent generalization testing, final local verification and independent human acceptance remain outstanding. The observed ranking metrics cannot be extrapolated to real-world analyst productivity or financial risk. Multi-currency settlements, external money movement, grouped bank matching, and production deployment are outside the demonstrated scope.

## Author

**Karthik Gubba**

[GitHub](https://github.com/karthik-009g) · [LinkedIn](https://linkedin.com/in/gubba-karthik)


