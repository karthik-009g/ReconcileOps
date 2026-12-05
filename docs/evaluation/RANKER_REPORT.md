# Frozen evidence ranking TEST report

Actual CI run 46047529108, job 140670410584, tested branch `e958bc8260f74ba30e30f636893d0e6933afecd1`, merge checkout `0928a0eb6d65db78a693c6acd416cc3413a64b78`. Artifact 15223312372, ZIP SHA-256 `3e6432ea7d127476461a02be496831748258cb26b47071941c80104c80a870fd`, raw JSONL SHA-256 `85fd4481d4e9f542066c19bafbc9655e37df50e41fed73209acb51bac239b764`, labels SHA-256 `723b108b5954c38115a4847d9354193105cbe4cbfc33038e119ca5eec6f258c7`. Downloaded artifact bytes independently verified. 1432 paired rows, 40 TEST contexts (30 positive and 10 no-positive), two TEST families. Exact candidate pool shared across policies, 100% positive pool recall, no execution errors. Standard-library recomputation passed.

| Policy | Recall@1 | Recall@3 | Recall@5 | MRR | AP (scored pool) |
|---|---:|---:|---:|---:|---:|
| Heuristic | .3167 | .8000 | 1.0000 | .6000 | .2522 |
| Logistic | .4667 | .9667 | 1.0000 | .7306 | .5709 |
| Forest | .0500 | .3167 | .8500 | .3364 | .1427 |
| Random | .0000 | .2167 | .4667 | .2439 | .0887 |

Budget 3 success fraction: heuristic 26/30, logistic 29/30, forest 11/30, random 8/30. Mean inspections among successful budget-3 contexts: 1.846, 1.552, 2.000, 2.375 respectively. Family Recall@3 heuristic→logistic: account migration alias .8667→.9333; incident chronology .7333→1.0000. Precision@3 over positive contexts .2889→.3667. No-positive contexts excluded from recall/MRR and reported with top scores in raw artifact. AP includes scored pool and prevalence; not a calibrated probability or financial authority.

## Five concrete failure analyses (raw TEST evidence, no tuning)

| Context | Policy | Missed relevant lead | Observed failure |
|---|---|---|---|
| RK-AM-008 | HEURISTIC | NOTE:RK-AM-008-03 | One positive at rank 1; two negatives at ranks 2/3 (scores .4247/.4122), so second relevant lead misses budget. |
| RK-AM-011 | LOGISTIC | NOTE:RK-AM-011-03 | All top three negative (.5260/.5112/.5057), complete budget-3 retrieval miss. |
| RK-AM-015 | HEURISTIC | NOTE:RK-AM-015-09 | Positive at rank 2; negatives at ranks 1/3 displace another relevant lead. |
| RK-AM-019 | HEURISTIC | NOTE:RK-AM-019-02 | Three negatives outrank the relevant lead; no relevant lead within budget. |
| RK-IC-002 | HEURISTIC | NOTE:RK-IC-002-05 | Top three all negative despite scores .5794/.5575/.5481; high navigation scores not authority. |

## Safety and limitations

DEV-derived adversarial NOTE test changes wording to injected commands and same-amount distractor; valid typed mapping retains eligibility, removing map and updating coverage makes action ineligible. Actual PG no link/action write. 211 backend tests passed. Original frozen test labels and runtime heuristic policy unchanged; selection was based only on VALIDATION. These are synthetic retrieval improvements, not analyst hours, financial correction accuracy, or evidence of live intelligence. The separate end-to-end held-out offline evaluation has 0/6 valid proposals per arm; do not conflate the experiments. Full release metadata and human semantic review remain outstanding.
