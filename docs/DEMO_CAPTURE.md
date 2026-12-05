# T41 — reproducible demonstration capture and offline scripts

This is an unedited automated recording of the **actual** browser, API, worker and disposable PostgreSQL workflow, not a mockup or live agent. The dedicated T41 workflow selects the existing correction journey (`frontend/e2e/demo.config.ts` running the first test in `frontend/e2e/journey.spec.ts`) without changing its assertions. Separate remaining browser journeys are executed without video; independent SQL verification (`python -m scripts.browser_fixture verify`) must pass before the recording is archived. The workflow publishes only the WebM and duration/hash JSON, not fixtures, auth state, cookies, traces, database URLs or raw service logs. Only disposable synthetic identities are used; login password fields are masked. Public artifact requires successful execution; inspect video before portfolio use.

Use actual capture duration, not the outline, in claims. If raw footage exceeds 180 seconds, label actual duration; do not fake timing or insert artificial 90-second waits inside a short clip. No narrator audio is generated automatically. Owner local execution (`T29`/`T42`) and independent human review (`T44`/`T45`) remain separate; `T41` remains `IN_PROGRESS` until `T29` passes and the explanatory presentation is reviewed.

Workflow: `.github/workflows/t41-demo.yml`; capture config: `frontend/e2e/demo.config.ts`. Open successful run artifacts only after verification.

## Worked trace (`F02` / `PO-1001`) grounded in authentic fixture and E2E execution

All routes, labels, and amounts below correspond to `datasets/fixtures/dev-draft-v1/F02/` and `frontend/e2e/journey.spec.ts`:

1. **Login & trust boundary (`/login`)**: Sign in as synthetic `ANALYST`. The Next.js server proxy stores the session in an `HttpOnly` `reconcile_session` cookie (`localStorage` stays empty and `document.cookie` cannot read `reconcile_session`).
2. **Import & negative control (`/imports`)**: Upload malformed `bad.csv` for `EVENTS` → rejected (`p[role=alert].error`) without partial writes. Upload the five frozen `F02` files (`PAYOUTS`, `EVENTS`, `BANK`, `EVIDENCE`, `COVERAGE`) → all five return `201` (`status: SUCCEEDED`). Trigger `Run CURRENT` → creates a pinned reconciliation run.
3. **Discrepancy inspection (`/cases` → `/cases/[id]` for `PO-1001`)**:
   - `PO-1001` (`BATCH-1`, `INR`) declares `1565000` paise (`₹15,650.00`) and bank entry `BK-1` credits `1565000` paise (`₹15,650.00`).
   - Initially linked events sum to `1570000` paise (`₹15,700.00`: `EV-1` `+1700000` payment, `EV-2` `-30000` fee, `EV-3` `-100000` refund), leaving an unexplained difference of **`−₹50.00`** (`-5000` paise), financial classification **`AMOUNT_MISMATCH`**, and all four coverage dimensions `COMPLETE`.
4. **Untrusted navigation vs authoritative support**:
   - Inspect `EVIDENCE:NOTE-1` → `UNTRUSTED_NOTE` (`"Look up reserve notice RSV-1 in report 17"` plus escaped `<img src=x onerror=alert(1)>` test payload; zero injected `<img>` elements in DOM). A `NOTE` is navigation only and cannot authorize a financial link.
   - Run **Rank notes** (`query=RSV-1`) → displays `HEURISTIC · NAVIGATION_RELEVANCE_NOT_AUTHORITY` with explicit budget count (`Delivered 1 of 1 leads (budget 3); 0 remaining.` on standard `F02`, or `Delivered 3 of 4 leads (budget 3); 1 remaining.` on the multi-lead E2E control) and frozen `model_digest` (`Fallback: None — frozen policy`). Missing/corrupt manifest triggers `Fallback: MODEL_UNAVAILABLE_OR_INVALID` while retaining the candidate pool.
   - Inspect `EVIDENCE:MAP-1` → **`TYPED_PROVIDER_MAP`** linking `lookup_key=RSV-1`, `event_ref=EV-4` (`RESERVE`, `-5000` paise), `payout_ref=PO-1001`, `source_reference=REPORT-17`.
5. **Disabled LIVE control vs scripted `FIXTURE` worker**:
   - Select `AGENT_LIVE` → **Start investigation** → refused with **`503 LIVE_DISABLED`** (no outbound model request).
   - Select `FIXTURE` → **Start investigation** → leased PostgreSQL worker (`app.worker`) executes scoped read-only tools, independent verifier (`evidence_verifier.py`), and whole-event counterfactual simulation (`simulation.py`) → terminal `FIXTURE · COMPLETED` and `Verified proposal · PROPOSED` (`LINK_EXISTING_EVENT` `EV-4` → `PO-1001`). Polling stops cleanly on terminal state.
6. **Maker–checker separation, atomic apply, and negative controls**:
   - Analyst self-approval via `POST /api/proxy/proposals/{id}/approve` is denied (`403`); `Approve` button is absent in analyst UI.
   - Log out, sign in as separate `REVIEWER`, enter decision reason, click `Approve` → `Verified proposal · APPROVED`, then `Apply verified correction` → single atomic transaction (`link → new revision → independent run → applied action → audit`) sets financial status **`MATCHED`**, workflow **`RESOLVED_BY_ACTION`**, **`₹15,650.00`**, and `Historical counterfactual — correction applied`. Repeating `POST /apply` with the same `Idempotency-Key` returns the stored `200` result with no duplicate action.
   - Companion Playwright journeys in `journey.spec.ts` and `scripts/browser_fixture.py verify` independently prove: (a) expired cookie `401`, untrusted `Origin`/bad CSRF `403`, cross-tenant `404`; (b) late source import causing `409` stale approval refusal (`Verified proposal · STALE`, `0` approvals, `3` original links); (c) terminal reviewer `Reject` (`REJECTED`, `OPEN`, `AMOUNT_MISMATCH` unchanged, `409` on later apply); and (d) final SQL sum `1565000` paise across `4` links, `5` imports, `1` approval, and `1` applied action.

## Offline 3-minute demonstration script (planned pacing)

- **0:00–0:30 (Problem & scope)**: Explain synthetic INR payout-to-bank reconciliation, why equal totals alone cannot prove `MATCHED`, strict rules-first boundary, `LIVE_ENABLED=false`, and `NOT_RELEASED` status.
- **0:30–1:10 (Import, `PO-1001` discrepancy & evidence separation)**: Show `bad.csv` rejection, 5-file `F02` import, `CURRENT` run (`AMOUNT_MISMATCH`, `−₹50.00`), escaped `UNTRUSTED_NOTE` vs `TYPED_PROVIDER_MAP` (`MAP-1`), and `HEURISTIC` ranked-lead budget display (`NAVIGATION_RELEVANCE_NOT_AUTHORITY`).
- **1:10–2:00 (Disabled LIVE & `FIXTURE` worker proposal)**: Trigger `AGENT_LIVE` → `LIVE_DISABLED` refusal, run `FIXTURE` worker job to `Verified proposal · PROPOSED`, and point out analyst self-approval denial.
- **2:00–2:35 (Reviewer approval & atomic apply)**: Switch to `REVIEWER`, approve and apply (`MATCHED` / `RESOLVED_BY_ACTION` / `₹15,650.00`), and cite idempotency + stale `409` / rejection negative controls.
- **2:35–3:00 (Independent SQL & honest evaluation disclosure)**: Show independent SQL verification (`1565000` paise) and disclose negative initial held-out result (`0/6` → `6/6` same-case regression), validation-selected `HEURISTIC` default (`H1`), and untested `H2` / open `T29`/`T42`/`T44` gates.

## 10-minute engineering walkthrough outline (planned presentation, not a recording)

1. **0:00–1:00 — Domain, scope & Compose architecture**: 4 steady Compose services (`db`, `api`, `worker`, `frontend`), one-shot `migrate` (`0008_reset_scope`), integer paise (`int64` / JS `BigInt`), and `NOT_RELEASED` / `LIVE_ENABLED=false` boundary.
2. **1:00–3:00 — Source immutability, revisions & `CURRENT` vs `REPLAY`**: Canonical digests, `import_batches`, `coverage_manifests`, business time vs publication time, and why `REPLAY` pins historical facts rather than current pointers.
3. **3:00–5:00 — Scoped investigation, worker leases & verifier**: `RULES` vs `FIXTURE` dispatch, worker lease/fencing tokens, `EvidenceAccessManifest`, typed `PROVIDER_MAP` eligibility vs untrusted `NOTE`, and counterfactual simulation.
4. **5:00–7:00 — Maker–checker & atomic apply + negative controls**: Stale `409` on late import, terminal `REJECTED`, analyst `403`, idempotent `POST /apply`, and §5.5 rollback invariants (`test_safety_operation_controls.py`).
5. **7:00–9:00 — Frozen ML ranking & offline investigation results**: 120-context / 6-family corpus, `H1` validation tie (`75.00%` Recall@3 → `HEURISTIC` stays frozen; TEST `80.00%` → `96.67%` not used for selection), 5 concrete TEST misses (`RANKER_REPORT.md`), initial `0/6` held-out negative finding (`OFFLINE_HELDOUT_V1.md`), `6/6` same-case regression (`T28`), and `H2` untested.
6. **9:00–10:00 — Verification receipts, blockers & next steps**: `40/40` direct strict receipts at CP108 `T40` closure (over CP107 `53316b6` `39/39` / runtime `32516b8`), `306` PostgreSQL tests, `1,081`-file secret scan (`0` findings), and explicit remaining human (`T29`, `T41`, `T42`, `T44`, `T45`) and authorization (`T25`, `T27`, `T36`, `T43`) blockers.

## Executed remote capture (checkpoint 72)

[Run 46448690746](https://github.com/karthik-009g/ReconcileOps/actions/runs/46448690746), artifact `t41-synthetic-demo` ID 15393500852. Candidate `c22dd691f337957fd820bca9319ebe6229f49858`. Actual duration `7.88` seconds, `1,019,878` bytes, video SHA-256 `0bdd09a89ce0c46280148a8c483198763a7e0d61125f48679dfd2e2063ddf9f3`. All four real browser journeys and independent SQL passed; CI decoded the capture. See `docs/audit/T41_CP72_CAPTURE.json`. This raw automated clip is far too fast for a narrated three-minute presentation. Preserve as authentic execution evidence, not an already completed explanatory presentation. The 10-minute outline is not a recording.

## Checkpoints 84–86 — independent capture inspection and explanatory draft

Downloaded original artifact `15393500852`; ZIP SHA-256 matched GitHub digest (`7fae35f8060ec532a3631291454c75d61ae7ad59038af231e5bbc14874b41985`), video SHA-256 and byte count matched original metadata. Independently decoded successfully, confirmed `1440×900` and `7.88` seconds, and inspected sampled frames (imports, `PO-1001` discrepancy, rank navigation, offline investigation and reviewer controls). Actual raw clip is not a paced presentation. Created a `94`-second `1920×1080` captioned explanatory draft (`ReconcileOps_Explained.mp4`, `4,710,069` bytes, SHA-256 `2e7dfa03ee085d2252d016b740ef7ae52fb941e7d1aeb8696f12396cd7abe0d8`) from clearly labeled paused frames; no new live execution, fabricated interface or narration. Draft supplied in chat, not stored in repository. See `docs/audit/CP84_86_VERIFICATION.json` for exact fingerprints.

## Local clean-clone browser & SQL verification (checkpoint 107, `32516b8`)

In the CP107 clean LF Windows drill on runtime candidate `32516b8e31103ca93acb7056f3f109a4f09be829` (receipt/ledger commit `53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b`), `scripts/local_full_ci.ps1` exited `0` (`drill-verdict.txt = PASS`, evidence directory `C:\Users\gubba\AppData\Local\Temp\reconcileops-cp106-c994016886174eefa89e3773867ab9d7`):
- Four healthy Compose services (`api`, `db`, `frontend`, `worker`), migration `0008_reset_scope`, worker `--healthcheck` PASS.
- `frontend/e2e/journey.spec.ts`: `4 passed (22.7s)` against loopback `http://127.0.0.1:3000`, retaining `ranked-notes.png` and `resolved.png` in external evidence output (`clean-drill/browser/`).
- Independent SQL verification (`clean-drill/sql-verification.log`): `Browser rejection negative: REJECTED, OPEN, mismatch unchanged, 3 original links, no action PASS`, `Browser stale negative: no approval/action, original 3 links retained PASS`, and `Browser independent SQL: 5 successful imports, 4 event links, 1 approval, 1 applied action, sum 1565000 PASS`.

Note: `T41` remains `IN_PROGRESS` (cannot be marked `PASS`) because `T29` (`NOT_STARTED`, independent developer exercise) is a hard dependency and owner-paced presentation review remains open.
