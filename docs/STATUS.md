# Status — checkpoint 07

Release: NOT_RELEASED. Target: FULL_AGENT unchanged.

- T01 DONE / PASS under ADR-004 containerized local toolchain plus independently verified remote runner.
- T02 DONE / PASS documentary scope freeze.
- T03 IN_PROGRESS / NOT_RUN: independent human labels and held-out freeze remain absent. Hard gate before financial engine.
- T04 DONE / PASS on 2bc87757f2eafbbd851903840dfbfe2ae2318474, remote run 46025876528. Six tests, locked installation, real HTTP start/stop, migration and independent PG revision and disconnected 503 verified.
- T05–T52 NOT_STARTED. No provider calls, financial engine or model training.

Warnings: Starlette HTTPX test client deprecation and GitHub action runtime deprecation; assess before release. Windows clean clone remains a final gate. CSV governs; XLSX historical. T03 is now the remaining hard prerequisite for T05, T07 and T46.
