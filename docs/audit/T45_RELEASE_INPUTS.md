# T45 Release-Decision Inputs (Pre-Decision Evidence Assembly)

**Status:** **`T45 NOT_STARTED` — NO RELEASE VERDICT ISSUED.**
This document compiles all verified technical inputs required by `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md` (T45, §0.1, §9.2, §11.3) and `TASK_LEDGER.csv` as of the CP107 baseline (`53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b` / runtime `32516b8e31103ca93acb7056f3f109a4f09be829`) and CP108 R1/R2/R3 consolidation & `T40` closure (`40/40` direct verified receipts, `4` remaining BASE blockers `T29, T41, T42, T44`). It does **not** issue a release classification, mark `T44` or `T45` `PASS`, waive any dependency gate, or substitute for the mandatory independent human semantic review under ADR-005.

---

## 1. Candidate SHAs & Repository State

- **Runtime candidate SHA:** `32516b8e31103ca93acb7056f3f109a4f09be829` (`CP106: fix PowerShell 5.1 runner quoting/stderr handling and document LF clone`)
- **CP107 receipt-archived baseline SHA:** `53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b` (`CP107: archive T01/T52/T37/T39 local receipts and update ledger [skip ci]`; ancestor check `git merge-base --is-ancestor 32516b8 53316b6` = exit `0`; diff is strictly ledger/status/CP107 receipt & evidence JSONs).
- **Consolidation branch:** `engineering/controlled-resolution` (CP108 consolidates R1/R2/R3 documentation/audit packets and accepts `T40` over `53316b6`).
- **Locked v2.2-A1 blueprint integrity (`check_blueprint_contract.py` on LF checkout):** `PASS` (exit `0`; `AGENTS.md` `40e8250e...`, `AUDIT_REMEDIATION.md` `6feca08f...`, `RECONCILEOPS_FROM_ZERO_TO_RELEASE.md` `5e728c4d...`, ADR-005 git blob `ad68edeb1bf760c8996c020669a6f2a467150bd9`, 52-task plan SHA-256 `344154dd8a69fb629ab590a31dc95fe673fbe3d6cf9588fc52a13df08a833a2b`).
- **Tracked secret scan (`scripts/scan_secrets.py`):** `PASS` (exit `0`, 842 files, 0 findings; CP107 `T37` also scanned `--build frontend/.next`: 1081 files, 0 findings).
- **Release authorization flag:** `false` (no remote push, merge, deployment, or live spend authorized).

---

## 2. Gate Outcomes & Ledger Accounting (`check_release.py` & `audit_receipts.py`)

### 2.1 Automated Gate Checker Results (`53316b6` CP107 Baseline & CP108 `T40` Closure)

| Gate / Checkpoint | Checker Metadata Eligibility | BASE Blockers | FULL Blockers | Human Release Review Required | Release Authorized |
|---|---|---|---|---|---|
| **G1** (`53316b6` & CP108) | `FULL_AGENT` | `0` (`[]`) | `0` (`[]`) | `true` | `false` |
| **G2** (`53316b6` & CP108) | `NOT_RELEASED` | `1` (`T29`) | `2` (`T25`, `T27`) | `true` | `false` |
| **G3** (CP107 `53316b6` historical) | `NOT_RELEASED` | `5` (`T29`, `T40`, `T41`, `T42`, `T44`) | `4` (`T25`, `T27`, `T36`, `T43`) | `true` | `false` |
| **G3** (CP108 post-`T40` closure) | `NOT_RELEASED` | `4` (`T29`, `T41`, `T42`, `T44`) | `4` (`T25`, `T27`, `T36`, `T43`) | `true` | `false` |

*(For provenance: on pre-archive runtime SHA `32516b8`, `check_release.py --gate G3` reports 41 BASE blockers and 4 FULL blockers because CP107 `T01`/`T37`/`T39`/`T52` receipts were committed in `53316b6`.)*

### 2.2 Historical Checkpoint Decisions Retained
- **`T06` (`docs/receipts/T06/decision-001.json`):** `LIVE_BLOCKED`, mode `RULES_FIRST_WITH_OFFLINE_FIXTURE_DIAGNOSTIC`, `external_requests: 0`, `authorized_spend_usd: 0`.
- **`T17` (`docs/receipts/T17/decision-001.json`):** `G1_BLOCKED_REPAIR_BASE_FIRST` (audited at `794616a` when `T01` was still unverified).
- **`T30` (`docs/receipts/T30/decision-001.json`):** `G2_BLOCKED_RULES_FIRST_OFFLINE_FIXTURE_ONLY` (audited at `794616a`).

### 2.3 Task & Hours Accounting (52 Work Packages / 101.5 Planned Hours)
- **CP107 historical baseline (`53316b6`):** `39 / 48` PASS (`84.5h / 101.5h` = `83.25%`); `42 / 52` including 3 decisions (`86.0h / 101.5h` = `84.73%`); `10` open/blocked tasks (`15.5h`).
- **CP108 post-`T40` closure (`40/40` direct verified receipts):**
  - **Verified `DONE`/`PASS` receipts:** `40 / 48` non-checkpoint tasks (`85.5h / 101.5h` = **`84.24%`** of total hours; `40 / 44` BASE tasks = `90.91%` of BASE task count; `85.5h / 92.5h` = `92.43%` of BASE hours).
  - **Completed `CHECKPOINT` decisions (`DONE`/`NOT_APPLICABLE`):** `3 / 4` checkpoints (`T06`, `T17`, `T30` = `1.5h`). Including decisions: `43 / 52` tasks (`87.0h / 101.5h` = **`85.71%`**).
  - **Open / Blocked tasks (`9` tasks, `14.5h`):** `4` open BASE tasks (`T29`, `T41`, `T42`, `T44` = `7.0h`), `1` open G3 checkpoint (`T45` = `0.5h`), and `4` blocked/open FULL tasks (`T25`, `T27`, `T36`, `T43` = `7.0h`).

---

## 3. Raw Receipt Inventory (39 CP107 Strict-Verified PASS Receipts + CP108 `T40` Closure = 40/40)

Every CP107 receipt below was verified by `scripts/audit_receipts.py` and independent SHA-256 verification against LF checkout `53316b6` (`0` hash mismatches, `0` command exit mismatches, all `tested_sha` ancestors of both `32516b8` and `53316b6`), and CP108 adds the `T40` PASS receipt (`docs/receipts/T40/CP108-post-t39-triage.json`, `1.0h`, `G3`, `POST_T39_LOCAL_TRIAGE_AND_VERIFICATION`) for **40/40** direct verified receipts:

| Task | Gate | Hours | Tested SHA | Mode | Cmds | Test Nodes | Rel / Ev Files | Receipt Path |
|---|---|---:|---|---|---:|---:|---:|---|
| T01 | G1 | 1.5h | `32516b8` | `LOCAL_LF_CLEAN_CLONE_CONTAINERIZED` | 2 | 0 | 4/1 | `docs/receipts/T01/CP107-local-containerized.json` |
| T02 | G1 | 1.0h | `531e8bf` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 0 | 8/1 | `docs/receipts/T02/T02-prospective-receipt.json` |
| T03 | G1 | 2.5h | `531e8bf` | `REMOTE_EXACT_HEAD_REVALIDATION` | 3 | 124 | 338/1 | `docs/receipts/T03/T03-prospective-receipt.json` |
| T04 | G1 | 2.0h | `c62b9cf` | `REMOTE_CI_IDENTICAL_TREE` | 6 | 6 | 74/1 | `docs/receipts/T04/T04-prospective-receipt-002.json` |
| T05 | G1 | 2.5h | `52bdb09` | `REMOTE_CI_IDENTICAL_TREE` | 3 | 12 | 28/2 | `docs/receipts/T05/runtime-revalidation-001.json` |
| T07 | G1 | 2.5h | `f4ea548` | `REMOTE_EXACT_HEAD_REVALIDATION` | 9 | 16 | 42/1 | `docs/receipts/T07/T07-prospective-receipt.json` |
| T08 | G1 | 2.5h | `f4ea548` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 61 | 37/1 | `docs/receipts/T08/T08-prospective-receipt.json` |
| T09 | G1 | 3.0h | `f4ea548` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 12 | 40/1 | `docs/receipts/T09/T09-prospective-receipt.json` |
| T10 | G1 | 2.0h | `f4ea548` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 4 | 41/1 | `docs/receipts/T10/T10-prospective-receipt.json` |
| T11 | G1 | 3.0h | `01f64d9` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 28 | 203/1 | `docs/receipts/T11/T11-prospective-receipt.json` |
| T12 | G1 | 2.0h | `01f64d9` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 5 | 45/1 | `docs/receipts/T12/T12-prospective-receipt.json` |
| T13 | G1 | 2.0h | `bd24583` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 13 | 82/2 | `docs/receipts/T13/runtime-revalidation-002.json` |
| T14 | G1 | 3.0h | `103612e` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 5 | 100/1 | `docs/receipts/T14/T14-prospective-receipt.json` |
| T15 | G1 | 3.0h | `ee4c32d` | `REMOTE_EXACT_HEAD_REVALIDATION` | 9 | 274 | 345/4 | `docs/receipts/T15/T15-prospective-receipt.json` |
| T16 | G1 | 1.0h | `ee4c32d` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 4 | 7/1 | `docs/receipts/T16/T16-prospective-receipt.json` |
| T46 | G1 | 1.0h | `a34cacc` | `REMOTE_EXACT_HEAD_REVALIDATION` | 4 | 2 | 17/2 | `docs/receipts/T46/T46-prospective-receipt.json` |
| T47 | G1 | 1.0h | `bfa8ad4` | `REMOTE_EXACT_HEAD_REVALIDATION` | 5 | 9 | 97/2 | `docs/receipts/T47/T47-prospective-receipt.json` |
| T48 | G1 | 1.5h | `bfa8ad4` | `REMOTE_EXACT_HEAD_REVALIDATION` | 4 | 3 | 96/7 | `docs/receipts/T48/T48-prospective-receipt.json` |
| T18 | G2 | 2.5h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 17 | 314/1 | `docs/receipts/T18/T18-prospective-receipt.json` |
| T19 | G2 | 2.5h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 12 | 313/1 | `docs/receipts/T19/T19-prospective-receipt.json` |
| T20 | G2 | 3.0h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 52 | 316/1 | `docs/receipts/T20/T20-prospective-receipt.json` |
| T21 | G2 | 2.0h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 5 | 312/1 | `docs/receipts/T21/T21-prospective-receipt.json` |
| T22 | G2 | 3.0h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 27 | 314/1 | `docs/receipts/T22/T22-prospective-receipt.json` |
| T23 | G2 | 2.0h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 11 | 313/1 | `docs/receipts/T23/T23-prospective-receipt.json` |
| T24 | G2 | 2.5h | `99850ac` | `REMOTE_EXACT_HEAD_REVALIDATION` | 2 | 35 | 314/1 | `docs/receipts/T24/T24-prospective-receipt.json` |
| T26 | G2 | 3.0h | `09bc809` | `REMOTE_EXACT_HEAD_BASE_SAFETY_REVALIDATION` | 14 | 306 | 454/2 | `docs/receipts/T26/T26-prospective-receipt.json` |
| T28 | G2 | 2.5h | `bfa8ad4` | `REMOTE_EXACT_HEAD_REVALIDATION` | 10 | 2 | 419/6 | `docs/receipts/T28/T28-prospective-receipt.json` |
| T49 | G2 | 1.5h | `bfa8ad4` | `REMOTE_EXACT_HEAD_REVALIDATION` | 6 | 4 | 95/1 | `docs/receipts/T49/T49-prospective-receipt.json` |
| T50 | G2 | 2.0h | `bfa8ad4` | `REMOTE_EXACT_HEAD_REVALIDATION` | 4 | 2 | 98/3 | `docs/receipts/T50/T50-prospective-receipt.json` |
| T31 | G3 | 2.0h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 14 | 4 | 112/4 | `docs/receipts/T31/CP102-dependency-revalidated.json` |
| T32 | G3 | 2.5h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 7 | 1 | 112/4 | `docs/receipts/T32/CP102-dependency-revalidated.json` |
| T33 | G3 | 3.0h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 6 | 1 | 116/5 | `docs/receipts/T33/CP102-dependency-revalidated.json` |
| T34 | G3 | 2.0h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 7 | 4 | 112/4 | `docs/receipts/T34/CP102-dependency-revalidated.json` |
| T35 | G3 | 2.5h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 7 | 4 | 112/4 | `docs/receipts/T35/CP102-dependency-revalidated.json` |
| T37 | G3 | 2.5h | `32516b8` | `LOCAL_FULL_CI_AND_SECRET_SCAN` | 2 | 3 | 6/1 | `docs/receipts/T37/CP107-local-ci.json` |
| T38 | G3 | 2.5h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 8 | 7 | 122/3 | `docs/receipts/T38/CP102-dependency-revalidated.json` |
| T39 | G3 | 2.0h | `32516b8` | `LOCAL_CLEAN_CLONE_FOUR_SERVICE_DRILL` | 1 | 1 | 5/1 | `docs/receipts/T39/CP107-clean-clone-drill.json` |
| T51 | G3 | 1.0h | `2318e5d` | `REMOTE_CP102_DEPENDENCY_SECURITY_REVALIDATION` | 7 | 1 | 112/5 | `docs/receipts/T51/CP102-dependency-revalidated.json` |
| T52 | G3 | 1.0h | `32516b8` | `LOCAL_CLEAN_CLONE_DOCKER_REVALIDATION` | 1 | 14 | 126/1 | `docs/receipts/T52/CP107-local-revalidated.json` |

---

## 4. Supervised Ranker Version, Digests, Evidence-Budget Metrics & Negative Results

- **Model version:** `ranker-v1` (8 bounded visible-evidence features, `StandardScaler` + L2 `LogisticRegression`, `C=10.0`, `class_weight=null`, `seed=42`; offline shallow `RandomForestClassifier` challenger + `RANDOM` sanity baseline).
- **Frozen manifest digest (`artifacts/models/ranker-v1/manifest.json`):** `673598f1525ec949112e954c22cf193ce31bb1e0ad1c0546a9acc8d3b74aa1c2`
- **Frozen payload digest (`artifacts/models/ranker-v1/ranker.json`):** `4d241687b30e2fe651d44302324b8206943e2067499bbb3d58157a210612a9b0`
- **Corpus (`datasets/ranking/manifest.json`):** `ranking-v1` (`120` contexts across `6` disjoint template families; `TRAIN` 60 [44 pos / 16 no-pos], `VALIDATION` 20 [14 pos / 6 no-pos], `TEST` 40 [30 pos / 10 no-pos]; `1,076` pairs, `100` positives, `32` no-positive contexts).
- **Selected runtime policy:** `HEURISTIC` (`grid_index=3`, weights `[0.15, 0.15, 0.35, 0.15, 0.05, -0.05, -0.05, -0.05]`).
- **Selection rule & negative validation result:** Learned logistic ordering is promoted only if validation Recall@3 exceeds heuristic by `>= 0.03` absolute with non-decreasing MRR. On `VALIDATION` (14 positive contexts), both Heuristic and Logistic achieved `0.7500` Recall@3 (`gain = 0.0000`), MRR `0.6452` vs `0.6655`, AP `0.2673` vs `0.2708` (`Forest`: Recall@3 `0.3929`, MRR `0.3964`, AP `0.1948`). Consequently, **`HEURISTIC` remains selected**; TEST was never used for selection.
- **Frozen held-out TEST metrics (40 contexts, 1,432 paired rows; verified by `scripts/verify_ranking.py`):**

| Policy | Recall@1 | Recall@3 | Recall@5 | MRR | AP (scored pool) | Precision@3 | Budget-3 Success | Mean Insp. (Success) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Heuristic** (selected default) | `0.3167` | `0.8000` | `1.0000` | `0.6000` | `0.2522` | `0.2889` | `26/30` | `1.846` |
| **Logistic** (experimental) | `0.4667` | `0.9667` | `1.0000` | `0.7306` | `0.5709` | `0.3667` | `29/30` | `1.552` |
| **Forest** (offline challenger) | `0.0500` | `0.3167` | `0.8500` | `0.3364` | `0.1427` | `0.1222` | `11/30` | `2.000` |
| **Random** (sanity) | `0.0000` | `0.2167` | `0.4667` | `0.2439` | `0.0887` | `0.0889` | `8/30` | `2.375` |

- **Per-family TEST Recall@3 (Heuristic -> Logistic):** `account-migration-alias` (`20` ctx / `15` pos): `0.8667 -> 0.9333`; `incident-chronology` (`20` ctx / `15` pos): `0.7333 -> 1.0000`. All 10 no-positive TEST contexts reported separately (zero fabricated recall).
- **Reproduction parity:** CI (`T48`): byte-identical (`max_learned_score_delta = 0.0` over 718 train/val pairs). CP107 Windows Docker (`T52`): 33/33 parameters reproduce within `5.15e-14`, `max_learned_score_delta = 1.942890293094024e-14` (`<= 1e-8`), `HEURISTIC` selected.
- **Hypothesis separation & negative findings:**
  - **H1 (Retrieval ranking):** Observed TEST improvements for Logistic did not clear the predeclared VALIDATION selection bar; 9 concrete budget-3 failure examples are preserved (`RK-AM-008`, `RK-AM-011`, `RK-AM-015`, `RK-AM-019`, `RK-IC-002`, etc.).
  - **H2 (Live adaptive agent benefit):** **Untested / Blocked** (`LIVE` disabled, `T25`/`T27`/`T36` blocked).
  - **Offline financial investigation regression (`T28` / `OFFLINE_HELDOUT_V1.md` vs `OFFLINE_REGRESSION_RECONCILIATION.md`):** Initial run produced `0/6` valid proposals (`6/6` wrong abstentions, `12/12` classification) for both `RULES` and `FIXTURE` due to `lookup_key != event.source_reference`. After the documented engineering interpretation (`docs/audit/PROVIDER_MAP_COMPATIBILITY.md`), `T28` and CP107 `32516b8` offline runs both achieve `6/6` valid proposals, `6/6` appropriate abstentions, `18/18` required evidence recall, `12/12` classification, `0` errors/blocked/forbidden per arm (`labels_sha256` `793c8947...`). Both historical and corrected results remain retained; this is regression on exposed cases, not fresh generalization.

---

## 5. Verified vs. Unverified Modes & Limitations

- **Verified modes:** Deterministic reconciliation (`CURRENT` & pinned `REPLAY`), `RULES` investigator, offline scripted `FIXTURE` investigator (four Compose services, worker lease/fencing, independent verifier, maker-checker approval, atomic apply).
- **Unverified / explicitly disabled modes:** `FIXED_LIVE` and `AGENT_LIVE` (return HTTP `503` by design when `LIVE_ENABLED=false` / `LLM_MODE=disabled`; zero real provider requests or live spend).
- **Key limitations & audit notes:**
  1. **Synthetic AI-assisted ground truth:** All financial scenarios (`58` cases) and ranking contexts (`120` contexts) use AI-assisted synthetic data; same-agent authorship and visibility are disclosed per ADR-005. Independent human semantic review at `T44` has **not yet occurred**.
  2. **Small denominators:** `12` held-out financial cases (`6` actionable, `6` abstention) and `40` TEST ranking contexts (`30` positive, `10` no-positive) do not support statistical significance claims or real-world analyst ROI claims.
  3. **Diagnostic-script & footnote observations:**
     - `scripts/check_oracle_submission.py datasets/manifests/labels-v1.json` exits `1` on `schema_version`/`human_author`/`authored_at_utc` because `labels-v1.json` retains its pre-engine `PRE_ENGINE_FREEZE_CANDIDATE` header under ADR-005.
     - `docs/receipts/T39/CP107-T39-evidence.json` captures `sql_verification` strings from PowerShell UTF-16LE output (`\u00ff\u00fe...` null-interleaved encoding), though the underlying `clean-drill/sql-verification.log` SHA-256 (`54becc09...`) matches and reads cleanly as UTF-16LE (`sum 1565000 PASS`).
     - `docs/evaluation/RANKER_REPORT.md` line 26 retains historical T50 notes (`211 backend tests`, `0/6` initial held-out outcome); current CP107 baseline runs `306` backend tests and `MODEL_CARD.md` / `OFFLINE_REGRESSION_RECONCILIATION.md` reflect both `0/6` and `6/6`.
     - Windows host checkouts require `core.autocrlf=false` (LF) for byte-exact SHA-256 checks (`check_blueprint_contract.py` and `audit_receipts.py`).

---

## 6. Explicit Separation of Missing Task Blockers

### 6.1 Human-Dependent Blockers (Required for `LIMITED_WORKBENCH` and `FULL_AGENT`)
- **`T29` (`NOT_STARTED`, 1.5h):** Developer must independently trace/modify a money or verifier function, create a failing test, fix it, and record outputs.
- **`T41` (`IN_PROGRESS`, 2.0h):** Agent-executable docs/worked trace/model card reconciled in CP108; hard-blocked by `T29` and pending owner-paced explanatory presentation review.
- **`T42` (`NOT_STARTED`, 1.5h):** Hard-blocked by `T29`; independent developer bug repair without generator solution, manual feature/logistic score calculation, and 33-question defense.
- **`T44` (`NOT_STARTED`, 2.0h):** Hard-blocked by `T41`, `T42`; final clean-SHA regression + **independent human semantic review** per ADR-005.
- **`T45` (`NOT_STARTED`, 0.5h):** Final release decision checkpoint after `T44`.

*(Note: `T40` [1.0h] post-`T39` triage & issue register closure is completed in CP108 via `docs/audit/T40_REMAINING_ISSUES.md` and `docs/receipts/T40/CP108-post-t39-triage.json`.)*

### 6.2 Authorization-Dependent Blockers (Required Only for `FULL_AGENT`; Must Not Block `LIMITED_WORKBENCH`)
- **`T25` (`BLOCKED`, 2.0h):** Requires explicit owner approval of provider, model, synthetic-only policy, and request/token/USD budget caps.
- **`T27` (`BLOCKED`, 1.5h):** Requires `T25` and authorized live paired perturbation test.
- **`T36` (`BLOCKED`, 2.5h):** Requires `T25`, `T27` and authorized live A/B/C held-out campaign.
- **`T43` (`NOT_STARTED`, 1.0h):** Requires explicit owner authorization to push the final reviewed candidate SHA to GitHub for remote CI verification.
