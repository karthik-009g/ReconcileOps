# ReconcileOps v2.2 — engineering bootstrap

Status: NOT_RELEASED. No application, live call, database migration or financial-engine test has been executed. Start with `README_FIRST.md`, `AGENTS.md`, `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md`, `AUDIT_REMEDIATION.md`, and the canonical `TASK_LEDGER.csv`. `docs/STATUS.md` records actual progress. The package retains the full locked scope; the optional LIVE and remote gates have not been waived.

## Local setup (Windows)
Extract into a new folder (do not overwrite another project). A Git bundle, if supplied, contains the local bootstrap history. From the repo root run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_machine.ps1
```

The script reports versions, Docker daemon readiness, and local disk space. It installs nothing, starts nothing, and does not read credentials. Fix missing prerequisites using §2.2 before app work. Save the console output. The bootstrap compose file is not a verified running DB. T04 requires a local `.env` with replaced secrets, validated config, healthy PostgreSQL, actual SQL and dependency lock.

Never commit `.env`, API keys, real financial data, or unreviewed remote changes. No live requests or remote pushes have been authorized. Do not share credentials in chat.
