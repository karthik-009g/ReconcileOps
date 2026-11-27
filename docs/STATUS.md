# Status — reference freeze, checkpoint 10

Release: NOT_RELEASED. Target FULL_AGENT unchanged; ADR-005 evaluation methodology.

- T01, T02, T04 DONE / PASS; backend merged at 38ac056.
- T03 DONE / PASS under revised pre-engine reference-freeze gate, tested candidate 75bed5e49cff2c387feaa432596a71ad133d75dc, run 46029685417: 124 tests; 58 labeled scenarios, 305 unique raw source files with exact SHA-256, 12 heldout scenarios, six abstentions. Human review deferred to final release. See freeze-v1.json and reference-freeze-004.json.
- T05, T07 and T46 now dependency-ready following merge of this freeze. Runtime financial assertions, PostgreSQL transactions and agent/model training not executed.
- Remaining final gates: independent human review, clean clone, full financial/security/replay/UI/live evidence. No external model calls authorized.

Frozen evaluator inputs must not be modified without documented version and rerun. Do not use heldout labels for feature/prompt tuning. Original XLSX remains historical; CSV authoritative.
