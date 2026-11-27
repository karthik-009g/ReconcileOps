# Remote bootstrap — evidence and remaining gates

Remote readiness run 46020728919, job 140579398229, commit dd3ca5c8b298a3ba9effb99fa1ad7d02b3a09b1a: SUCCESS. Raw logs inspected: Git 2.56.1, Python 3.12.16, Node 22.23.5, npm 10.9.9, uv 0.13.10, Docker daemon 28.0.4, Compose 2.38.2, 12 GiB available. All preflight shell commands exited successfully. GitHub's action runtime emitted a Node deprecation warning, to address in a subsequent workflow maintenance change.

This is evidence for remote Linux runner readiness only. It does not certify Windows preflight, application tests, oracle independence, financial behavior or the release. The separate Compose smoke job checks a disposable CI database only. No application code is authorized before T01's remaining gate; financial engine code additionally requires the human-authored frozen oracle.

The imported TASK_LEDGER.csv is the byte-verified local checkpoint 01 ledger; some local receipts, workbook mirror, and draft datasets are not yet on this branch. Do not infer completion from the partial remote import. Release remains NOT_RELEASED.
