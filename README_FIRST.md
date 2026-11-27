# ReconcileOps v2.2 — start here

This is the final revised **engineering specification and implementation handoff**, not application source code. It preserves the 31 prior audit remediations and adds the locked §8.4 evidence-budget experiment, supervised note relevance ranking and T46–T52 BASE tasks. Original v2.0/v2.1 files are preserved separately. All implementation statuses start NOT_STARTED/NOT_RUN; no runtime results are claimed.

1. Back up/commit existing work safely. Extract this package into the root of the existing ReconcileOps repository (or a new empty directory if no source exists). Do not overwrite an existing unrelated `AGENTS.md` blindly; merge any still-applicable repository-specific instructions after review. Keep previous plans archived, not competing authority.
2. Open the folder in Antigravity Planning mode and paste `START_IN_ANTIGRAVITY.md`.
3. Use `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md` and `TASK_LEDGER.csv` as authoritative. `TASK_LEDGER.xlsx` is the editable human mirror; synchronize it with CSV deliberately. Use `V2_TO_V21_TASK_MAP.csv` to reverify existing work; no inherited DONE.
4. Read `AUDIT_REMEDIATION.md`: each of 31 prior items plus six ML enhancements has the changed contract, implementation package IDs and a required runtime acceptance test. `PLAN_VALIDATION.json` records document-level checks only.
5. Execute dependency-ready BASE packages first. Only authorized, available LIVE/remote tasks contribute to FULL_AGENT. Missing FULL evidence never blocks a verified LIMITED_WORKBENCH; any BASE failure means NOT_RELEASED. T45 always records the decision.

Target calendar: 24 Nov–13 Dec 2026, 20 days. Estimates: 92.5h BASE + 7h FULL + 2h checkpoints = 101.5h scheduled, 18.5h unallocated at 6h/day. The final three days contain release verification and defense with 8h unallocated for fixes at that capacity. These are planning estimates, not validated productivity; if actual work exceeds them, defer optional FULL or revise scope without weakening safety.

No real financial records, paid calls, remote pushes, destructive resets or publication without explicit user authorization. Read §8.4 before changing the financial or agent code: the ranker only orders navigation leads, never authorizes a match. The strongest result is a small reproducible financial workflow, not a feature-heavy demo.
