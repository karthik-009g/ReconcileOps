# ReconcileOps v2.2-A1 — synthetic reconciliation workbench

**NOT_RELEASED.** This repository implements a PostgreSQL/FastAPI/Next.js reconciliation workbench with a durable offline investigation worker, independent financial verification, reviewer authorization and atomic correction. It does not move external money. Live provider modes are disabled. Read `README_FIRST.md`, `AGENTS.md`, the locked `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md`, `AUDIT_REMEDIATION.md`, `TASK_LEDGER.csv` and `docs/STATUS.md` for scope and current evidence.

## Run a clean candidate on Windows

Requirements: Docker Desktop/Compose running, Git and Node v24.20.0 with npm. The full drill uses the locked Python/uv environment in Docker; native Python 3.12 and uv are not required. Clone the reviewed candidate into a new folder. Keep port 3000 free; no host database port is used by the isolated drill.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1
```

This runs backend tests, real PostgreSQL migrations, mutation controls, offline reports, frozen ranker training/evaluation, four-service Compose build and readiness, frontend lint/unit/build and two actual Chromium journeys with independent persisted SQL checks. Output is outside the checkout; synthetic credentials are not included in the evidence folder. It stops only its own Compose projects and retains their isolated volumes. It refuses an existing dirty checkout and never deletes the demo database. The helper itself still requires exact CI parity and independent local execution on the final candidate.

For an interactive synthetic demo rather than a verification drill, use `docs/COMPOSE_DEMO.md`. No real payment data or API keys should enter this application.

## Actual evidence and limits

- The 218-test PostgreSQL regression, two real Chromium journeys, guarded isolated reset and four-service Compose build passed at historical branch candidate `cfbc08bad8b0ac2f172ea1a6683910af9558045a`. See receipts and actual GitHub Actions links.
- Frozen synthetic offline investigation: both RULES and scripted FIXTURE correctly classified 12/12 held-out cases but made 0/6 expected valid proposals; both abstained appropriately in 6/6 abstention cases. This is a negative investigation result, not live-agent performance. See `docs/evaluation/OFFLINE_HELDOUT_V1.md`.
- Frozen synthetic ranking TEST: logistic Recall@3 96.67% versus heuristic 80%, but the validation-selected heuristic stays the runtime policy. Scores navigate untrusted notes only; typed source authority and independent simulation govern corrections. See `docs/evaluation/RANKER_REPORT.md`.
- Final release requires strict receipt metadata, a clean local candidate run, independent developer exercises and human semantic review. Remote CI is not proof of local execution or release authorization.
