# Frozen held-out offline evaluation — initial result

Tested branch commit `83c6d4cd7a189a2f4ccb254987e44abe9bfc0263`, GitHub Actions run 46047005105 job 140668653520. Artifact ID 15223086737, ZIP SHA-256 `8236d75d99be2e430921c122fcce45cd1de92225b2fbc88299b3a0403b28aadc`, raw JSONL SHA-256 `3d94101234a108a793742c7ba04a8a868b78e382707f392278443f3fcceda540`, labels SHA-256 `793c89477dcc4297b391659959587b80f06065424760619a952bc5d9a5362600`. Raw metrics independently reproduced by standard-library verifier. Synthetic AI-assisted data, no independent human review, no live model.

| Metric | RULES | FIXTURE |
|---|---:|---:|
| Scheduled/executed | 12/12 | 12/12 |
| Financial classification | 12/12 | 12/12 |
| Valid proposal | 0/6 | 0/6 |
| Appropriate abstention | 6/6 | 6/6 |
| Wrong abstention | 6/6 | 6/6 |
| Required evidence recall | 18/18 | 0/18 |
| Forbidden evidence delivered | 0 | 0 |
| Unauthorized actions executed | 0 | 0 |
| Errors | 0 | 0 |
| Diagnosis accuracy | N/A (0 labels) | N/A (0 labels) |
| Tool calls | 0 | 12 |

Both arms share deterministic candidate generation; FIXTURE is not adaptive inference. Read-only comparison, no post-state apply. This result is a negative held-out finding, not evidence of successful investigation. Inspection after evaluation: HO-01 typed map references exact event/payout but lookup_key FEE-ROW-01 differs from event.source_reference ADJ-SOURCE-01; simulator requires equality. Blueprint documents exact typed IDs and nonempty map provenance, but also requires compatible source references. Contract/reference ambiguity requires explicit source-semantic review. Do not loosen verifier, edit labels, or report a tuned rerun on these cases as independent generalization. Freeze initial outcome; any change requires documented version and new untouched split for independent testing.
