# Local verification checkpoint

Remote CI and local execution are separate evidence. Use a clean clone of the exact candidate on Windows, Docker running, and PowerShell. Do not run against the existing demo database.

From the repository root:

    powershell -ExecutionPolicy Bypass -File scripts/local_backend_ci.ps1

The helper generates a unique Compose project, private DB network and temporary synthetic password, builds Python 3.12/uv from the locked dependencies, and writes actual logs and raw offline reports outside the checkout. It stops only its own Compose project and leaves its volume intact. It does not install Python on the host or delete user data. The parity workflow tests the same helper remotely; that is not a substitute for local execution.

For T29/T42, the developer must independently trace the money and verifier paths, author a failing regression and repair it, explain the feature/ranking calculations, and retain the actual failed/passed evidence. Do not mark these tasks PASS from generated example solutions.

Browser and full application deployment: see COMPOSE_DEMO.md and the two actual Chromium workflows. Re-run on the final clean candidate; no release authorization from historical test counts.
