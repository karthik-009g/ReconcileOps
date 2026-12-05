# CP83 — owner-local execution and evidence runbook

This is a source-reviewed handoff, not an execution receipt. Use the actual owner Windows machine. Remote parity run [46449545538](https://github.com/karthik-009g/ReconcileOps/actions/runs/46449545538), job 141955976204, reported 306 backend tests passed (7 warnings), four browser journeys, independent SQL sum 1565000 paise and successful drill. That run checked out the historical synthetic PR merge f5ecfc7 for head 09bc809; it does not prove local execution or current SHA acceptance.

## 1. Select and pin a candidate

Choose the reviewed 40-character development commit from PR #5 at the time of acceptance. Use a new directory, with Docker Desktop running, Node v24.20.0, Git, port 3000 free and enough disk for Docker builds, npm and Chromium. On Windows, clone with `-c core.autocrlf=false` so checked-out files preserve canonical LF bytes matching locked blueprint and receipt SHA-256 digests. The native host Python used below is only for the standard-library scanner/checker; the application drill uses Python 3.12 in Docker. No provider credential is required.

```powershell
$candidate = Read-Host "Reviewed 40-character candidate SHA"
if ($candidate -notmatch '^[0-9a-f]{40}$') { throw "Invalid SHA" }
git clone -c core.autocrlf=false --branch engineering/controlled-resolution https://github.com/karthik-009g/ReconcileOps.git ReconcileOps-acceptance
if ($LASTEXITCODE -ne 0) { throw "Clone failed" }
Set-Location ReconcileOps-acceptance
git checkout --detach $candidate
if ($LASTEXITCODE -ne 0) { throw "Checkout failed" }
if ((git rev-parse HEAD) -ne $candidate -or $LASTEXITCODE -ne 0) { throw "Candidate mismatch" }
$dirty = @(git status --porcelain --untracked-files=normal)
if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) { throw "Dirty candidate" }
$evidence = Join-Path $env:TEMP ("reconcileops-owner-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $evidence | Out-Null
$candidate | Set-Content (Join-Path $evidence "candidate-sha.txt")
```

## 2. T01 and full local drill

Follow the preflight in [OWNER_LOCAL_ACCEPTANCE.md](OWNER_LOCAL_ACCEPTANCE.md), using the same evidence directory. The disposable Python tool image must exist first; explicitly pull it only if absent and permitted. For a clean fail-closed evidence sequence, use:

```powershell
docker image inspect python:3.12-slim --format '{{.Id}}'
if ($LASTEXITCODE -ne 0) { throw "Public tool image absent; explicitly pull it before retrying" }
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_machine_containerized.ps1 -InstallUvInContainer 2>&1 | Tee-Object -FilePath (Join-Path $evidence "T01.log")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Add-Content (Join-Path $evidence "T01.log")
if ($code -ne 0) { throw "Preflight failed" }
if ((node --version) -ne "v24.20.0" -or $LASTEXITCODE -ne 0) { throw "Incorrect Node version" }
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1 -OutputDirectory (Join-Path $evidence "clean-drill") 2>&1 | Tee-Object -FilePath (Join-Path $evidence "clean-drill-console.log")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Set-Content (Join-Path $evidence "clean-drill-exit.txt")
if ($code -ne 0) { throw "Drill failed; retain outputs" }
if ((Get-Content (Join-Path $evidence "clean-drill\drill-verdict.txt") -Raw).Trim() -ne "PASS") { throw "No drill PASS marker" }
```

Do not reuse an evidence directory or override a failed command. The complete console log is necessary because the helper captures some steps only on stdout. Do not stop unrelated services, delete volumes or reset a real database.

## 3. T37 separate security checks and exact receipt audit

The full local helper does not invoke `scripts/scan_secrets.py`. Its npm audit does not replace this tracked-file and built-frontend signature scan. Use a local standard-library Python interpreter (3.12 preferred; verify an existing interpreter before using it). Do not install a host package just for these scripts. Run from the repository root after the successful build; refuse if the build directory is absent.

```powershell
python --version
if ($LASTEXITCODE -ne 0) { throw "Local Python missing; use an explicitly approved compatible interpreter" }
python scripts/scan_secrets.py --build frontend/.next 2>&1 | Tee-Object -FilePath (Join-Path $evidence "secret-scan.log")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Add-Content (Join-Path $evidence "secret-scan.log")
if ($code -ne 0) { throw "Scan failed; review findings privately" }
python scripts/check_blueprint_contract.py 2>&1 | Tee-Object -FilePath (Join-Path $evidence "blueprint-contract.log")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Add-Content (Join-Path $evidence "blueprint-contract.log")
if ($code -ne 0) { throw "Blueprint contract failed" }
python scripts/audit_receipts.py --candidate $candidate --out (Join-Path $evidence "receipt-diagnostics.json") 2>&1 | Tee-Object -FilePath (Join-Path $evidence "receipt-audit.log")
$code = $LASTEXITCODE
"PROCESS_EXIT: $code" | Add-Content (Join-Path $evidence "receipt-audit.log")
if ($code -ne 0) { throw "Strict checker failed" }
$report = Get-Content (Join-Path $evidence "receipt-diagnostics.json") -Raw | ConvertFrom-Json
if ($report.candidate -ne $candidate -or $report.direct_verified_count -ne $report.historical_pass_count) { throw "Receipt integrity mismatch; inspect before acceptance" }
$dirty = @(git status --porcelain --untracked-files=normal)
if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) { throw "Checkout changed" }
if ((git rev-parse HEAD) -ne $candidate -or $LASTEXITCODE -ne 0) { throw "HEAD changed" }
```

A successful checker process does not mean release eligibility. Inspect its gate blockers and NOT_RELEASED result. The bounded scanner does not inspect all possible secrets or historical commits.

## 4. Evidence inventory and independent work

| Item | Source / required observation |
| --- | --- |
| T01 | T01.log: explicit exits, clean checkout, HEAD unchanged, Docker tool versions and container toolchain |
| T29 / T37 | clean-drill/backend/backend.log: real migrations, pytest, mutation FAIL then restored PASS, locked ML, offline benchmarks |
| T37 | clean-drill-console.log: frontend lint/test/build/audit and actual command completion; secret-scan.log with no findings |
| T39 | clean-drill/candidate-sha.txt, compose-services.json, migration.txt (0008_reset_scope), browser.log (four journeys), sql-verification.log, drill-verdict.txt, raw backend and browser outputs |
| All | receipt-diagnostics.json, exact reviewed SHA and unchanged final Git status |

Do not share raw evidence until reviewed for credentials, cookies, paths or private machine metadata. Preserve originals locally; redact only a separate sharing copy and record which files were redacted. Generate a SHA-256 inventory of the reviewed sharing copy before uploading. No automatic upload, deployment, or release. T29/T42 independent exercises, T40 post-drill triage, T41 explanatory recording, T44 human semantic review, and T45 decision still require actual work and cannot be completed by this command sequence.
