# ReconcileOps

AI-assisted financial reconciliation and evidence-scoped investigation workbench built with FastAPI, PostgreSQL, Next.js and Python.

> Development-stage synthetic-data workbench, not a production payment system. Live LLM execution is disabled by default. No real money movement.

## Features

- Import and validate payment events, payouts, bank entries, evidence and coverage records.
- Reconcile amounts in integer minor units and classify exceptions using deterministic financial rules.
- Investigate discrepancies with scoped read-only evidence tools, ranked note navigation and independently verified correction proposals.
- Require separate reviewer approval before atomic, idempotent internal corrections.
- Support rules, scripted fixture investigations and live-ready Gemini/Groq adapters. Real provider validation is outstanding.

## Architecture

```text
Next.js frontend -> FastAPI API -> PostgreSQL
                         |
                 leased investigation worker
                         |
          evidence tools -> verifier -> reviewer -> apply
```

The backend includes financial domain rules, SQLAlchemy persistence, Alembic migrations, authentication, investigation orchestration, ML ranking and evaluation code. Docker Compose runs PostgreSQL, a one-shot migration, API, worker and frontend.

## Run locally

Requirements: Git and Docker Desktop with Compose.

```powershell
git clone https://github.com/karthik-009g/ReconcileOps.git
cd ReconcileOps
Copy-Item .env.example .env
```

Edit the ignored `.env` file: replace sample database password, JWT and CSRF secrets with distinct strong random values. Keep both database URLs consistent (localhost for host tools, db for Compose), keep the demo database name, and leave LIVE_ENABLED=false and LLM_MODE=disabled. Never commit real credentials.

```powershell
docker compose -f docker-compose.yml -f docker-compose.app.yml up -d --build --wait
```

Open http://127.0.0.1:3100 (or the configured FRONTEND_ORIGIN). Seed synthetic analyst and reviewer accounts using distinct local passwords of at least 12 characters:

```powershell
$env:DEMO_ANALYST_PASSWORD = Read-Host "Local analyst password"
$env:DEMO_REVIEWER_PASSWORD = Read-Host "Local reviewer password"
docker compose -f docker-compose.yml -f docker-compose.app.yml exec -T -e DEMO_ANALYST_PASSWORD -e DEMO_REVIEWER_PASSWORD api python -m scripts.seed_demo
Remove-Item Env:DEMO_ANALYST_PASSWORD, Env:DEMO_REVIEWER_PASSWORD
```

Sign in as analyst@m-001.invalid or reviewer@m-001.invalid with the corresponding password. Use the application import screens with owner-supplied synthetic records. The default database starts without a populated demo dataset.

## Private data and model assets

This public source tree excludes the original datasets, model files, internal evaluation evidence, development tests and planning documents. They are not built into the images.

The application uses optional read-only mounts from local ignored directories `datasets/` and `artifacts/`. To use owner-supplied assets elsewhere, set RECONCILEOPS_DATA_DIR and RECONCILEOPS_ARTIFACT_DIR in the local .env to absolute paths. The original demo import requires the five files under datasets/fixtures/dev-draft-v1/F02; once provided, run seed_demo with --import-demo. The frozen ranker requires the original manifest.json and ranker.json under artifacts/models/ranker-v1. A missing/invalid model uses the existing explicit heuristic fallback; it is not the frozen model execution.

Model training, evaluation and held-out investigation CLI code is retained for owner-supplied inputs. Reproducing the original engineering suite or deterministic benchmark requires its original private fixtures, tests and evidence; those are intentionally not included in the public checkout.

## Validation and limitations

The historical CP110 full engineering candidate passed 351 backend tests, four browser journeys and all 31 CI workflow runs, with independent PostgreSQL checks. These are historical results, not a new verification of this reduced source-only checkout. Actual live-provider evaluation and independent human release review remain outstanding. Status: NOT_RELEASED.

Live inference requires explicit synthetic-data authorization, verified provider/model pricing, reviewer-authorized campaign budget and worker-only credentials. Do not enable it by default or use real payment data.

Stop containers with `docker compose -f docker-compose.yml -f docker-compose.app.yml down`. Do not add -v unless intentionally deleting local database data.
