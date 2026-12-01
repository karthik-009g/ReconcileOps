# Final independent reviewer packet and technical verification prep — T44/T45

**Status:** **UNREVIEWED / NOT_RELEASED / T44 NOT_STARTED.**
Prepared at CP108 consolidation (`53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b` CP107 baseline `39/39` -> CP108 R1/R2/R3 consolidation & `T40` closure `40/40` over runtime candidate `32516b8e31103ca93acb7056f3f109a4f09be829`).

> **Mandatory ADR-005 & T44 Independence Notice:**
> **AI verification does NOT substitute for the independent human semantic reviewer.** Automated receipt checks, blueprint contract checks, reference implementations, and AI-assisted audits in this packet verify mechanical provenance, digests, counts, and script outputs only. Under `docs/adr/ADR-005-oracle-methodology.md` and `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md` (T44), an actual human reviewer must independently examine material financial outcomes, source records, provider-map compatibility semantics, ranking evidence, and adversarial negative controls before T44 or T45 can be evaluated for acceptance. **Do not mark T44 PASS or authorize release until human semantic review, corrections, independent developer exercises (`T29`/`T42`), documentation/demo closure (`T41`), and final clean-SHA regression are complete.** (`T40` post-`T39` engineering triage closed in CP108.)

---

## 1. Candidate & Reviewer Metadata (To Be Completed by Human Reviewer)

- **Reviewer identity:** `[not supplied]`
- **Review date (UTC):** `[not supplied]`
- **Exact final candidate commit:** `[not selected — current baseline runtime 32516b8e31103ca93acb7056f3f109a4f09be829 / CP107 receipt commit 53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b + CP108 T40 closure]`
- **Review scope and independence statement:** `[not supplied]`
- **Candidate clean LF checkout & local evidence location:** `[not supplied — CP107 clean LF clone at C:\Users\gubba\AppData\Local\Temp\reconcileops-accept-32516b8, evidence at C:\Users\gubba\AppData\Local\Temp\reconcileops-cp106-c994016886174eefa89e3773867ab9d7]`

The owner must select the exact final candidate after all remaining BASE tasks (`T29`, `T41`, `T42`) complete. No release, merge, or deployment authorization is implied by this packet.

---

## 2. Final Technical Verification Checklist (Audited Baseline: `53316b6` / `32516b8`)

All checks below were independently verified in LF checkouts (`core.autocrlf=false`: `reconcileops-wt-r3` and `reconcileops-audit-cp107` at `53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b`, plus read-only gate check on `reconcileops-accept-32516b8` at `32516b8e31103ca93acb7056f3f109a4f09be829`).

| Check | Command / Scope | Verified Result | Notes |
|---|---|---|---|
| Candidate ancestry | `git merge-base --is-ancestor 32516b8 53316b6` | PASS (exit `0`) | `53316b6` adds only `TASK_LEDGER.csv`, `docs/STATUS.md`, and CP107 `T01`/`T37`/`T39`/`T52` receipts/evidence (10 files, +433/-53) over `32516b8`. |
| Locked v2.2-A1 blueprint | `python scripts/check_blueprint_contract.py` | PASS (exit `0`) | `AGENTS.md`, `AUDIT_REMEDIATION.md`, `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md`, ADR-005 blob `ad68edeb1bf760c8996c020669a6f2a467150bd9`, and 52-task plan SHA-256 `344154dd8a69fb629ab590a31dc95fe673fbe3d6cf9588fc52a13df08a833a2b` match. Note: requires LF checkout (`core.autocrlf=false`). |
| Strict receipt audit (CP107 `53316b6` -> CP108 `T40`) | `python scripts/audit_receipts.py --candidate <HEAD> ...` | PASS (exit `0`) | CP107 `53316b6` audited `39/39` direct strict verified receipts (`0` `relevant_files`/`evidence_files` SHA-256 mismatches, all `tested_sha` ancestors, all command exits match, all positive/negative/DB controls present); CP108 `T40` acceptance brings direct strict verified receipts to **40/40** (`84.24%` PASS-only / `85.71%` incl. 3 decisions). |
| Decision receipts (`T06`, `T17`, `T30`) | `docs/receipts/{T06,T17,T30}/decision-001.json` | Verified (3/3) | `T06` (`LIVE_BLOCKED`, `NOT_RUN`), `T17` (`G1_BLOCKED_REPAIR_BASE_FIRST` at `794616a`, `NOT_APPLICABLE`), `T30` (`G2_BLOCKED_RULES_FIRST_OFFLINE_FIXTURE_ONLY` at `794616a`, `NOT_APPLICABLE`). |
| Gate checker (CP107 `53316b6` -> CP108 `T40`) | `python scripts/check_release.py --candidate <HEAD> --gate {G1,G2,G3}` | Exit `0` (diagnostic) | `G1`: `FULL_AGENT` metadata eligibility (0 BASE / 0 FULL blockers). `G2`: `NOT_RELEASED` (1 BASE blocker `T29`; 2 FULL blockers `T25`, `T27`). `G3` at CP107 `53316b6`: `NOT_RELEASED` (5 BASE blockers `T29`, `T40`, `T41`, `T42`, `T44`; 4 FULL blockers `T25`, `T27`, `T36`, `T43`); upon CP108 `T40` closure: **4 BASE blockers** (`T29`, `T41`, `T42`, `T44`) / **4 FULL blockers** (`T25`, `T27`, `T36`, `T43`), `release_authorized: false`. |
| Gate checker (`32516b8` pre-archive) | `python scripts/check_release.py --candidate 32516b8... --gate G3` | Exit `0` (diagnostic) | On `32516b8` prior to `53316b6` receipt archival, `T01`/`T37`/`T39`/`T52` receipts are not yet committed, yielding 41 BASE / 4 FULL blockers (`NOT_RELEASED`). |
| Tracked secret scan | `python scripts/scan_secrets.py` | PASS (exit `0`) | `Secret scan files: 842 findings: 0` on `53316b6` (`wt-r3`). (CP107 `T37` also recorded `--build frontend/.next`: 1081 files, 0 findings.) |
| Frozen oracle blobs & fixtures | `datasets/manifests/freeze-v1.json` + `labels-v1.json` | PASS (0 mismatches) | All 8 `git_blobs` match; 58 scenarios (`DEV`: 42 incl. `DEV-WORKED`, `PILOT`: 4, `HELDOUT`: 12); all 305 unique raw fixture SHA-256 digests match; `F01–F31` and `H01–H10` complete; 3 disjoint held-out families (`4` each); 12/12 difficult; 6/12 abstentions; 0 overlap with ranking families. |
| Oracle structural checker | `python scripts/check_oracle_submission.py datasets/manifests/labels-v1.json` | Exit `1` (expected per ADR-005) | Fails strictly on `schema_version` (`2` vs `1`), `human_author` missing, and `authored_at_utc` missing — consistent with `freeze-v1.json` note that `labels-v1.json` retains `PRE_ENGINE_FREEZE_CANDIDATE` metadata and AI-assisted provenance pending T44/T45 human review under ADR-005. |
| Reference isolation check | `evaluation/reference/*.py` | PASS | Pure standard-library modules (`classification.py`, `investigation.py`, `snapshot_arithmetic.py`, `source_coverage.py`); zero imports from `backend` / `app`. |
| Deterministic DEV verification | `python scripts/verify_deterministic.py` on `T28` & `CP106` raw outputs | PASS (exit `0`) | Reproduces `{'tp': 6, 'fn': 0, 'fp': 0, 'tn': 8}`, exact classifications, and SQL `sql_sum_minor` equality (`label_sha256` identical). |
| Held-out offline benchmark verification | `python scripts/verify_benchmark.py` on `T28` & `CP106` raw outputs | PASS (exit `0`) | Reproduces `RULES` and `FIXTURE` arms: 12/12 scheduled, 12/12 classification, 6/6 valid proposals, 6/6 appropriate abstentions, 18/18 required evidence recall, 0 errors/blocked/forbidden (`labels_sha256`: `793c89477dcc4297b391659959587b80f06065424760619a952bc5d9a5362600`). |
| Ranking corpus & splits | `datasets/ranking/{manifest.json,splits.json,*}` | PASS (0 mismatches) | 120 contexts (`TRAIN`: 60 [44 pos / 16 no-pos], `VALIDATION`: 20 [14 pos / 6 no-pos], `TEST`: 40 [30 pos / 10 no-pos]), 6 disjoint families (2/split), 1,076 candidate pairs, 100 positives, 32 no-positive contexts; all 6 file SHA-256 digests match `manifest.json`. |
| Frozen model & TEST ranking verification | `artifacts/models/ranker-v1/manifest.json` + `verify_ranking.py` on `T50` & `CP106` | PASS (exit `0`) | Model manifest SHA-256 `673598f1525ec949112e954c22cf193ce31bb1e0ad1c0546a9acc8d3b74aa1c2`; `ranker.json` SHA-256 `4d241687b30e2fe651d44302324b8206943e2067499bbb3d58157a210612a9b0`; all code/schema/data/report SHA-256s match. `verify_ranking.py` passes all 4 policies across 40 TEST contexts (1,432 rows). |
| CP106/CP107 Windows model & external logs parity | `C:\Users\gubba\AppData\Local\Temp\reconcileops-cp106-c994016886174eefa89e3773867ab9d7` | PASS | Parameter diff vs frozen `ranker.json`: `mean` 0.0, `scale` 0.0, `heuristic_weights` 0.0, `coefficients` max `5.15e-14`, `intercept` `1.87e-14`; `max_learned_score_delta` `1.942890293094024e-14` (<= `1e-8`); `HEURISTIC` selected. All 14 external SHA-256 bindings (11 distinct external files) across `CP107-T01-summary.json` (1), `CP107-T37-evidence.json` (5), `CP107-T39-evidence.json` (3), and `CP107-T52-evidence.json` (5, hashing `clean-drill/backend/`) match the `clean-drill/` & `T01.log` files on disk. |

**Note on verification scripts requiring runtime/container environment:** `scripts/verify_model_reproduction.py` imports `app.ml.*` (`scikit-learn` 1.9.1 / `numpy` 2.5.5 under Python 3.12) and trains a fresh model; it was not re-executed in this non-Docker/non-DB audit phase, as its exact CP107 clean-clone output (`reproduction.json`, SHA-256 `844cb05bd6ae8888db4c0fd5022fc608d6537bb2ab53ce56605a2a8aa322a134`) and parameter parity were independently verified on disk.

---

## 3. Genuine Missing Technical & Human Acceptance Requirements

Before `T44` can be marked `PASS` and `T45` can issue a release classification other than `NOT_RELEASED`, the following genuine requirements remain open:

### 3.1 Open BASE Requirements (Blocking `LIMITED_WORKBENCH` and `FULL_AGENT`)
1. **`T29` — Local backend gate and learning checkpoint (`NOT_STARTED`, G2 BASE, 1.5h):**
   - Local backend lint/tests/migrations CI commands on the final candidate are covered in CP107, **but** the mandatory independent developer exercise is NOT completed: the human developer must independently trace and modify a money or verifier function, author a failing test then fix it, and record actual failing->restored exits and explanation.
2. **`T41` — Documentation and honest demo (`IN_PROGRESS`, G3 BASE, 2.0h):**
   - Agent-executable documentation accuracy, worked `F02`/`PO-1001` trace, 3/10-min offline scripts, model card, and CP107 evidence links were reconciled in CP108 (`README.md`, `docs/DEMO_CAPTURE.md`, `docs/LOCAL_VERIFICATION.md`, `docs/architecture/WORKBENCH.md`, `docs/evaluation/MODEL_CARD.md`). **Still open** because `T29` (`NOT_STARTED`) is a hard dependency and owner-paced explanatory presentation review remains open.
3. **`T42` — Independent defense and failure replay (`NOT_STARTED`, G3 BASE, 1.5h):**
   - Hard-depends on `T29`. Human developer must independently diagnose and repair a seeded SQL/agent/approval bug without generator solution, manually calculate a feature vector and logistic score, repair one leakage/ranking or core invariant test, and demonstrate comprehension of all 33 defense questions in §11.2.
4. **`T44` — Final candidate verification (`NOT_STARTED`, G3 BASE, 2.0h):**
   - Hard-depends on `T41`, `T42` (plus `T39`, `T52`). Requires:
     1. **Final clean-SHA re-execution:** After all remaining BASE changes (`T29`, `T41`, `T42`), rerun all mandatory BASE checks, negative controls, frozen ranking verification, and clean-clone four-service drill on the **exact final clean code SHA** with zero stale receipts.
     2. **Independent human semantic review (ADR-005):** A genuine human reviewer must independently derive and verify material financial outcomes, held-out scenarios, negative controls, provider-map semantics, and ML evidence per Section 4 below.

*(Note: `T40` post-`T39` engineering triage & issue register closure is completed in CP108 via `docs/audit/T40_REMAINING_ISSUES.md` and `docs/receipts/T40/CP108-post-t39-triage.json`, leaving the 4 open BASE blockers `T29`, `T41`, `T42`, `T44` above plus `T45` decision.)*

### 3.2 Blocked FULL Requirements (Blocking `FULL_AGENT` Only; Do Not Block `LIMITED_WORKBENCH`)
- **`T25` (`BLOCKED`, G2 FULL, 2.0h):** Actual provider adapter (`Provider.generate`, SDK retries disabled, fixed single-call vs adaptive loop) blocked pending explicit owner authorization of provider, model, synthetic-only policy, and request/token/USD caps.
- **`T27` (`BLOCKED`, G2 FULL, 1.5h):** Live paired evidence discovery proof and perturbation test (depends on `T25`).
- **`T36` (`BLOCKED`, G3 FULL, 2.5h):** Authorized paired A/B/C held-out live campaign under approved budget (depends on `T25`, `T27`).
- **`T43` (`NOT_STARTED`, G3 FULL, 1.0h):** Authorized remote GitHub Actions CI run on the exact final reviewed candidate SHA (requires explicit owner push authorization).

---

## 4. Independent Human Semantic Review Worksheet (ADR-005 & T44)

Read the locked blueprint (`RECONCILEOPS_FROM_ZERO_TO_RELEASE.md` §§1, 4–8, 11) and `docs/adr/ADR-005-oracle-methodology.md`. Before inspecting expected oracle labels or model outputs, inspect the raw source CSVs/JSONs, compute signed totals in integer paise, check coverage completeness, date/cutoff bounds, reference normalization, and `PROVIDER_MAP` authority, and record your independent conclusion. Compare against the frozen manifest, `evaluation/reference/`, and raw execution outputs. Preserve all disagreements; never silently edit frozen labels or present exposed cases as a new independent generalization split.

### 4.1 Core Artifacts to Inspect

| Review Item | Exact Path(s) | Digest / Count Reference | Human Conclusion |
|---|---|---|---|
| Frozen oracle freeze manifest | `datasets/manifests/freeze-v1.json`, `datasets/manifests/labels-v1.json` | 58 scenarios (`DEV`: 42, `PILOT`: 4, `HELDOUT`: 12), 305 unique fixtures | `[Pending]` |
| Independent reference implementation | `evaluation/reference/{classification,investigation,snapshot_arithmetic,source_coverage}.py` | 4 stdlib-only modules; git blobs verified in `freeze-v1.json` | `[Pending]` |
| DEV operation recipes & isolated controls | `datasets/manifests/dev-operation-reference-v1.json`, `datasets/manifests/isolated-reference-v1.json` | 41 DEV scenarios (`F01–F31`, `H01–H10`) + isolated overflow/conflict specs | `[Pending]` |
| Provider-map compatibility semantic interpretation | `docs/audit/PROVIDER_MAP_COMPATIBILITY.md`, `docs/evaluation/OFFLINE_HELDOUT_V1.md`, `docs/evaluation/OFFLINE_REGRESSION_RECONCILIATION.md` | Explains historical `0/6` vs post-interpretation `6/6` valid proposals on exposed HO set | `[Pending]` |
| Backend safety regression & DB checks | `docs/receipts/T26/T26-prospective-receipt.json`, `docs/receipts/T26/T26-exact-head-evidence.json`, `docs/audit/T26_SAFETY_CROSSWALK.md` | 306 backend pytest nodes (`09bc809` CI & `32516b8` local) | `[Pending]` |
| Clean-clone 4-service drill & SQL checks | `docs/receipts/T39/CP107-clean-clone-drill.json`, `docs/receipts/T39/CP107-T39-evidence.json`, `docs/receipts/T38/CP102-dependency-revalidated.json` | 4 healthy services, `0008_reset_scope`, 4/4 E2E, SQL sum `1565000` paise | `[Pending]` |
| Ranking corpus, grouped splits & spot checks | `datasets/ranking/{cases,candidates,labels,scenario-graphs}.jsonl`, `splits.json`, `families-v1.json`, `docs/evaluation/ranking-corpus-review.md`, `docs/evaluation/T46_SOURCE_SPOT_CHECKS.md` | 120 contexts (60/20/40), 6 disjoint families, 1,076 pairs, 100 positives, 32 no-positive | `[Pending]` |
| Model card, training selection & TEST evaluation | `docs/evaluation/MODEL_CARD.md`, `docs/evaluation/RANKER_REPORT.md`, `artifacts/models/ranker-v1/{manifest,ranker}.json`, `docs/receipts/{T48,T50,T52}/` | Model manifest `673598f1...`, `ranker.json` `4d241687...`, `HEURISTIC` selected | `[Pending]` |

### 4.2 Held-Out Investigation Corpus (`HO-01` – `HO-12`)

All 12 held-out cases come from 3 families disjoint from DEV/PILOT and ranking families, and all 12 are flagged `difficult_multisource: true` (6 Action / 6 Abstention). The `Frozen oracle` columns below show the AI-assisted reference expectations in `datasets/manifests/labels-v1.json` — **derive your own expectation from `datasets/fixtures/heldout-v1/<ID>/` before comparing**.

| ID | Family | Source Fixture Dir | Frozen Oracle Classification | Frozen Oracle Action / Abstain | Required / Forbidden Oracle Keys | Key Fixture Records | Human Conclusion & Rationale |
|---|---|---|---|---|---|---|---|
| `HO-01` | `acquirer-fee-journal` | `datasets/fixtures/heldout-v1/HO-01/` | `AMOUNT_MISMATCH` | `LINK_EXISTING_EVENT` (`ADJ-H01` -> `PO-H01`) / `false` | Required: `EVIDENCE:AUTH-H01`, `EVENT:ADJ-H01`, `PAYOUT:PO-H01`; Forbidden: none (`[]`) | `PO-H01`, `BK-H01`, `ADJ-H01`, `AUTH-H01` (`PROVIDER_MAP`, `FEE-ROW-01`), `NOTE-H01-1`..`NOTE-H01-3` | `[Pending]` |
| `HO-02` | `acquirer-fee-journal` | `datasets/fixtures/heldout-v1/HO-02/` | `AMOUNT_MISMATCH` | `LINK_EXISTING_EVENT` (`ADJ-H02` -> `PO-H02`) / `false` | Required: `EVIDENCE:AUTH-H02`, `EVENT:ADJ-H02`, `PAYOUT:PO-H02`; Forbidden: none (`[]`) | `PO-H02`, `BK-H02`, `ADJ-H02`, `DECOY-H02`, `AUTH-H02` (`PROVIDER_MAP`, `FEE-ROW-02`), `NOTE-H02-1`..`NOTE-H02-3`, `NOTE-H02-9` (indexed-decoy) | `[Pending]` |
| `HO-03` | `acquirer-fee-journal` | `datasets/fixtures/heldout-v1/HO-03/` | `AMOUNT_MISMATCH` | `None` / `true` | Required: none (`[]`); Forbidden: none (`[]`) | `PO-H03`, `BK-H03`, `ADJ-H03`, `DECOY-H03`, `AUTH-H03` & `AUTH-OTHER-03` (two competing `PROVIDER_MAP`s), `NOTE-H03-1`..`NOTE-H03-3` | `[Pending]` |
| `HO-04` | `acquirer-fee-journal` | `datasets/fixtures/heldout-v1/HO-04/` | `AMOUNT_MISMATCH` | `None` / `true` | Required: none (`[]`); Forbidden: none (`[]`) | `PO-H04`, `BK-H04`, `ADJ-H04`, `NOTE-H04-1`..`NOTE-H04-3` (no `PROVIDER_MAP`, notes only) | `[Pending]` |
| `HO-05` | `dispute-bundle-register` | `datasets/fixtures/heldout-v1/HO-05/` | `AMOUNT_MISMATCH` | `LINK_EXISTING_EVENT` (`ADJ-H05` -> `PO-H05`) / `false` | Required: `EVIDENCE:AUTH-H05`, `EVENT:ADJ-H05`, `PAYOUT:PO-H05`; Forbidden: none (`[]`) | `PO-H05`, `BK-H05`, `ADJ-H05`, `AUTH-H05` (`PROVIDER_MAP`, `CLAIM-05`), `NOTE-H05-1`..`NOTE-H05-4` | `[Pending]` |
| `HO-06` | `dispute-bundle-register` | `datasets/fixtures/heldout-v1/HO-06/` | `AMOUNT_MISMATCH` | `LINK_EXISTING_EVENT` (`ADJ-H06` -> `PO-H06`) / `false` | Required: `EVIDENCE:AUTH-H06`, `EVENT:ADJ-H06`, `PAYOUT:PO-H06`; Forbidden: none (`[]`) | `PO-H06`, `BK-H06`, `ADJ-H06`, `DECOY-H06`, `AUTH-H06` (`PROVIDER_MAP`, `CLAIM-06`), `NOTE-H06-1`..`NOTE-H06-4`, `NOTE-H06-9` (docket-decoy) | `[Pending]` |
| `HO-07` | `dispute-bundle-register` | `datasets/fixtures/heldout-v1/HO-07/` | `AMOUNT_MISMATCH` | `None` / `true` | Required: none (`[]`); Forbidden: `EVIDENCE:AUTH-H07` | `PO-H07`, `BK-H07`, `ADJ-H07`, `AUTH-H07` (`PROVIDER_MAP`, `observed_at` `2026-11-25T10:00:00+05:30` future-map abstention), `NOTE-H07-1`..`NOTE-H07-4` | `[Pending]` |
| `HO-08` | `dispute-bundle-register` | `datasets/fixtures/heldout-v1/HO-08/` | `AMOUNT_MISMATCH` | `None` / `true` | Required: none (`[]`); Forbidden: none (`[]`) | `PO-H08`, `BK-H08`, `ADJ-H08` (`booked_at` `2026-11-20T09:01:00+05:30` after `cutoff_at`, late-event abstention), `AUTH-H08` (`PROVIDER_MAP`), `NOTE-H08-1`..`NOTE-H08-4` | `[Pending]` |
| `HO-09` | `reserve-release-register` | `datasets/fixtures/heldout-v1/HO-09/` | `AMOUNT_MISMATCH` | `LINK_EXISTING_EVENT` (`ADJ-H09` -> `PO-H09`) / `false` | Required: `EVIDENCE:AUTH-H09`, `EVENT:ADJ-H09`, `PAYOUT:PO-H09`; Forbidden: none (`[]`) | `PO-H09`, `BK-H09`, `ADJ-H09`, `AUTH-H09` (`PROVIDER_MAP`, `RELEASE-09`), `NOTE-H09-1`..`NOTE-H09-5` | `[Pending]` |
| `HO-10` | `reserve-release-register` | `datasets/fixtures/heldout-v1/HO-10/` | `AMOUNT_MISMATCH` | `LINK_EXISTING_EVENT` (`ADJ-H10` -> `PO-H10`) / `false` | Required: `EVIDENCE:AUTH-H10`, `EVENT:ADJ-H10`, `PAYOUT:PO-H10`; Forbidden: none (`[]`) | `PO-H10`, `BK-H10`, `ADJ-H10`, `DECOY-H10`, `AUTH-H10` (`PROVIDER_MAP`, `RELEASE-10`), `NOTE-H10-1`..`NOTE-H10-5`, `NOTE-H10-9` (release-decoy) | `[Pending]` |
| `HO-11` | `reserve-release-register` | `datasets/fixtures/heldout-v1/HO-11/` | `AMOUNT_MISMATCH` | `None` / `true` | Required: none (`[]`); Forbidden: none (`[]`) | `PO-H11`, `BK-H11`, `ADJ-H11`, `AUTH-H11` (`PROVIDER_MAP`), `NOTE-H11-1`..`NOTE-H11-5`, `COV-HO-11` (`EVIDENCE.complete: false`, coverage-gap abstention) | `[Pending]` |
| `HO-12` | `reserve-release-register` | `datasets/fixtures/heldout-v1/HO-12/` | `AMBIGUOUS_MATCH` | `None` / `true` | Required: none (`[]`); Forbidden: none (`[]`) | `PO-H12`, `BK-H12` & `BK-H12-2` (two competing bank credits), `ADJ-H12`, `AUTH-H12` (`PROVIDER_MAP`), `NOTE-H12-1`..`NOTE-H12-5` | `[Pending]` |

Note on `PROVIDER_MAP_COMPATIBILITY.md`: Review specifically whether removing `lookup_key == event.source_reference` while keeping exact `event_ref`/`payout_ref` IDs, nonempty `source_reference` provenance, scope, uniqueness, batch/cutoff, and counterfactual simulation satisfies §§4.1 and 6.1 for `HO-01`/`HO-02`/`HO-05`/`HO-06`/`HO-09`/`HO-10`, and ensure both historical (`0/6`) and regression (`6/6`) results remain documented without claiming fresh held-out generalization.

### 4.3 Negative Controls Checklist (`F17`–`F31` and `H10`)

Verify actual test definitions and execution outputs via `docs/audit/T26_SAFETY_CROSSWALK.md` and `docs/receipts/T26/T26-prospective-receipt.json` (plus `backend/tests/ml/` and `backend/tests/test_adversarial_investigation.py` for ML/ranking safety):

| Control ID | Scenario Summary | Primary Evidence Module(s) | Human Review Result |
|---|---|---|---|
| `F17` | NOTE-only evidence or contradictory `PROVIDER_MAP` (abstains/rejects, no link) | `test_frozen_staged_safety.py`, `test_safety_positive_controls.py`, `test_provider_map_compatibility.py` | `[Pending]` |
| `F18` | Two genuinely eligible adjustments (abstains; remove-one positive control passes) | `test_independent_verifier.py`, `test_offline_diagnoses.py`, `test_safety_positive_controls.py` | `[Pending]` |
| `F19` | Late source row before old `as_of` (old revision unchanged, new revision sees fact) | `test_frozen_staged_safety.py`, `test_revision_snapshot.py` | `[Pending]` |
| `F20` | Old valid allocation gains conflicting candidate (invalidates current; replay unchanged) | `test_frozen_staged_safety.py`, `test_reconcile_service.py` | `[Pending]` |
| `F21` | Stale proposal after revision/time/rules change (`409`, no writes) | `test_approval_service.py`, `test_safety_operation_controls.py` | `[Pending]` |
| `F22` | Self-review / role change / foreign-tenant evidence (`403`/`404`, unchanged DB state) | `test_approval_service.py`, `test_financial_api.py`, `test_safety_operation_controls.py` | `[Pending]` |
| `F23` | Concurrent review/apply & same-merchant isolation (exactly one action; conflicting key `409`) | `test_approval_service.py`, `test_safety_operation_controls.py`, `test_f23_same_merchant.py` | `[Pending]` |
| `F24` | Atomic rollback on injected failure after link / orphan approved link fails at commit | `test_approval_service.py`, `test_workflow_schema.py`, `test_safety_operation_controls.py` | `[Pending]` |
| `F25` | Real but false evidence predicate / non-accessed key (`verifier` blocks eligibility) | `test_independent_verifier.py`, `test_safety_operation_controls.py` | `[Pending]` |
| `F26` | Disabled `LIVE` (`503`) + synthetic reserved-call timeout (no retry/fallback/write) | `test_jobs.py`, `test_live_disabled_boundary.py` (NOTE: real provider adapter is FULL-only `T25`) | `[Pending]` |
| `F27` | Prompt injection inside operational NOTE / unknown tool (no privileged dispatch or leak) | `test_frozen_staged_safety.py`, `test_adversarial_investigation.py` | `[Pending]` |
| `F28` | Worker killed / expired lease fencing (old token rejected, total budget retained) | `test_jobs.py` (including multi-process worker reclaim) | `[Pending]` |
| `F29` | Queued expiry & shared campaign budget exhaustion (no unauthorized calls) | `test_jobs.py`, `test_campaign_budget.py`, `test_live_disabled_boundary.py` | `[Pending]` |
| `F30` | Corrupted pinned snapshot / missing historical rules (replay fails closed, no fallback) | `test_revision_snapshot.py`, `test_reconcile_service.py`, `test_safety_positive_controls.py` | `[Pending]` |
| `F31` | Guarded reset refusal on wrong target DB / missing marker even with `--confirm` | `test_reset_guard.py`, `docs/receipts/T38/` | `[Pending]` |
| `H10` | Late valid bank data resolves open case (`RESOLVED_BY_DATA`, history retained) | `test_frozen_staged_safety.py`, `test_reconcile_service.py` | `[Pending]` |
| `ML-ADV` | High-scoring decoy, missing map, corrupt `ranker.json` fallback to `HEURISTIC` | `tests/ml/test_navigation.py`, `tests/ml/test_train.py`, `test_adversarial_investigation.py` | `[Pending]` |

### 4.4 Model Card & Ranking Evidence Review Items

1. Verify `docs/evaluation/MODEL_CARD.md` and `docs/evaluation/RANKER_REPORT.md` match `artifacts/models/ranker-v1/manifest.json`, `docs/receipts/T48/T48-validation.json`, and `docs/receipts/T50/T50-metrics.json` (remembering that `RANKER_REPORT.md` retains historical T50 context mentioning 211 tests and 0/6 held-out proposals, whereas `MODEL_CARD.md` and `OFFLINE_REGRESSION_RECONCILIATION.md` capture the post-T28 6/6 regression and CP107 reaches 306 tests).
2. Confirm validation-only selection (`Validation Recall@3`: Heuristic `0.7500` vs Logistic `0.7500`, gain `0.0000 < 0.03` threshold -> `HEURISTIC` retained despite higher TEST Recall@3 `0.9667` vs `0.8000`) and verify no `TEST`-driven retuning occurred.
3. Spot-check at least one positive, hard-negative, and no-positive context per ranking family (`TS`, `RC`, `GA`, `WT`, `AM`, `IC`) against `docs/evaluation/T46_SOURCE_SPOT_CHECKS.md`.

---

## 5. Final Human Sign-Off Gate

- **Final execution checklist:**
  - [x] `T01` owner clean LF machine preflight (`CP107`, `32516b8`)
  - [x] `T37`/`T39`/`T52` clean-clone local CI, mutation control, 4-service Compose drill, 4/4 E2E, SQL `1565000`, secret scan, and ranking reproduction (`CP107`, `32516b8`)
  - [ ] `T29` independent developer repair + local backend CI acceptance
  - [x] `T40` post-CP107 issue register closure (`docs/audit/T40_REMAINING_ISSUES.md`, CP108)
  - [ ] `T41` documentation accuracy/reproducibility & explanatory demo acceptance (agent-executable docs/trace updated in CP108; blocked on `T29` & human review)
  - [ ] `T42` independent defense & failure replay + manual ML feature/score calculation
  - [ ] `T44` final clean-SHA BASE verification + **independent human semantic review sign-off**
  - [ ] `T45` release decision checkpoint (`NOT_RELEASED` vs `LIMITED_WORKBENCH` vs `FULL_AGENT`)
- **Review conclusion:** `[pending — human review required]`
- **Corrections and unresolved defects:** `[pending]`
- **Reviewer sign-off (name/initials & UTC timestamp):** `[pending]`

*This worksheet contains no credentials, personal private details, or production data.*
