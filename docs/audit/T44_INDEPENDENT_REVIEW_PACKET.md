# Final independent reviewer packet — T44/T45

Prepared by AI-assisted engineering at checkpoint 77. **UNREVIEWED / NOT_RELEASED.** This is a worksheet, not reviewer approval or independent authorship. ADR-005 requires an actual human independently examining material financial outcomes and adversarial cases. Do not record a PASS until review, corrections and final candidate runtime evidence are complete.

## 1. Freeze the candidate

Reviewer identity: [not supplied]
Review date: [not supplied]
Exact reviewed commit: [not selected]
Review scope and independence statement: [not supplied]
Candidate clean checkout and local test evidence location: [not supplied]

The owner must select the exact candidate after the outstanding CI/PR status is reconciled. No release or deployment authorization is implied.

## 2. Independent source-first review

Read the locked blueprint and ADR-005. Before opening expected outputs, inspect the source records, compute signed totals in integer minor units, derive bank eligibility and reference/authority compatibility, and record your own expected outcome. Then compare with the frozen manifest, separate reference and actual raw output. Preserve disagreements and classify them as source, specification, oracle, implementation or evidence defects. If a label changes, version it, retain the original, rerun affected tests, and never describe exposed cases as a new independent test split.

| Review item | Source or evidence location | Human result |
|---|---|---|
| All frozen DEV/H scenario identities and operation recipes | datasets/manifests/dev-operation-reference-v1.json; datasets/manifests/isolated-reference-v1.json | Pending |
| Independent arithmetic and classification implementation | evaluation/reference/ | Pending |
| Reconciliation, replay and approval safety | docs/receipts/T26/T26-exact-head-evidence.json; relevant actual test IDs in T26 receipt | Pending |
| Guarded reset and actual persisted state | docs/receipts/T38/ | Pending |
| Source-map contract interpretation | docs/audit/PROVIDER_MAP_COMPATIBILITY.md; original and corrected offline reports | Pending |
| Ranking relevance paths, disjoint families and labels | datasets/ranking/; docs/evaluation/ranking-corpus-review.md; docs/receipts/T46/ | Pending |
| Frozen ranking selection, reproduction and fallback | docs/receipts/T48/, T49/, T50/, T52/; model card | Pending |

### Held-out investigation inventory

The review inventory below includes all 12 scenario IDs, from 3 families. Action/abstention column reflects the frozen oracle, **not a human conclusion**; reviewer should derive their own expectation before consulting it.

| ID | Family | Difficult multisource | Frozen oracle category | Human conclusion |
|---|---|---|---|---|
| HO-01 | acquirer-fee-journal | Yes | Action | Pending |
| HO-02 | acquirer-fee-journal | Yes | Action | Pending |
| HO-03 | acquirer-fee-journal | Yes | Abstention | Pending |
| HO-04 | acquirer-fee-journal | Yes | Abstention | Pending |
| HO-05 | dispute-bundle-register | Yes | Action | Pending |
| HO-06 | dispute-bundle-register | Yes | Action | Pending |
| HO-07 | dispute-bundle-register | Yes | Abstention | Pending |
| HO-08 | dispute-bundle-register | Yes | Abstention | Pending |
| HO-09 | reserve-release-register | Yes | Action | Pending |
| HO-10 | reserve-release-register | Yes | Action | Pending |
| HO-11 | reserve-release-register | Yes | Abstention | Pending |
| HO-12 | reserve-release-register | Yes | Abstention | Pending |

Record for each reviewed case: source files and digest, independent arithmetic, authoritative vs untrusted evidence, eligibility/abstention rationale, comparison to original and corrected outputs, discrepancy, resolution, reviewer initials/date. The initial 0/6 valid-proposal result and corrected 6/6 regression are both retained; no live or new generalization proof.

## 3. Negative controls to inspect and reproduce

F17/F18 ambiguity and missing/conflicting authority; F19/F20/H10 old revision and current allocation; F21 stale proposal; F22 foreign reviewer; F23 concurrent apply; F24 rollback; F25 unrelated evidence; F26 disabled LIVE and synthetic timeout; F27 injection; F28 fencing; F29 budget; F30 corrupted pinned replay; F31 reset refusal. Exact crosswalk and 306 passed nodes are in T26's candidate receipt. Human review must distinguish actual mock-boundary execution from unavailable provider protocol. No real provider authorization is needed for BASE.

## 4. Final execution and decision checklist

- [ ] T01 owner machine preflight evidence.
- [ ] T29/T42 independent authored failed-to-fixed test and code, explanations and manually derived score.
- [ ] T37/T39 fresh local checkout, actual command exits, migrations, four services, browser, SQL, mutation/restoration, secret scan, benchmark and frozen ranking evidence.
- [ ] T40 post-local bug triage and resolution of blocking defects.
- [ ] T41 explanatory recorded demo, truthful claims and actual duration.
- [ ] T44 independent reviewer identity/scope/corrections and exact-final-candidate regression; no stale required receipts.
- [ ] T45 decision based on checker and actual human review; record every missing BASE/FULL ID. NOT_RELEASED if any required BASE evidence remains missing. LIMITED_WORKBENCH only if every BASE requirement passes and FULL evidence is unavailable; FULL_AGENT only if all required FULL evidence also passes.
- [ ] Separate explicit approval for merge/deployment; no automatic authorization.

Review conclusion: [pending]
Corrections and unresolved defects: [pending]
Reviewer sign-off: [pending]

This worksheet contains no credentials, personal reviewer details or production data. Keep actual private reviewer identity/evidence in owner-controlled storage and share only the necessary redacted evidence.
