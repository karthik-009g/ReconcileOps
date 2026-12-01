# Owner-local acceptance handoff — T01/T29/T37/T39/T42/T44

Remote CI cannot verify the owner's Windows machine or independent developer work. Use a fresh LF clone (`-c core.autocrlf=false`) in a new folder, never overwrite existing local work. Choose a reviewed candidate SHA after the development batch, not an arbitrary old SHA.

```powershell
git clone -c core.autocrlf=false --branch engineering/controlled-resolution https://github.com/karthik-009g/ReconcileOps.git ReconcileOps-acceptance
Set-Location ReconcileOps-acceptance
git rev-parse HEAD
git status --porcelain
```

Start Docker Desktop. Use Node v24.20.0 and Git. For T01, use native `scripts/check_machine.ps1` if applicable, or explicitly opt into the already-documented disposable Python/uv container. Pulling a public base image if absent uses network and disk; no provider inference or production database is involved.

```powershell
$evidence = Join-Path $env:TEMP ("reconcileops-owner-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $evidence
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_machine_containerized.ps1 -InstallUvInContainer 2>&1 | Tee-Object -FilePath (Join-Path $evidence "T01.log")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Add-Content (Join-Path $evidence "T01.log")
if ($code -ne 0) { throw "Preflight failed; stop and retain log" }
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1 -OutputDirectory (Join-Path $evidence "clean-drill")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Set-Content (Join-Path $evidence "clean-drill-exit.txt")
if ($code -ne 0) { throw "Drill failed; retain outputs" }
```

The full helper includes backend, fresh PG, mutation/restoration, locked ML and frontend/Chromium checks. Keep port 3000 free. Isolated Compose volumes are retained; never use a destructive reset to fix a failed drill. Keep candidate SHA, migration, SQL results, exit codes, browser evidence and raw reports; inspect for secrets before sharing. Evidence stays outside checkout. Do not publish private machine metadata or credentials.

Independent exercises T29/T42 must be performed by the owner without an agent supplying the fix: select an isolated throwaway worktree, introduce or reproduce a failure in a money/verifier invariant, write an independently authored test, repair the function and record failed-to-fixed results plus own explanation. Separately compute one feature vector and logistic score and demonstrate a leakage/ranking test repair. Answer all 33 blueprint questions. Preserve candidate untouched; separate exercise branch is not a release branch. Do not claim completion on behalf of the owner.

T44 needs independent human semantic review of the frozen financial and ranking evidence per ADR-005, identity/scope/corrections, and final clean SHA regression. T45 remains NOT_RELEASED until required evidence and decision. Never share actual credentials, tokens or private personal documents.

## Acceptance order and evidence checklist (checkpoint 74)

T26 direct BASE acceptance is recorded from exact remote PG execution (306 tests, 7 warnings) and offline/secret-scan evidence. Do not rerun or create a paid adapter to satisfy T26; actual provider protocol remains optional FULL scope. Confirm the strict audit and select an exact reviewed SHA before owner execution. If the disposable Python image is absent, explicitly pull `python:3.12-slim` before the opt-in containerized T01 check; this is a public dependency download, not a provider request. Refuse to continue after any nonzero exit or dirty candidate.

| Task | Evidence still required | Independent owner action |
|---|---|---|
| T01 | T01.log with clean HEAD, tool versions, Docker server, ignore controls, unchanged HEAD and final exit | Run preflight on actual Windows machine |
| T29 | backend log, migrations and test exits; independently authored failed→fixed test/function and own explanation | Execute local backend/full helper and independent exercise |
| T37 | local lint/unit/security/benchmark/ML/build/E2E exits, actual mutation FAIL and restored PASS, secret scan, clean Git | Execute full helper and retain outputs |
| T39 | fresh clone exact SHA, four service states, migration 0008_reset_scope, browser/SQL/raw benchmark evidence | Execute clean drill; no existing demo database reset |
| T40 | updated issue register tied to actual local failure/fix evidence and scope decisions | Review T39 failures, rerun fixes, invalidate stale receipts |
| T41 | current documentation plus real paced explanatory capture and actual duration; no fake live trace | Review CI raw recording, record explanatory presentation |
| T42 | own independent code repair, failure replay, feature vector/logistic score, 33 answers | Perform without AI-generated solution |
| T44 | independent semantic review, exact final candidate local regression and final receipt audit | Obtain reviewer and repeat affected tests after any change |
| T45 | gate report and honest classification, explicit authorization separate | Record decision; do not deploy by default |

FULL T25/T27/T36 stay blocked absent explicit model/data/cost authorization; T43 requires the actual reviewed final candidate remote CI and approval, not an earlier green development run. A LIMITED_WORKBENCH candidate requires every BASE item; no FULL authorization is needed to complete BASE. Keep the original evidence outside the checkout and only share redacted results. No deletion, provider request, release or merge is authorized by this handoff.

## CP83 exact-candidate execution supplement

Use [CP83 owner-local runbook](CP83_OWNER_LOCAL_RUNBOOK.md) for pinning the SHA, capturing the complete console output, executing the separate tracked-file/build secret scan, and running the strict receipt checker locally. This supplements (not replaces) independent exercises and final human review.
