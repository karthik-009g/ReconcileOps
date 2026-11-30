# ReconcileOps v2.2-A1 — synthetic reconciliation workbench

**NOT_RELEASED.** This repository implements a PostgreSQL/FastAPI/Next.js reconciliation workbench with a durable offline investigation worker, independent financial verification, reviewer authorization and atomic correction. It does not move external money. Live provider modes are disabled. Read `README_FIRST.md`, `AGENTS.md`, the locked `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md`, `AUDIT_REMEDIATION.md`, `TASK_LEDGER.csv` and `docs/STATUS.md` for scope and current evidence.

## Run a clean candidate on Windows

Requirements: Docker Desktop/Compose running, Git and Node v24.20.0 with npm. The full drill uses the locked Python/uv environment in Docker; native Python 3.12 and uv are not required. Clone the reviewed candidate into a new folder. Keep port 3000 free; no host database port is used by the isolated drill.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1
```

This runs backend tests, real PostgreSQL migrations, mutation controls, offline reports, frozen ranker training/evaluation, four-service Compose build and readiness, frontend lint/unit/build and the actual Chromium journey suite with independent persisted SQL checks. Output is outside the checkout; synthetic credentials are not included in the evidence folder. It stops only its own Compose projects and retains their isolated volumes. It refuses an existing dirty checkout and never deletes the demo database. The helper itself still requires exact CI parity and independent local execution on the final candidate.

For an interactive synthetic demo rather than a verification drill, use `docs/COMPOSE_DEMO.md`. No real payment data or API keys should enter this application.

## Architecture and data dictionary

See [architecture, data flow and evidence-budget results](docs/architecture/WORKBENCH.md). The deterministic money rules and independent verifier remain the authority; the ranker only orders untrusted notes.

## Actual evidence and limits

- The 306-test PostgreSQL regression passed at exact branch candidate `09bc809aa9f99c0bbfd940c0df1bcaeb4ad52204` ([financial gate execution](https://github.com/karthik-009g/ReconcileOps/actions/runs/46449544997)); all 29 CI workflows at that candidate succeeded. Four actual Chromium journeys, guarded isolated reset and four-service Compose acceptance are recorded separately in T35/T38 receipts. These are remote synthetic results, not owner-local proof.
- Frozen synthetic offline investigation: initial RULES and scripted FIXTURE both classified 12/12, proposed 0/6 valid corrections, and appropriately abstained 6/6. After the documented source-map contract interpretation, T28 regression on the same exposed cases recorded 6/6 valid proposals and 6/6 appropriate abstentions per arm. Not fresh generalization or live inference. See [initial result](docs/evaluation/OFFLINE_HELDOUT_V1.md) and [corrected regression](docs/evaluation/OFFLINE_REGRESSION_RECONCILIATION.md).
- Frozen synthetic ranking TEST: logistic Recall@3 96.67% versus heuristic 80%, but the validation-selected heuristic stays the runtime policy. Scores navigate untrusted notes only; typed source authority and independent simulation govern corrections. See [ranking evaluation](docs/evaluation/RANKER_REPORT.md) and [model card](docs/evaluation/MODEL_CARD.md).
- Final release requires strict receipt metadata, a clean local candidate run, independent developer exercises and human semantic review. Remote CI is not proof of local execution or release authorization.

## Current acceptance and remaining work

35 direct receipts verified in the last independent strict audit; T26 is the 36th recorded PASS, pending its post-commit strict audit. Three decision checkpoints completed; no release gate cleared. See [remaining issue register](docs/audit/T40_REMAINING_ISSUES.md), [status](docs/STATUS.md) and the canonical ledger. A 7.88-second authentic unedited automated browser capture is available in [demo evidence](docs/DEMO_CAPTURE.md); the explanatory presentation and final owner-local drill, independent exercises, human review and optional FULL authorization remain open. Follow [owner-local acceptance](docs/OWNER_LOCAL_ACCEPTANCE.md). Do not present a CI result or scripted FIXTURE as an actual live adaptive agent.
