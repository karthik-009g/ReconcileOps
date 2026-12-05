# ranker-v1 model card — synthetic navigation only

**Status:** experimental supervised model; HEURISTIC is the validation-selected runtime default. NOT_RELEASED. No financial authority or calibrated financial confidence.

## Training and data

Frozen ranking-v1 corpus: 120 contexts, six disjoint template families, 1,076 candidate pairs, 100 positives, 32 no-positive contexts. Train/validation/TEST: 60/20/40 contexts, 540/178/358 pairs. Labels indicate whether a note leads to a specified source locator, not whether its claim is true. AI-assisted synthetic graph labels, independent human review deferred per ADR-005. No real customer data or external inference.

Eight features: memo token and trigram Jaccard, partial reference overlap, event-type keyword, description Jaccard, clipped time gap, time missingness, amount mention. Values bounded 0–1; 168-hour window; future notes excluded; no outcome, authority, family, labels or IDs except visible business references. See `backend/app/ml/feature_schema.json`.

Logistic pipeline: StandardScaler then L2 logistic regression, C=10, unweighted, seed 42. Four predeclared heuristic configurations, six logistic configurations, one shallow random forest (100 trees, depth 5, min leaf 5), random sanity baseline. Train/validation only for selection. Model file is strict numeric JSON, not executable serialized Python. Python 3.12.16, NumPy 2.5.5, sklearn 1.9.1. Frozen model SHA-256: `4d241687b30e2fe651d44302324b8206943e2067499bbb3d58157a210612a9b0`. Reproduction over 33 parameters and 718 train/validation pairs: original Linux CI (`T48`, `bfa8ad4`) produced a byte-identical ranker with maximum learned-score deviation `0` (original sklearn/JSON parity `2.78e-16`); local clean-clone Docker verification (`T52`, `32516b8`) reproduced within the `1e-8` criterion (`max_learned_score_delta = 1.94e-14`, `byte_identical_ranker = false`), leaving the frozen `ranker-v1` artifact and `HEURISTIC` selection unchanged.

## Results and policy

| Split/metric | Heuristic | Logistic | Forest |
|---|---:|---:|---:|
| Validation Recall@3 | .7500 | .7500 | .3929 |
| Validation MRR | .6452 | .6655 | .3964 |
| TEST Recall@1 | .3167 | .4667 | .0500 |
| TEST Recall@3 | .8000 | .9667 | .3167 |
| TEST Recall@5 | 1.0000 | 1.0000 | .8500 |
| TEST MRR | .6000 | .7306 | .3364 |
| TEST AP | .2522 | .5709 | .1427 |

Selection requires validation Recall@3 improvement >=.03 and nondecreasing MRR. Logistic gain was zero, so heuristic stays selected; no TEST-driven tuning. TEST budget 3: heuristic found at least one relevant lead in 26/30 positive contexts, logistic 29/30. Ten no-positive contexts reported separately; no fabricated recall. See RANKER_REPORT.md for five concrete failures, per-family metrics and raw evidence; T48/T50 receipts bind actual outputs.

H1: learned ranking improved observed held-out retrieval metrics in this small synthetic experiment, but did not meet validation selection criterion. No statistical generalization or real analyst productivity claim. H2: live adaptive search hypothesis remains untested. Separate offline financial experiment: initial RULES and scripted FIXTURE both classified 12/12, produced 0/6 expected valid proposals and abstained correctly on 6/6. Following documented provider-map interpretation, T28 regression on the same exposed cases produced 6/6 valid proposals per arm, with unchanged labels. Preserve both results; this is not fresh generalization or live evidence. See OFFLINE_REGRESSION_RECONCILIATION.md.

## Safety and use

Only order visible scoped untrusted NOTE records. Never grant authority, change scope, close a case or apply financial actions based on rank. Exact authoritative map lookup and full verifier remain independent. Missing/corrupt artifact falls back explicitly to HEURISTIC. Test high-scoring decoys, missing map, injected instructions and cross-merchant scope; no model score substitutes for reviewer approval. No online training. New corpus/version requires frozen evaluation, no retuning exposed TEST data. No real money or production use.

Evidence: `docs/receipts/T46/T46-prospective-receipt.json`, `docs/receipts/T48/T48-prospective-receipt.json`, `docs/receipts/T48/T48-reproduction.json`, `docs/receipts/T50/T50-prospective-receipt.json`, `docs/receipts/T52/T52-prospective-receipt.json`.
