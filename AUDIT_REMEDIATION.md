# ReconcileOps v2.2 — audit remediation register

Source: ReconcileOps_v2_Arena_Next_Pass_Checklist.md, RO-01–RO-31 (original v2.1 audit fixes preserved). All entries below are **SPEC_UPDATED / RUNTIME_NOT_RUN**; addressing a document gap does not establish a working implementation. Product hypotheses, capacity, provider availability and external authorization remain conditional. Original audit preserved.

| ID | Issue | v2.2 contract | Tasks | Acceptance to execute | Status |
|---|---|---|---|---|---|
| RO-01 | The flagship is fully solvable by the deterministic verifier. | §0,5.3,6.3,8.1 | T03,T05,T06,T19,T27,T36 | Three distinct evidence discovery paths + missing authority; strong rules same corpus; paired perturbation; report negative result if no adaptive gain. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-02 | Real-world workflow and synthetic problem diverge. | §0,1,4.1 | T02,T03,T09,T41 | Analyst scenario and synthetic provider mapping, separate declared/computed/bank, no invented source authority or ROI. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-03 | Shared verifier is incompatible with non-agent benchmark arms. | §6.1,8.3 | T19,T20,T28 | RULES/fixed valid zero-tool manifest passes; absent/out-of-scope fails for every arm. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-04 | The benchmark can measure access asymmetry rather than agent ability. | §8.3 | T03,T05,T28,T36 | Same corpus/task/action/verifier; predeclared budgets, raw retrieval/cost, paired rows and unrestricted strong rules baseline. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-05 | Twelve held-out cases and one live trial cannot establish reliable general superiority. | §8.2–8.3 | T03,T28,T36 | Freeze family split, error rows, exact denominators and sample-size caveats; repeat subset if budget. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-06 | Interview proof targets tool count rather than meaningful adaptation. | §6.4,8.1,11.1 | T05,T06,T27,T41 | Actual trace shows changed justified search/abstention after evidence perturbation; no tool-count proxy. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-07 | Circular FK/write-order contract in apply transaction. | §4.2,5.5 | T18,T22 | Legal link→revision→run→action insertion and deferred orphan check; actual PG commit + rollback. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-08 | Direct OPEN→RECONCILED forbidden versus automatic current rerun resolution. | §1.3,5.3 | T12,T18,T22 | Late bank data auto-resolves, stale proposals superseded, recurrence retains history; no manual MATCHED. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-09 | Source-link validation insufficiently explicit on delayed imports. | §5.1 | T09,T15 | Import permutations equivalent, wrong batch/currency/cutoff never becomes eligible. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-10 | Source data completeness is not established by equality. | §4.1,5.1–5.2 | T03,T09,T11,T15 | Missing coverage and coincidental equal totals remain incomplete; complete zero-row bank coverage distinguishable. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-11 | Signed allocation invariant is underspecified. | §1.1,4.2 | T08,T11,T22 | Whole signed links, exact positive match; sign/overflow/min/max/duplicate tests. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-12 | Immutable source rows lack a usable correction/status lifecycle. | §4.1–4.2,5.1 | T07,T09 | Finalized-only; changed same-ID payload rejected, raw attempt and original replay preserved. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-13 | Canonical hashes and replay inputs lack exact serialization/version rules. | §4.3,5.2 | T08,T10,T12,T15 | Stable business-key digests independent of UUID/order; corrupted historical input fails. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-14 | Match classification and case lifecycle need complete precedence table. | §1.3,5.2–5.3 | T11,T12 | Precedence, one logical case, episode recurrence, exact counts, no double exposure. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-15 | Human accepted-exception proposal has no complete creation path. | §0,1.3,5.3,5.6 | T02,T18,T22 | Accepted-exception action intentionally out of scope; no endpoint or fake financial closure. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-16 | Freshness protocol omits exact time/current-observation semantics. | §5.4,6.5 | T21,T22,T24 | Same revision advancing as_of with changed observation invalidates; unchanged facts may preserve; fresh actor and rule check. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-17 | Mandatory action predicates do not automatically validate every diagnostic claim. | §6.1–6.2 | T20,T26 | Cause-specific typed predicates; diagnosis vs eligibility separate; false real evidence rejected. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-18 | Durable job counters, deadlines and recovery lack a fully implementable contract. | §4.2,6.5 | T23,T24,T26 | Persist attempt/total counters/deadline, DB clock, lease fencing and queue expiry; kill/reclaim no stale publish. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-19 | Paid-model budget is aspirational rather than enforceable. | §6.5 | T23,T25,T36 | Disabled live default, prior central reservations, request/token/cost caps across retries; unknown price blocked. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-20 | Job publication and proposal lifecycle sequencing is incomplete. | §5.3,6.4–6.5 | T05,T18,T21,T23,T24 | Pilot only diagnostic, lifecycle before publication; stale attempt cannot overwrite. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-21 | API contract does not fully cover UI evidence navigation. | §5.6,7 | T14,T31,T32,T33 | Payout detail and scoped evidence route; multipart form only; browser actual upload and evidence. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-22 | Auth/proxy and export hardening lack precise acceptance checks. | §7 | T13,T26,T31,T33,T35,T37 | JWT issuer/aud/revocation, proxy allowlist/CSRF, malicious note/size/scope/no secrets, JSON only. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-23 | Reset safety relies on environment flag and confirmation alone. | §9.1 | T38,T39 | DB name + marker + allowed host + confirmation; wrong/unmarked target rejected before delete. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-24 | LIVE failure blocks unrelated fallback and final release decision. | §0.1–0.2,9.2,10.1 | T16,T17,T30,T45 | All FULL blocked still leaves BASE traversable; missing BASE not released; final decision independent. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-25 | Remote CI gate conflicts with no-push authorization. | §0.1,9.1 | T06,T37,T43,T45 | Local CI separated, authorization checkpoint, remote actual workflow SHA/link only if approved. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-26 | Four Compose services but three expected in D19.03. | §2.6,9.1 | T38,T39 | Four services, explicit migration once before app/worker, readiness+worker consumption, pinned images. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-27 | Six verification steps are generic placeholders. | §10.1 | T27,T32,T37,T36,T41,T42 | Replace generic checks with actual live trace, UI DB assertions, secret scan, paired raw rows, README comparison and manual test. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-28 | Historical task receipts can stay PASS after dependent code changes. | §9.2 | T16,T37,T44 | Change relevant code/config/fixture invalidates receipt; corrupt artifact fails; exact candidate regression. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-29 | Independent labels frozen partly after financial implementation. | §8,10.1 | T03,T15,T28 | Pre-engine label commit and independent manually checked outcomes, family split and versioned amendment. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-30 | No credible task-level capacity or buffer. | §0.2,10.1 | T02,T17,T30,T40,T45 | Per-package hours/dependencies, last 3 days reserved for integration/bugs/defense, cut FULL when constrained. | SPEC_UPDATED; RUNTIME_NOT_RUN |
| RO-31 | Portfolio demo timing and learning proof are optimistic. | §11 | T29,T41,T42 | Recorded genuine trace with mode/provenance, timed offline demo, independent failed→fixed test. | SPEC_UPDATED; RUNTIME_NOT_RUN |

## v2.2 interview-gap enhancements — specification only

| ID | Goal / risk | Contract | Tasks | Required runtime proof | Status |
|---|---|---|---|---|---|
| ML-01 | Distinct product contribution without false novelty | §0,8.4.1 | T02,T50,T41 | Budget vs success, separate H1/H2, strong baseline and honest limitations | SPEC_UPDATED; RUNTIME_NOT_RUN |
| ML-02 | Real supervised dataset, not tautological labels | §8.4.2 | T46,T47 | Frozen independent paths, disjoint incident/template groups, no-positive/hard negatives, no label leakage | SPEC_UPDATED; RUNTIME_NOT_RUN |
| ML-03 | Classical ML depth | §8.4.3 | T47,T48 | EDA, train-only scale, logistic/C/class weights, shallow RF challenger, validation selection, artifact parity | SPEC_UPDATED; RUNTIME_NOT_RUN |
| ML-04 | Model not authority | §8.4.4 | T49,T51,T52 | Same pool and scope, exact authority unchanged, false high score/missing map blocked, explicit fallback | SPEC_UPDATED; RUNTIME_NOT_RUN |
| ML-05 | Fair reproducible metrics | §8.4.5 | T50,T36,T44 | Paired held-out raw rows, Recall@k/MRR/AP, pool recall, no-positive and budget, frozen policy in live arms | SPEC_UPDATED; RUNTIME_NOT_RUN |
| ML-06 | Interview ownership and feasible scope | §8.4.6,10,11 | T42,T44,T45 | Independent feature/score and repair, no fake results, exact final candidate receipts, deadline reserve intact | SPEC_UPDATED; RUNTIME_NOT_RUN |

## v2.2-A1 evaluation amendment
ADR-005 changes oracle/relevance-label authorship and independent review timing, not any RO-01–31 runtime acceptance predicate. For RO-01–06, RO-10 and all oracle-dependent tests retain exact family splits, hashes, source-based reference expectations, negative controls, raw failures and independent SQL where applicable. Final release requires documented independent human review. Do not claim independently human-authored labels.
