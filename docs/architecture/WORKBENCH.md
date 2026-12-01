# Architecture and data flow — ReconcileOps

Current mode: synthetic offline workbench, `NOT_RELEASED` (verified runtime `32516b8e31103ca93acb7056f3f109a4f09be829` / CP107 receipts `53316b6f6a41bfc3d6894ced5f33aad9e3cfba0b` `39/39` + CP108 `T40` closure = `40/40` direct strict receipts verified). No external money movement or actual provider inference.

```mermaid
flowchart TD
 A[Analyst or reviewer browser] --> B[Next.js session and allowlisted proxy]
 B --> C[FastAPI authentication and scoped routes]
 C --> D[Import and revision service]
 D --> E[(PostgreSQL immutable source records and revisions)]
 C --> F[Deterministic reconciliation service]
 E --> F
 F --> G[(Observations, allocations and cases)]
 C --> H[(Durable investigation queue)]
 G --> H
 H --> I[Separate leased worker]
 I --> J[RULES or scripted FIXTURE]
 J --> K[Scoped evidence registry and ranker]
 K --> L[Independent verifier and whole-event simulation]
 L --> M[(Verified proposal or abstention)]
 M --> N[Reviewer decision and atomic apply]
 N --> E
 N --> F
 N --> O[(Audit and applied actions)]
```

The diagram is derived from the current route, service and schema layout, not a claim that all modes are released.

## Implementation boundaries

| Stage | Source | Responsibility |
|---|---|---|
| Browser trust boundary | `frontend/src/app/api/proxy/[...path]/route.ts`, `frontend/src/app/api/csrf/route.ts` | allowlisted server proxy, session and request protection |
| Identity and source import | `backend/app/api/v1/auth.py`, `financial.py`, `services/import_service.py` | actor/merchant scope, validated import and revision publication |
| Snapshot and money rules | `services/revision_service.py`, `services/reconcile_service.py`, `domain/reconciler.py` | pinned source, signed minor-unit arithmetic, deterministic observations and allocation |
| Investigation | `api/v1/investigations.py`, `services/job_service.py`, `worker.py`, `agent/offline.py` | durable jobs, attempt fencing, explicit offline modes; LIVE disabled |
| Evidence and rank | `agent/registry.py`, `ml/navigation.py`, `ml/ranker.py` | bounded scoped evidence delivery; NOTE relevance not authority |
| Independent verification | `agent/evidence_verifier.py`, `domain/simulation.py` | exact typed references, eligibility, complete candidate checks and counterfactual |
| Approval and correction | `api/v1/resolution.py`, `services/approval_service.py` | reviewer permission, version/digest checks, idempotent atomic apply |

## Data dictionary (selected fields, not a replacement for migrations)

| Tables | Key fields and purpose |
|---|---|
| merchants, users | merchant scope, current revision/run; role, active, auth_version |
| import_batches, raw_import_rows | content/payload SHA-256, raw payload, validation and publication state |
| processor_payouts | provider_payout_id, settlement_batch_id, declared_amount_minor, cutoff_at |
| processor_events | provider_event_id, source_payout_ref, signed_amount_minor, booked_at, source_reference |
| bank_entries | bank_entry_id, bank_reference, signed_amount_minor, value_date |
| operational_evidence | record_id, kind (NOTE or PROVIDER_MAP), lookup_key, exact event_ref/payout_ref, observed_at |
| coverage_manifests, dataset_revisions | expected source scope, manifest hashes, parent revision and publication time |
| event_payout_links | event_id, payout_id, basis, proposal_id |
| reconciliation_runs, reconciliation_observations | pinned revision/as_of/rules_digest, classification, expected/declared/actual minor units, relevant_hash |
| match_allocations, exception_cases | current or invalidated bank allocation; logical case, visibility, evidence/workflow versions |
| investigations, investigation_steps | pinned scope, mode, status, attempt, lease, counters, redacted request/result digests and delivered keys |
| campaign_budgets | synthetic-only reservation controls, authorized_by, caps/reserved/observed JSON, expiry |
| resolution_proposals, approval_decisions | manifest/simulation/verifier, proposal_digest, reviewer decision, approved_digest |
| applied_actions, audit_events | resulting revision/run, idempotency and request digest; auditable before/after digests |
| fixture_ownership | isolated demo reset ownership marker; not a production reset permit |

Canonical table definitions: `backend/app/db/models.py`; migrations under `backend/alembic/versions`. All currency arithmetic in integer paise; a correction is a verified internal link, not a bank transfer. Ranker and worker cannot authorize application. The current runtime cannot perform FULL live requests.

## Evidence budget (frozen ranking TEST)

40 contexts; 30 positive and 10 no-positive contexts. The following values are derived from the archived T50 metrics JSON, not estimates of operational ROI. Censored failures and mean inspections are defined over the positive contexts, mean only among successful inspections.

| Budget k | Policy | Recall@k | Precision@k | Censored failures | Mean inspections among successes |
|---:|---|---:|---:|---:|---:|
| 1 | HEURISTIC | 31.67% | 33.33% | 20 | 1.00 |
| 1 | LOGISTIC | 46.67% | 50.00% | 15 | 1.00 |
| 1 | FOREST | 5.00% | 6.67% | 28 | 1.00 |
| 1 | RANDOM | 0.00% | 0.00% | 30 | N/A |
| 3 | HEURISTIC | 80.00% | 28.89% | 4 | 1.85 |
| 3 | LOGISTIC | 96.67% | 36.67% | 1 | 1.55 |
| 3 | FOREST | 31.67% | 12.22% | 19 | 2.00 |
| 3 | RANDOM | 21.67% | 8.89% | 22 | 2.38 |
| 5 | HEURISTIC | 100.00% | 22.67% | 0 | 2.13 |
| 5 | LOGISTIC | 100.00% | 22.67% | 0 | 1.63 |
| 5 | FOREST | 85.00% | 18.67% | 3 | 3.59 |
| 5 | RANDOM | 46.67% | 10.67% | 15 | 3.40 |

Validation-selected runtime HEURISTIC stays frozen. TEST results must not change selection. H1 concerns retrieval relevance; H2 concerns adaptive live evidence discovery and remains untested. See `docs/evaluation/MODEL_CARD.md`, `docs/evaluation/RANKER_REPORT.md`, `docs/receipts/T50/T50-metrics.json`, and T28 corrected offline regression. No-positive contexts are reported separately; no claims of calibrated financial confidence.
