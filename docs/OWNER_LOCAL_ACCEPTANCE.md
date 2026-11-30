# Owner-local acceptance handoff — T01/T29/T37/T39/T42/T44

Remote CI cannot verify the owner's Windows machine or independent developer work. Use a fresh clone in a new folder, never overwrite existing local work. Choose a reviewed candidate SHA after the development batch, not an arbitrary old SHA.

```powershell
git clone --branch engineering/controlled-resolution https://github.com/karthik-009g/ReconcileOps.git ReconcileOps-acceptance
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
