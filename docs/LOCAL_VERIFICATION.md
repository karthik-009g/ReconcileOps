# Local verification checkpoint

Remote CI and local execution are separate evidence. Use a clean LF clone (`git clone -c core.autocrlf=false ...`) of the exact candidate on Windows, Docker running, and PowerShell. Do not run against the existing demo database. On Windows, `core.autocrlf=false` is required so checked-out files preserve canonical LF bytes matching `scripts/check_blueprint_contract.py` and `scripts/audit_receipts.py` SHA-256 digests.

From the repository root:

    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_machine_containerized.ps1 -InstallUvInContainer
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_backend_ci.ps1

The backend helper generates a unique Compose project, private DB network and temporary synthetic password, builds Python 3.12/uv from the locked dependencies, and writes actual logs and raw offline reports outside the checkout. It stops only its own Compose project and leaves its volume intact. It does not install Python on the host or delete user data. The parity workflow tests the same helper remotely; that is not a substitute for local execution.

For T29/T42, the developer must independently trace the money and verifier paths, author a failing regression and repair it, explain the feature/ranking calculations, and retain the actual failed/passed evidence. Do not mark these tasks PASS from generated example solutions.

Browser and full application deployment: see `COMPOSE_DEMO.md` and the two actual Chromium workflows. Re-run on any updated final clean candidate before T44/T45; no release authorization from historical test counts.

## Full clean-candidate drill

Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\local_full_ci.ps1` from a new clean LF clone with Node `v24.20.0` and Docker running. Port 3000 must be free. The helper runs the backend verification, then an isolated full Compose app with the host DB port disabled, exact frontend checks (`ci`, `lint`, `test`, `build`, `audit --audit-level=high`), four actual browser journeys and independent SQL verification. No native Python/uv needed. The `Clean candidate drill parity` workflow executes the same helper on a disposable remote runner, not on the user's machine. The local output folder is evidence only; do not claim T29/T42 without independent developer work. A failed command is an actual failure, not a skipped test.

The full helper does not invoke the separate tracked-file/build secret scan or receipt/blueprint audit. Follow [CP83 owner-local runbook](CP83_OWNER_LOCAL_RUNBOOK.md) to collect the complete console output, scan the built frontend and tracked files (`python scripts/scan_secrets.py --build frontend/.next`), check the blueprint contract (`python scripts/check_blueprint_contract.py`), and execute the strict receipt checker (`python scripts/audit_receipts.py`) at the exact clean SHA.

In CP107 (December 1, 2026), Windows PowerShell 5.1 quoting/stderr fixes (`32516b8e31103ca93acb7056f3f109a4f09be829`) and local clean-clone execution of `T01`, `T52`, `T37`, and `T39` passed and were archived at `53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b` (`39/39` direct verified receipts); CP108 subsequently closed post-`T39` engineering triage `T40` (`40/40` direct verified receipts). Independent exercises (`T29`/`T42`), `T41` closure (pending `T29` and presentation review), and final human review (`T44`/`T45`) remain open.
