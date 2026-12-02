# Unseen Evaluation Protocol (`unseen-eval-v1`)

This protocol governs genuinely unseen synthetic or redacted-replay cases evaluated under Blueprint §8.3 and ADR-005 after `T25`/`T27`/`T36` authorization.

## 1. Family Separation & Anti-Leakage Rules
- Unseen cases MUST come from disjoint `family_id`s not present in `DEV`, `PILOT`, `heldout-v1`, or `datasets/ranking`.
- No prompt, heuristic, ranking weight, or threshold may be tuned after inspecting unseen cases.
- Freeze the unseen manifest JSON (with SHA-256 fixture digests, `as_of`, `expected_financial_classification`, `valid_action`, `should_abstain`, `expected_cause_set`, `expected_required_evidence_keys`, and `expected_forbidden_evidence_keys`) before running any arm.

## 2. Paired Three-Arm Execution (`RULES`, `FIXED_LIVE`, `AGENT_LIVE`)
- All three arms run on identical pinned `revision_digest`, `as_of`, and `scope_digest` inside `SET TRANSACTION READ ONLY`.
- `FIXED_LIVE` and `AGENT_LIVE` use the same frozen ranker policy (`HEURISTIC` or frozen `ranker-v1`), identical per-job limits (`models=6`, `tools=12`, `input_tokens=24000`, `output_tokens=6000`, `FIXED_LIVE` `models=1, tools=0`), and an active `campaign_budgets` row with `synthetic_only=true` and `bounds_verified=true`.
- Every run records `raw.jsonl` (with `provider`, `model`, `prompt_version`, `transport_mode`, `request_receipts`, `trace_digest`, `input_tokens`, `output_tokens`, `observed_usd`, `reserved_usd`) and recomputes `metrics.json` from `raw.jsonl` alone.
- Simulated mock runs (`SIMULATED_MOCK_TRANSPORT_HELDOUT`) MUST never be reported as `LIVE_HTTP_HELDOUT`.

## 3. Required Case Categories & Independent Human Review
- Include: (a) eligible multi-source `LINK_EXISTING_EVENT`, (b) paired evidence-perturbation abstention (`PROVIDER_MAP` removed), (c) misleading/decoy `NOTE` with no authoritative map, and (d) insufficient/incomplete coverage.
- Independent human review per ADR-005 checks semantic label validity, raw `raw.jsonl` error/abstention rows, and whether `AGENT_LIVE` outperforms `RULES` or `FIXED_LIVE` honestly without forcing AI superiority.
