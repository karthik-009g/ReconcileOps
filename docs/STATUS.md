# Status — checkpoint 04

Release: **NOT_RELEASED**. Target: FULL_AGENT, no scope reduction.

| Task | Status | Evidence |
|---|---|---|
| T01 | BLOCKED / FAIL (local); remote readiness passed | Actions run 46020728919, job 140579398229, and run 46022266173 on 37a18ea. Windows preflight still pending under §2.2. |
| T02 | DONE / PASS | Documentary scope adoption; original receipt retained. |
| T03 | IN_PROGRESS / NOT_RUN | Five worked/pilot drafts; 28 materialized DEV sets, 8 staged variants (13 staged source sets) and runtime recipes. 205 new raw digests, 10 healthy sums, staged ID/supersession checks and five structural preflight tests passed. Human-authored labels, full runtime inputs, held-out families and freeze absent. |
| T04 | NOT_STARTED | PostgreSQL smoke run 46022266403/job 140584617107 on remote SHA 37a18ea succeeded; verified 16.16, health, SQL and stopped service negative control. Backend/migrations/lockfile/API 503 not yet tested. |
| T05–T52 | NOT_STARTED | Hard gates retained. No model training or external model calls. |

GitHub private repository, remote branch `engineering/readiness`, PR #1. Remote import as of the start of this checkpoint contained 14 changed files and original checkpoint-01 ledger. Local and remote histories differ. The original XLSX remains a historical mirror; canonical CSV and append-only receipts govern progress. Do not equate a successful smoke job with application or release acceptance.

Next required actions: execute `scripts/check_machine.ps1` in a Windows PowerShell session from the repo root and capture command results; have an independent human author complete the oracle including disjoint held-out cases and actual hand calculations. Run `python scripts/check_oracle_submission.py <reviewer_manifest>` only as a structural preflight, then conduct semantic review and freeze. T04 application work follows T01. No release or financial-engine code authorized before the locked gates. Remaining estimated effort 100.5h (original plan estimates, not measured time).
