# T40 — remaining issue register (checkpoint 66, pre-local drill)

Candidate reviewed: `c830ae3160d0ab23212e6049c599040fd51f9f6d`. Strict receipt diagnostic run 46446417910: 35 direct accepted receipts, no invalid recorded PASS; G1 15 BASE blockers, G2 27 BASE/2 FULL, G3 41 BASE/4 FULL. These include transitive dependencies; not 41 implementation defects. This register is preparatory T40 work; T39 local drill remains unexecuted.

| Priority / ID | Actual finding and evidence | Disposition and next acceptance action |
|---|---|---|
| P0 / T01 | Owner-local preflight still missing. `scripts/check_machine_containerized.ps1` exists; remote parity cannot establish user's Git, Docker and tools. | Owner runs clean checkout preflight and retains output outside checkout. No waiver. |
| P0 / T26 | BASE synthetic authorized mock timeout and disabled LIVE controls passed; exact-head 306/306, offline benchmark and scan passed. | Direct PASS recorded at 40f083a; post-commit strict audit pending. Actual provider protocol remains FULL-only T25; no provider approval. |
| P0 / T29, T37, T39 | Remote Windows-helper/clean candidate parity passed at f64ef33 (46262580663/46262580861); actual owner-local commands, mutation and clean clone not run. | Run locked local backend and full clean drill; perform independent exercise; archive redacted outputs. |
| P0 / T42, T44 | No independent developer repair or human semantic review. ADR-005 defers review, not independence. | Owner independently repairs a seeded issue, explains required questions and manually computes ML score; obtain genuine reviewer and final exact SHA run. |
| P1 / held-out investigation | Initial 0/6 valid proposals per arm; documented source-map compatibility change followed by T28 regression 6/6 per arm, independently recounted from 24 raw rows. | Preserve both results. Engineering interpretation still requires independent human semantic review; fresh untouched split needed for a generalization claim. See OFFLINE_REGRESSION_RECONCILIATION.md. |
| P1 / T25, T27, T36, T43 | Provider authorization/adapter/live paired/campaign missing; reviewed exact final remote candidate also not yet accepted. | FULL blocked. No real provider calls, budget, final release or deployment without required approval. |
| P1 / T41 | Current README/model card and corrected benchmark claims now present; run 46448690746 recorded actual 7.88-second browser video and independent SQL. | Inspect capture before use; record explanatory presentation and complete T39/T29 prerequisites. No claim of human-reviewed video or 10-minute recording. |
| P2 / historical lint | Ruff I001 introduced at 274a676; backend bootstrap 46261065352 failed. Fixed ca48884; backend/runner passed and all 27 workflows passed at f64ef33. | Resolved; keep original failure and fix evidence. |
| P2 / F23 isolation | Earlier separate-tenant control missed same-merchant case; test_f23_same_merchant.py added 1f5a672; run 46262310927 passed 292 tests. | Resolved; preserve independent SQL and expected pointer update distinction. |
| P2 / public repository | Current project public; final cleanup requested after completion. Full historical exposure audit not certified. | Never defer actual secret remediation if discovered; otherwise classify tracked/generated/private files after acceptance. No deletion or history rewriting now. |

No scope cuts approved. Current operational choice remains RULES-first and scripted FIXTURE only; HEURISTIC selected on validation. This is NOT_RELEASED, not a LIMITED_WORKBENCH release. T45 final decision must follow actual final verification. The remaining issue list must be reviewed again after T39 and tied to exact local failures before T40 can be marked PASS.

## Checkpoint 74 update

All 29 workflows at 09bc809 succeeded after the exact Ruff import reorder, including the previously failing bootstrap, containerized and clean-candidate jobs. Demo media verifier failure was repaired at f9f3e5f; actual recording artifact and independent SQL verified at CI level. T26 BASE evidence is now recorded, not yet independently audited post-commit. No other scope cut. Reassess this register after the actual owner-local T39 run; do not mark T40 PASS now.
