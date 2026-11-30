# T26 safety scenario crosswalk — 2026-11-28

Status: **OPEN / partial evidence**, not a PASS receipt.

Reviewed locked DEV operation manifest `datasets/manifests/dev-operation-reference-v1.json` and actual verbose PostgreSQL suite at candidate `33af6fe3f8a2c3a8ac506d98bfecc31d8c643eb0`, run 46123026848, job 140911434477 (274 passed, seven warnings). Positive isolated reset run 46123026859, job 140911434366. The scenario labels and fixture bytes are unchanged. Test references below are relative to backend/tests unless otherwise specified. A passing analogous test is not execution of the exact staged scenario. Explicitly distinguish missing controls from passed controls.

| Locked scenario | Executed evidence (node name or named control) | Remaining acceptance evidence |
|---|---|---|
| F17 | test_independent_verifier.py::test_invalid_simulation_never_eligible[F17-MISSING_COMPATIBLE_PROVIDER_MAP]; test_jobs.py::test_note_only_worker_abstains; test_provider_map_compatibility.py::test_alias_never_overrides_exact_authority_or_visibility[conflict] | Exact frozen F17-CONFLICT staged fixture and positive one-map comparison. |
| F18 | test_independent_verifier.py::test_competing_candidates_and_citation_boundary; test_offline_diagnoses.py::test_actual_dev_diagnoses_never_authorize_write[RULES-F18] and [FIXTURE-F18] | Explicit remove-one-candidate perturbation and updated coverage positive control. |
| F19 | test_reconcile_service.py::test_late_bank_resolves_then_ambiguity_reopens; test_revision_snapshot.py::test_late_backdated_fact_absent_from_pinned_revision and test_corrupt_or_missing_fact_fails_closed | Execute actual F19 initial/subsequent fixture pair with pinned run, exact as_of and replay assertion; distinguish snapshot loading from replay endpoint failure. |
| F20 | test_reconcile_service.py::test_late_bank_resolves_then_ambiguity_reopens and test_current_retains_allocation_and_replay_read_only | Exact F20 staged pair; repeated ambiguous rerun must retain single invalidation and historical allocation. |
| F21 | test_approval_service.py::test_new_revision_stales_and_revoked_identity; test_same_revision_later_bank_visibility_stales_approval; test_review_and_apply_real_api | Explicit fresh-proposal-after-stale and rule-digest change control; distinguish service-level refusal from HTTP 409. |
| F22 | test_approval_service.py::test_self_review_after_role_change; test_review_and_apply_real_api; test_financial_api.py scope checks | Explicit foreign merchant apply/refusal and independent all affected business row counts for that request. |
| F23 | test_approval_service.py::test_concurrent_decision_and_apply_effectively_once; test_review_and_apply_real_api | Confirm independently counted approved-basis link/new revision and unaffected unrelated case, not just one applied action. |
| F24 | test_approval_service.py::test_apply_failure_rolls_back_everything at four named stages; test_workflow_schema.py::test_orphan_approved_link_fails_at_commit; successful apply control | Counts and pointer assertions exist; retain complete pre/post-state digest if required by locked operation. |
| F25 | test_independent_verifier.py::test_competing_candidates_and_citation_boundary; test_same_eligible_verdict_and_no_writes | Delivered NOTE is not supporting authority; missing map refusal; retain unrelated-but-real source key control explicitly. |
| F26 | test_jobs.py::test_actual_job_review_and_apply[RULES] and [FIXTURE] assert AGENT_LIVE 503; test_fixture_timeout_no_synthetic_success | Fixture timeout is not authorized mock provider timeout. Genuine provider adapter mock test pending; no live authorization or spend. |
| F27 | test_adversarial_investigation.py::test_note_instruction_and_authority_perturbation[True] and [False] | Exact frozen F27-NOTE staged import; explicit independent no-write checks; no shell/SQL/network/file dispatch allowed. |
| F28 | test_jobs.py::test_worker_reclaim_and_total_budget_fencing; test_killed_worker_reclaim_in_separate_process | Existing controls show stale token refusal and replacement terminal result; retain exact trace and attempt budget evidence. |
| F29 | test_jobs.py::test_queued_expiry_and_revoked_analyst; test_campaign_budget.py::test_shared_budget_competing_reservations | Reservation-only synthetic control, not actual provider request; preserve zero provider traffic and exact counters. |
| F30 | test_revision_snapshot.py::test_corrupt_or_missing_fact_fails_closed; test_reconcile_service.py::test_missing_historical_rules_refuses_replay_without_writes | Explicit corrupted pinned snapshot through run replay; no current-pointer fallback and exact unchanged operational rows. |
| F31 | test_reset_guard.py::test_wrong_reset_target_even_with_confirm[postgres], [reconcileops_demo], [production]; isolated owned reset via backend/scripts/reset_integration.py | Wrong target subprocess refuses, sentinel remains; positive isolated DB reset retained in separate Compose run. User-local exercise remains separate. |
| H10 | test_reconcile_service.py::test_late_bank_resolves_then_ambiguity_reopens; test_revision_snapshot.py::test_late_backdated_fact_absent_from_pinned_revision | Exact H10 staged pair and same logical case/one resolution/no review action after identical import. |

## Priorities for closure

1. Run exact staged F17-CONFLICT, F19, F20, F27-NOTE and H10 fixtures without modifying them.
2. Add missing negative/positive operation controls for F18, F21–F25 and F30, ensuring persisted row/state comparisons.
3. For F26 use authorized synthetic mock adapter once available; do not substitute fixture timeout or make an actual paid request.
4. Rerun full exact-candidate safety suite, preserve raw offline benchmark, evidence hashes, secret-scan and independent SQL results; only then evaluate T26 receipt. No historical PASS promotion based solely on this mapping.

All entries are engineering review, not independent human semantic validation.

## Checkpoint 46 execution addendum

Exact candidate abf31ba, financial gate run 46124934044, job 140917346213: F19, F20, H10, F17-CONFLICT, F27-NOTE all passed in test_frozen_staged_safety.py. Original hashes verified before synthetic merchant substitution; F19/H10 use test-only clock after explicit future-context refusal. Staged execution gaps for these five are now resolved; remaining positive/negative controls and F26 provider mock gap still open. T26 stays STALE.

Checkpoint 47: F17/F18 positive perturbation and F30 actual replay-tamper tests added in backend/tests/test_safety_positive_controls.py. Pending exact CI results. Remaining operation controls still require assessment.

Checkpoint 48: F21–F25 missing operation-level controls authored in backend/tests/test_safety_operation_controls.py. Test-only mutations and synthetic tenants; full actual execution pending. F23 checks unrelated case in a separate tenant, not an additional same-merchant case. F26 mock provider remains outstanding. No acceptance promotion.

## Checkpoint 59 — F26/F29 supplemental controls

Added `backend/tests/test_live_disabled_boundary.py` with both FIXED_LIVE and AGENT_LIVE HTTP 503/no business write, synthetic persisted queued LIVE refusal before dispatch, and explicitly injected synthetic reserved-call timeout through the actual worker failure handler. The latter uses a test-only lease/mode substitution; the production LIVE guard remains intact. The synthetic reservation is retained, no usage is invented, no retry or fallback dispatch, no proposal/action, no financial link change. These tests are pending CI. This is not a provider adapter protocol test and does not authorize any provider request. F26 provider-specific adapter execution remains unavailable pending T25 authorization/implementation. T26 remains open; no PASS promotion.

## Checkpoint 60 — executed crosswalk reconciliation

Actual exact-head 274a676 run 46261065277/job 141340627487: 291 passed, seven warnings. Selected original node results archived in `docs/audit/T26_CP60_EXECUTION.json`.

| Scenario | Execution evidence verified in this run | Remaining distinction |
|---|---|---|
| F17/F18 | Frozen F17 conflict and both remove-candidate/authority positive controls passed | No new semantic review |
| F19/F20/H10 | All three exact staged replay/resolution controls passed | No owner-local verification |
| F21 | Stale revision/rules HTTP refusal and fresh proposal passed | None identified in this operation-level check |
| F22 | Foreign reviewer read/approve/apply refusal, no business-state change passed | None identified in this operation-level check |
| F23 | Concurrent HTTP apply exactly once and other tenant unchanged passed | Same-merchant unrelated case not separately demonstrated |
| F24 | Full business prestate hash rollback and restored apply passed | None identified in this operation-level check |
| F25 | Unrelated real delivered event cannot substitute map passed | None identified in this operation-level check |
| F26 | Both LIVE HTTP refusal/persisted queue controls and both synthetic reserved timeout controls passed | Production provider adapter unavailable; mock injected at worker boundary, not adapter protocol |
| F27 | Exact frozen note injection and both adversarial perturbations passed | No live provider exercise |
| F28 | Lease fencing, total budget and killed-worker reclaim passed | No provider-specific retry exercise |
| F29 | Concurrent reservation and timeout retention passed | Synthetic reservations only; no real billing |
| F30 | Corrupted pinned snapshot actual replay refusal and restoration passed | None identified in this operation-level check |
| F31 | All five reset guard tests passed; prior T38 owned reset remains verified | Owner-local exercise remains separate |

Ruff I001 caused backend bootstrap, container parity and clean-candidate parity failure; formatting corrected in ca48884. Rerun pending. T26 remains STALE; do not represent the above as full acceptance, a live provider test, or authorization. No provider calls.

## Checkpoint 62 — F23 closure

Actual exact-head 1f5a672 run 46262310927/job 141344531238: 292 passed, seven warnings. The newly added F23 same-merchant concurrent apply test passed, including exactly one approved-basis link, one new revision, idempotency, unchanged unrelated case business state/historical observation and expected pointer advancement. Four F26 synthetic boundary controls also passed again. Original selected log lines archived in `docs/audit/T26_CP62_EXECUTION.json`. F23 gap closed; F26 provider-specific adapter unavailable, T26 stays STALE. Backend bootstrap and strict direct receipt audit passed; current containerized/clean candidate/Compose workflows were not yet complete at inspection. No release or provider approval.

## Checkpoint 73 — BASE scope reconciliation

Locked T26 explicitly requires budget/timeout fixture, F17–F31/H10, disabled LIVE 503, independent DB state, offline benchmark and no secret output. Frozen F26 calls for an authorized mock timeout test; actual provider protocol and paid/live proof are FULL T25/T27, not hard BASE prerequisites. Prior crosswalk conservatively required a provider-specific mock adapter, but this is not stated in the BASE contract. Actual synthetic authorization/real reservation + mocked timeout through the actual worker failure handler, both LIVE modes disabled, explicit FIXTURE browser mode and no fallback/retry/write are accepted as BASE only. No production adapter implemented or enabled. Exact head 09bc809 run 46449544997: 306 tests, seven warnings; offline 46449545333 and secret scan 46449545312 passed. F31 positive isolated reset retained from T38. All scenario test IDs and run/log evidence archived. No final human or local acceptance implied.
