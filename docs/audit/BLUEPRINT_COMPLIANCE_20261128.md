# Blueprint compliance triage — 28 November 2026

**NOT_RELEASED.** This is an all-52-task and all-37-register-item initial evidence audit, not an exhaustive independent source/semantic certification. Original manual and register reopened from the user-provided locked ZIP. The immutable-plan fingerprint check is run separately. Historical test results remain genuine; all 37 accepted rows require revalidation because no direct strict receipt passed. The ledger moves their current verdict to STALE and preserves original receipts, paths and SHA. 80/101.5 historical planned hours is not current release readiness. No tests or receipts are deleted.

## Reproducible evidence

- Audited branch head `1db74738dc530f4dc33bf1cb644043c528990ec4`; actual CI merge checkout `22539254ba265ece5093eec8a27faa50b90d5734`. GitHub compare reports no changed files. The archive browser test location line numbering does not match connector-returned source line count; reconcile using exact test node IDs and file hashes rather than line numbers.
- [Clean remote drill](https://github.com/karthik-009g/ReconcileOps/actions/runs/46059246604), artifact 15228441208 SHA-256 `6a6c5068dffca378b7b109c5b09f896d383d54a7afd007ae24190436c7b81c3e`, independently downloaded and checked. 218 backend tests, 2 browser journeys, migration 0008_reset_scope, independent SQL 1565000, frozen ranker reproduction. This is remote, not the user's laptop.
- [Direct receipt diagnostics](https://github.com/karthik-009g/ReconcileOps/actions/runs/46059246633), artifact 15227882027 SHA-256 `cc9cdbf6b15fd890e9834e857cf32e91e144bbf6456b062d2b622e70bf967750`, independently checked. 36 incomplete/invalid, 1 incompatible tested SHA, zero strict accepted. G1 18 BASE blockers; G2 30 BASE/2 FULL; G3 44 BASE/4 FULL.
- Heldout: each arm 12/12 classifications, 0/6 valid proposals, 6/6 appropriate abstention. No diagnosis labels in denominator; no live inference. Do not use exposed frozen heldout labels to tune provider-map semantics. Clarify compatibility from source contract and a newly authored DEV example, obtain independent semantic review, retain original results; fresh untouched split needed for new generalization claim.

## Task-by-task evidence and gaps

| Task | Historical status | Direct evidence | Acceptance gap |
|---|---|---|---|
| T01 — Machine and Git readiness | DONE/PASS | Readiness historical; failed native command and missing timestamp/exit; Docker parity remote. | Actual local clean Git/versions/Docker readiness with explicit exits. Container substitute must be explicitly documented. |
| T02 — Freeze scope and source authority | DONE/PASS | Scope ADR and worked integer arithmetic exist; incompatible historical tested SHA. | Verify original locked contract hashes, provenance and scope decisions with developer; rerun documentary assertions on exact candidate. |
| T03 — Freeze reference-checked oracle before engine (ADR-005) | DONE/PASS | Pre-engine frozen manifest/oracle and 124 tests reported; actual DEV/heldout labels consumed by latest drill. | AI-assisted authorship is not independent human oracle. Fresh semantic review of source facts, labels, split and 6 positive authority cases; preserve original freeze. |
| T04 — Backend and PostgreSQL bootstrap | DONE/PASS | Actual migrations, locked uv, PostgreSQL, health/ready failure and independent SQL in backend CI/drill. | Create exact candidate receipt with commands, test IDs, raw evidence and relevant digests; local setup proof separate. |
| T05 — Diagnostic pilot harness without writes | DONE/PASS | Historical frozen pilot 12 tests and 10 diagnostic rows; RULES/FIXTURE only. | Re-run exact frozen pilot, validate actual trace and no-write guarantee; preserve negative inference result. |
| T06 — Provider authorization and pilot decision | DONE/NOT_APPLICABLE | LIVE_BLOCKED decision, no provider calls. | Optional live decision remains blocked; no runtime PASS. |
| T07 — Create core financial schema and migrations | DONE/PASS | Fresh migration 0008; constraint and upgrade tests in current backend suite. | Map each financial constraint and scope/rollback test node, include fresh and upgrade migration outputs. |
| T08 — Strict money, canonical rows and parsing | DONE/PASS | Signed minor-unit engine/parser and intentional sign mutation observed. | Map min/max/overflow/NUL/date/header/permutation node IDs, exact relevant code hashes. |
| T46 — Freeze ranking corpus and grouped labels | DONE/PASS | Frozen grouped ranking corpus, manifest/splits, actual training and grouped TEST report. | Human family spot checks and independent path labels still require review; audit no heldout contamination with actual freeze artifacts. |
| T09 — Immutable import and source link validation | DONE/PASS | Inspected test_import_service.py: atomicity, changed stable ID, identical retry, invalid delayed link, permutations. | Retain exact node IDs and independent persisted state/counts including coverage chain. |
| T10 — Revision snapshot publication | DONE/PASS | Inspected revision_service.py: stored raw digests, source/type/link/coverage validation. | Demonstrate missing/corrupt snapshot refusal, no latest fallback and exact old revision replay with raw independent state. |
| T11 — Pure financial matcher and reconciliation | DONE/PASS | DEV financial raw 27 executed, 3 import-only excluded; SQL arithmetic checked; detection subset 6 TP 0 FP 0 FN 8 TN. | Reconcile every F/H row and exact expected/observed oracle, no generalization inference from DEV metrics. |
| T12 — Persist runs, allocations and case states | DONE/PASS | Inspected test_reconcile_service.py: allocations, late data, recurrence and same-revision time replay. | Verify all state and independent DB assertions on exact candidate and retain relevant hashes. |
| T47 — Feature extraction and EDA | DONE/PASS | Actual EDA and locked feature tests/training; feature schema and model report. | Independent hand calculation and leakage spot checks, exact test nodes and hashes. |
| T13 — Authentication, scoped identity and errors | DONE/PASS | Inspected test_auth.py: forged, expired, wrong audience/merchant, revoked role/version, no business writes. | Exact API node IDs; verify current backend and proxy behavior separately. |
| T14 — Financial API vertical slice | DONE/PASS | Actual TCP HTTP five imports, run, evidence, replay and SQL SUM. Scoped endpoints inspected. | Test full typed contract and paginated audit; prove invalid/missing scope and multipart query-only errors. |
| T15 — Financial regression and reproducible DB drill | DONE/PASS | Actual DEV benchmark and restored arithmetic mutation; actual PG tests. | Exact scenario-to-test crosswalk, raw artifact in repo with digest; no omission of import-only outcomes. |
| T16 — Minimal receipt and gate checker | DONE/PASS | Checker actually rejects all 37 old receipts; direct diagnostic report verified. | Retain checker tests and relevant hashes; check stale/ancestor/dependency handling, exact clean candidate distinction. |
| T48 — Train and select supervised ranker | DONE/PASS | Actual TRAIN/VALIDATION fresh ranker matches frozen 33 params, 718 pairs; heuristic selected. | Retain exact raw training/reproduction and selection criteria, no TEST tuning; digest report. |
| T17 — Financial gate decision | NOT_STARTED/NOT_RUN | G1 direct report: 18 BASE blockers, zero FULL blockers. | Record explicit NOT_RELEASED decision; rerun after evidence reconciliation. |
| T18 — Typed proposals and workflow migration | DONE/PASS | Actual migration and workflow schema tests; deferred orphan and terminal-state controls. | Retain upgrade and fresh PG node evidence, exact constraint/trigger digests. |
| T19 — Evidence tools and manifest | DONE/PASS | Registry schemas, scope, bounded pages, actual manifest tests inspected. | Verify every tool and arm, delivery digest, truncation, fixed context, scoped read-only assertions. |
| T20 — Pure simulator and independent verifier | DONE/PASS | Inspected simulator/verifier tests: false/undelivered evidence, wrong batch, cutoff, competing candidates, missing coverage. | Provider map compatibility semantics unresolved. Need reviewed contract plus DEV proof, not heldout tuning. |
| T21 — Proposal freshness, reviewer authorization and audit | DONE/PASS | Actual approval tests and stale browser journey; new revision/role and same-revision later bank controls. | Retain scoped freshness tests and independent no-write evidence. |
| T22 — Atomic correction and independent verification | DONE/PASS | Actual SQL SUM 1565000, one applied action, duplicate response; approval/rollback/concurrency tests. | Retain exact transaction/constraint/rollback tests and raw state. |
| T23 — Bounded persisted job lifecycle | DONE/PASS | Worker lifecycle and budget tests reported; actual separate worker smoke. | Verify exact expiry/reclaim/fencing/counter caps and DB clock; no live-provider implication. |
| T24 — Integrate offline investigation workflow | DONE/PASS | Actual TCP worker FIXTURE and reviewer apply, browser terminal polling. | Offline job currently only produces association or abstention; no general intelligence. Verify other typed diagnoses where supported and actual trace. |
| T25 — Actual provider adapter and fixed arm | NOT_STARTED/NOT_RUN | No actual provider adapter or approved model call. | BLOCKED: explicit provider/model, synthetic data and spend authorization required. |
| T49 — Integrate ranked read-only evidence navigation | DONE/PASS | Inspected actual ranking registry and ML tests: bounded pool/cursor, exact authority, corrupt fallback. | Prove complete scope/cursor/pool semantics; preserve runtime heuristic and safe JSON loader. |
| T26 — Backend full safety regression | DONE/PASS | 218 real backend tests; actual timeout, adversarial, reset and stale controls; F30 missing-rules test inspected. | Map all F17-F31/H10 individually, including corrupt snapshot and no-write checks; strict evidence not yet complete. |
| T27 — Live paired evidence discovery proof | NOT_STARTED/NOT_RUN | No genuine live paired evidence-dependent trace. | BLOCKED by live provider authorization and adapter. |
| T28 — Independent offline evaluation runner | DONE/PASS | Actual 24 raw offline heldout rows, 12/12 classification per arm, 0/6 valid proposals each, 6/6 appropriate abstention; independently recomputed. | Acceptance is evaluator reproducibility, not accuracy. Diagnosis denominator zero; preserve original labels and results. |
| T29 — Local backend gate and learning checkpoint | NOT_STARTED/NOT_RUN | Remote containerized local-runner parity passes. | Actual user's local commands and independently authored failed-to-fixed exercise required. |
| T50 — Held-out evidence-budget experiment | DONE/PASS | Actual grouped TEST 40 contexts and raw four-policy metrics independently recomputed. | Retain exact raw and five failure analyses, budget curve/no-positive denominators; no claimed learned superiority. |
| T30 — Backend decision | NOT_STARTED/NOT_RUN | G2 direct report: 30 BASE blockers and 2 FULL blockers. | Record explicit NOT_RELEASED decision; no inferred gate clearance. |
| T31 — Frontend scaffold, typed client and safe proxy | DONE/PASS | Frontend lint/unit/build/audit and real Next proxy smoke; exact lock. | New browser-level expired signed session/security controls now implemented, await exact CI and evidence. |
| T32 — Login and imports UI | DONE/PASS | Actual five imports, invalid file refusal and current run; independent SQL counts. | Verify current candidate exact UI response and role separation; local drill still pending. |
| T33 — Cases, evidence and investigation UI | DONE/PASS | Actual evidence click, escaped note, FIXTURE terminal, wrong key and polling controls. | Coverage readiness missing in original UI; added in 85d6c4f, pending CI. Verify case filters/pagination and terminal/error states. |
| T34 — Reviewer and verified apply UI | DONE/PASS | Actual stale 409, separate roles, duplicate apply, verified total and audit. | Backend reject test exists; integrated rejection and same-intent retry behavior should be reviewed; label historical counterfactual correctly. |
| T35 — Critical E2E journey | DONE/PASS | Two actual E2E journeys, screenshots and independent SQL. | Previously missing integrated expired JWT/CSRF/path/cross-tenant negatives; third test added in 85d6c4f, pending CI. Browser rejected-proposal control still to verify. |
| T36 — Authorized held-out campaign | NOT_STARTED/NOT_RUN | No actual authorized A/B/C live campaign. | BLOCKED; frozen offline comparison is not actual live campaign. |
| T51 — Show ranker evidence and comparative demo | DONE/PASS | Actual ranked-notes screenshot, API result, corrupt manifest fallback in previous browser CI. | Compare full order/score/digests, truncation and budget; more than one candidate needed for meaningful ordering demo, exact screenshot receipts. |
| T52 — Adversarial ranker regression and package proof | DONE/PASS | Actual PG adversarial decoy, missing map, corrupt model fallback; native byte-identical retraining; container parity. | Retain exact dependency lock, model and negative test nodes/artifacts; final candidate rerun. |
| T37 — CI, mutation negative controls and secret scan | IN_PROGRESS/NOT_RUN | Remote secret scan and exact mutation negative control/restore; remote local-runner parity. | Run on user's clean local candidate, retained output and secret-redacted artifacts; no local execution claimed. |
| T38 — Compose and guarded seed/reset | DONE/PASS | Four services healthy, actual one-shot migration, worker heartbeat, pinned digests, isolated owned reset positive/negative. | Retain exact build/reset/health/DB evidence; actual user's local clean build still separate. |
| T39 — Clean-clone and release candidate drill | NOT_STARTED/NOT_RUN | Remote clean-candidate parity archive 15228441208: 218 tests, 2 browser journeys, raw evaluation and SQL, PASS. | Local clean clone execution on user's laptop still required; exact candidate/receipt proof, not remote proxy. |
| T40 — Triage and reproduce remaining blockers | NOT_STARTED/NOT_RUN | Concrete triage in this audit: receipt integrity, authority semantics, UI/security coverage, human gates. | Resolve/re-run critical findings and record final prioritization; no formal completion yet. |
| T41 — Documentation and honest demo | NOT_STARTED/NOT_RUN | README and setup documentation exist; raw ML and heldout reports. | Timed genuine demo, data dictionary, final candidate evidence alignment and actual limitations; no claim of live agent. |
| T42 — Independent defense and failure replay | NOT_STARTED/NOT_RUN | No independent developer-authored repair or interview defense. | User must perform independent exercise and explain all 33 questions including ranking math. |
| T43 — Authorized remote CI evidence | NOT_STARTED/NOT_RUN | Remote private PR workflows genuinely pass with authorization for engineering pushes. | Final exact candidate remote result only after T37/T39; no FULL release authorization inferred. |
| T44 — Final candidate verification | NOT_STARTED/NOT_RUN | Exact-head candidate not final; all strict receipts currently invalid or absent. | All BASE tests/receipts, actual local clean candidate and human semantic review; live optional FULL tracked separately. |
| T45 — Release decision and next steps | NOT_STARTED/NOT_RUN | Release not authorized; all formal gates remain uncleared. | Final checkpoint decision must list missing evidence and exact candidate, no automatic deployment. |

The JSON companion preserves the original exact Verification clause and direct receipt status for each task.

## Original remediation and ML register

| ID | Original mapped tasks | Current audit disposition |
|---|---|---|
| RO-01 | T03,T05,T06,T19,T27,T36 | OPEN: no genuine live adaptation; heldout offline proposals 0/6. |
| RO-02 | T02,T03,T09,T41 | PARTIAL: actual synthetic correction, no real-world completeness or ROI claim; demo pending. |
| RO-03 | T19,T20,T28 | PARTIAL: shared verifier manifest tests; strict receipt reconciliation. |
| RO-04 | T03,T05,T28,T36 | PARTIAL: actual paired offline raw rows; live arms not run. |
| RO-05 | T03,T28,T36 | PARTIAL: negative results and denominators retained; human label review and live campaign pending. |
| RO-06 | T05,T06,T27,T41 | OPEN: scripted FIXTURE is not evidence-dependent LLM adaptation. |
| RO-07 | T18,T22 | PARTIAL: actual transaction/rollback/orphan controls; exact receipt pending. |
| RO-08 | T12,T18,T22 | PARTIAL: late-data and stale cases tested; exact receipt pending. |
| RO-09 | T09,T15 | PARTIAL: import permutation and delayed invalid association tests inspected. |
| RO-10 | T03,T09,T11,T15 | PARTIAL: coverage checks in engine; frontend coverage correction pending CI. |
| RO-11 | T08,T11,T22 | PARTIAL: SQL SUM and sign mutation verified. |
| RO-12 | T07,T09 | PARTIAL: immutable ID conflict/atomic import tests inspected. |
| RO-13 | T08,T10,T12,T15 | PARTIAL: snapshot hash validations inspected; corrupt replay exact test mapping pending. |
| RO-14 | T11,T12 | PARTIAL: actual classifications and lifecycle controls; exhaustive row crosswalk pending. |
| RO-15 | T02,T18,T22 | PARTIAL: scope excludes accepted-exception action; no such endpoint in inspected API. |
| RO-16 | T21,T22,T24 | PARTIAL: actual stale approval 409 and later-bank regression. |
| RO-17 | T20,T26 | PARTIAL: typed verifier tests; investigator diagnosis coverage limited. |
| RO-18 | T23,T24,T26 | PARTIAL: separate worker and expiry/kill/reclaim tests; exact receipts pending. |
| RO-19 | T23,T25,T36 | OPEN FULL: live disabled; bounded reservation code/test, no actual paid provider proof. |
| RO-20 | T05,T18,T21,T23,T24 | PARTIAL: actual job publication, stale fencing and approval flow. |
| RO-21 | T14,T31,T32,T33 | PARTIAL: five uploads and evidence UI verified; coverage/pagination acceptance gaps. |
| RO-22 | T13,T26,T31,T33,T35,T37 | PARTIAL: new expired session/CSRF/path/tenant browser controls pending; reject flow remains. |
| RO-23 | T38,T39 | PARTIAL: actual isolated reset, wrong UUID/schema refusal and marker retention. |
| RO-24 | T16,T17,T30,T45 | OPEN: checker rejects all strict receipts; record decision without waiving BASE. |
| RO-25 | T06,T37,T43,T45 | PARTIAL: actual authorized private remote CI; user-local/final candidate separate. |
| RO-26 | T38,T39 | PARTIAL: remote four-service Compose and clean drill passed; local pending. |
| RO-27 | T27,T32,T37,T36,T41,T42 | OPEN: live trace, local secret scan/independent exercises and timed demo pending. |
| RO-28 | T16,T37,T44 | OPEN: 37 invalid/incompatible historical receipts. Revalidation required. |
| RO-29 | T03,T15,T28 | OPEN: pre-engine freeze exists; independent human semantic review not completed. |
| RO-30 | T02,T17,T30,T40,T45 | PARTIAL: actual ledger/plan exists; historical effort estimate is not readiness. |
| RO-31 | T29,T41,T42 | OPEN: independent developer repair and timed genuine demo not completed. |
| ML-01 | T02,T50,T41 | PARTIAL: actual budget/rank results; live H2 and final demo pending. |
| ML-02 | T46,T47 | PARTIAL: grouped frozen corpus; independent human family/path review pending. |
| ML-03 | T47,T48 | PARTIAL: actual EDA, supervised training and reproduced numeric artifact. |
| ML-04 | T49,T51,T52 | PARTIAL: actual adversarial decoy, missing map, corrupt fallback; exact evidence reconciliation. |
| ML-05 | T50,T36,T44 | PARTIAL: actual 40-context TEST grouped ranking and independent recompute; live paired comparison absent. |
| ML-06 | T42,T44,T45 | OPEN: independent developer score/repair and final exact-candidate release evidence absent. |

## Prioritized remediation

1. Confirm contract fingerprints and exact source provenance. Retain original results/receipts. Revalidate earliest dependencies, not a bulk metadata rewrite. A digest cannot substitute for independent semantic approval or missing local commands.
2. Resolve the provider-map compatibility contract with independently reviewed DEV example; never relax financial authority based on held-out labels. Add typed diagnosis behavior only from explicit source predicates.
3. Complete concrete UI/security gaps and actual tests. The coverage/expired-session batch at `85d6c4f19eff29013043c6a5499d67c4957c6ab0` is implementation pending CI.
4. Run actual clean local candidate and independent developer exercises; finish demo and gate decisions. LIVE remains blocked pending explicit model/budget approval. No automatic merge, release or deployment.

## Approved amendment fingerprint reconciliation

Initial original-v2.2-only fingerprint check failed (run 46110520504). Investigation confirmed that all three current amended specification Git blobs and the ADR-005 blob match owner-approved amendment commit `98396404ce3a9671850273df5cd016e26327f3e5`. Independently reconstructed original ZIP's immutable task projection with only the approved T03 and T46 edits: SHA-256 `344154dd8a69fb629ab590a31dc95fe673fbe3d6cf9588fc52a13df08a833a2b`, equal to actual repository CI output. Human semantic review is a final T44/T45 requirement under A1, not a pre-engine human-authorship requirement. No task deleted and no runtime safety predicate waived. Checker now pins the approved A1 files and retains original fingerprints. Browser run 46110391887 passed three journeys (15.4s) and independent SQL; backend run 46110391899 passed 218 tests; frontend run 46110391881 and Compose run 46110391889 passed. These are historical successful implementation checks, not restored strict task receipts.
