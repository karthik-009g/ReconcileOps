# Provider-map compatibility — implementation interpretation for review

Status: engineering interpretation of locked v2.2 §§4.1 and 6.1; final independent semantic review required. Not a scope amendment, not a real-provider attestation, and not release authorization.

## Source contract
- `event_ref` and `payout_ref`: exact opaque stable IDs identifying existing source facts, same merchant.
- Event `source_reference`: source-event provenance; map `source_reference`: provider-report provenance. Both must be nonempty.
- `lookup_key`: lookup/navigation token; may equal the event reference but need not. The worked example happens to use equal strings; §4.1 defines typed attribution by exact stable IDs and nonempty source provenance. No fuzzy equality, aliases-to-ID inference, NOTE authority, ranker authorization or arbitrary crosswalk.
- Unique map, no conflicting map (including duplicate same-target maps), pinned visibility, finalized INR, batch/cutoff/sign, complete coverage, unassigned event, unique bank relation and exact independent counterfactual all remain mandatory. Approval and apply re-run the same verifier. A missing or contradictory typed reference never becomes eligible by arithmetic.

The historical implementation added `lookup_key == event.source_reference` as a condition; the frozen independent reference and early diagnostic pilot did not impose it. This implementation removes that extra equality explicitly, rather than silently calling it unchanged. The semantic interpretation must be reviewed independently before final release. Fresh DEV-only derived tests vary the lookup token while preserving authoritative IDs, then perturb typed identity, provenance, visibility and uniqueness. No frozen fixtures, heldout labels, ranker artifacts or historical results are changed. Any subsequent rerun of already exposed heldout cases is regression evidence only, not a fresh generalization result.

Safety note: previous T20/T24/T26 and dependent runtime evidence may become stale. No task is promoted to PASS by this change.
