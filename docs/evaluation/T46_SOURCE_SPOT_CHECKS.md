# T46 — source-note semantic spot checks (checkpoint 63)

AI-assisted review of committed ranking-v1 source notes, case descriptors, labels and graph paths at f64ef33. No feature weights, model scores, TEST performance or tuning used. This is not an independent human review. ADR-005 defers independent human semantic review to T44/T45.

All six families inspected, each with one absent-authority context (001), one single-positive context (002), and one two-positive context (008). Source examples and rationale:

| Family | Single-positive note suffix and path | Two-positive note suffixes | Hard negative and no-positive example |
|---|---|---|---|
| TS terminal shift | RK-TS-002-03, TS-L5557-2 → TS-A10851-2; cashier handover points to correct journal | RK-TS-008-05/09 → TS-A17592-8 | RK-TS-002-02 references correct till but no settlement pointer; RK-TS-001-03 no journal pointer |
| RC remittance | RK-RC-002-01, RC-L1166-2 → RC-A77715-2; index references correct counterfoil | RK-RC-008-02/03 → RC-A26299-8 | RK-RC-008-04 draft points to different remittance; RK-RC-001-02 postage stamp not bank advice |
| GA gateway | RK-GA-002-05, GA-L4770-2 → GA-A75570-2; trace bridge identifies export to verify | RK-GA-008-02/05 → GA-A55851-8 | RK-GA-008-03 same amount but wrong original trace; RK-GA-001-02 dashboard claim uses unrelated trace |
| WT withholding | RK-WT-002-04, WT-L8361-2 → WT-A77286-2; certificate cross-index identifies actual register | RK-WT-008-01/09 → WT-A52101-8 | RK-WT-008-03 same amount other docket; RK-WT-001-02 missing certificate identity |
| AM migration | RK-AM-002-07, AM-L2988-2 → AM-A36342-2; historical account locator, not ownership proof | RK-AM-008-02/03 → AM-A11071-8 | RK-AM-008-04 training example wrong account; RK-AM-001-02 dashboard does not resolve ownership |
| IC chronology | RK-IC-002-05, IC-L7154-2 → IC-A20518-2; recovery locator with potentially conflicting attempts | RK-IC-008-02/07 → IC-A57139-8 | RK-IC-008-01 speculation without pointer; RK-IC-001-03 status summary without recovery record |

18 contexts inspected. Source-note samples support the specified relevance paths; no sampled label correction proposed. Relevance never proves financial authority. Full corpus structural inspection found 100 positive notes with all visible case, lookup and terminal locators present; 976 negative notes do not reference the selected terminal authority when present. Exact masked token-template comparison identified 24 templates per split; maximum cross-split token Jaccard was 0.375. Six ranking family IDs are disjoint from three held-out financial family IDs. These are bounded contamination diagnostics, not proof against every semantic near-duplicate or genuinely blinded generalization.

Dedicated exact-head workflow must regenerate all six frozen files byte-for-byte, execute corpus tests and preserve source/label/graph hash-bound evidence before ledger promotion. No label or split changes and no model retraining.
