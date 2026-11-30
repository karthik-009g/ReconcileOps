# T28 — historical versus corrected offline regression

The initial held-out result in `OFFLINE_HELDOUT_V1.md` is deliberately unchanged. At the initial candidate, both arms produced 0/6 expected valid proposals. A subsequent engineering interpretation of the provider-map contract removed an extra lookup-key equality requirement while retaining typed stable IDs, nonempty provenance, uniqueness, batch/cutoff, coverage and independent simulation (see `docs/audit/PROVIDER_MAP_COMPATIBILITY.md`). Fresh DEV controls in `backend/tests/test_provider_map_compatibility.py` exercise the interpretation and wrong identity, missing/conflicting/duplicate/future authority.

At exact tested candidate bfa8ad40e06f8d5569cd76a9ffa39a9b7a585622, actual run 46123532129 and archived T28 receipt record the corrected regression of the same frozen, already exposed cases. No heldout labels were changed.

| Metric per arm | Initial RULES / FIXTURE | Corrected RULES / FIXTURE |
|---|---|---|
| Financial classification | 12/12 / 12/12 | 12/12 / 12/12 |
| Valid proposals | 0/6 / 0/6 | 6/6 / 6/6 |
| Appropriate abstention | 6/6 / 6/6 | 6/6 / 6/6 |
| Required evidence | 18/18 / 0/18 | 18/18 / 18/18 |
| Forbidden evidence/actions | 0 / 0 | 0 / 0 |
| Tool calls | 0 / 12 | 0 / 48 |

Checkpoint 70 independently re-counted all 24 archived raw rows, exact expected action identities and matched counterfactuals. Both arms still share deterministic candidate generation; no live inference, no actual application in the read-only benchmark, no fresh generalization or financial authority claim. Independent semantic review and a genuinely untouched split would be necessary to support new generalization claims.

Evidence: `docs/receipts/T28/T28-prospective-receipt.json`, `T28-offline-raw.jsonl`, `T28-offline-metrics.json` in that directory. Frozen labels SHA-256 793c89477dcc4297b391659959587b80f06065424760619a952bc5d9a5362600. Raw SHA-256 018f9e98fb0f0b4db1540d49a6bcc7c5fafbb0280db06d3f08e90ec4f7bd068a.
