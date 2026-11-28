"""Exact-head investigation acceptance batch; prospective receipts only."""
import argparse
from pathlib import Path

import revalidate_financial_batch as batch

COMMON = batch.COMMON + batch.DOMAIN + batch.IMPORT + [
    "backend/app/agent", "backend/app/services", "backend/app/api",
    "backend/app/domain", "backend/app/ml", "artifacts/models/ranker-v1",
    "backend/app/main.py", "backend/tests/test_reconciler.py",
    "backend/tests/test_independent_verifier.py", "backend/tests/test_jobs.py",
    "datasets/fixtures/dev-draft-v1", "datasets/fixtures/dev-staged-v2",
    "datasets/fixtures/dev-reference-isolated-v1", "datasets/manifests",
    "scripts/revalidate_investigation_batch.py",
    ".github/workflows/investigation-revalidation.yml",
]
SPECS = {
    "T18": (
        ["tests/test_workflow_schema.py", "tests/test_upgrade_workflow.py"],
        COMMON,
        "Fresh migrated PostgreSQL, populated prior-schema upgrade, legal transition table and consistent deferred action pair.",
        "Orphan approved link, applied state without action, illegal transition, changed immutable proposal and duplicate terminal decision refused.",
        "Actual PostgreSQL deferred commit and rollback controls plus populated isolated upgrade and source snapshot equality.",
    ),
    "T19": (
        ["tests/test_evidence_registry.py"],
        COMMON,
        "All six registered tools exercised, zero-tool RULES, fixed context and scripted dispatch, explicit pagination and per-attempt delivery manifest.",
        "Malformed inputs, forged manifest, inaccessible key, foreign scope, exhausted budget and cursor misuse refused.",
        "Actual PostgreSQL original three links and revision pointer unchanged; pagination delivers only returned keys.",
    ),
    "T20": (
        ["tests/test_independent_verifier.py", "tests/test_provider_map_compatibility.py",
         "tests/test_offline_diagnoses.py", "tests/test_adversarial_investigation.py"],
        COMMON + ["docs/audit/PROVIDER_MAP_COMPATIBILITY.md"],
        "Independent counterfactual checks, exact 1565000 paise, same verdict across four synthetic manifest arms and typed DEV diagnoses.",
        "NOTE injection, unsupported map, conflicting candidates, forged scope, missing coverage, cutoff, absent witnesses and event attribution mismatch refused.",
        "Real PostgreSQL source links and action counts unchanged during simulation and diagnosis controls. Provider-map semantics still subject to independent final human review.",
    ),
    "T21": (
        ["tests/test_approval_service.py::test_same_revision_later_time_preserves_approval",
         "tests/test_approval_service.py::test_new_revision_stales_and_revoked_identity",
         "tests/test_approval_service.py::test_self_review_after_role_change",
         "tests/test_approval_service.py::test_same_revision_later_bank_visibility_stales_approval",
         "tests/test_approval_service.py::test_review_and_apply_real_api"],
        COMMON,
        "Unchanged observation preserves approval; role-separated reviewer; versioned proposal state and scoped decision.",
        "New revision, later conflicting bank visibility, revoked identity, self-review and premature apply rejected.",
        "Real PostgreSQL proposal/case state, source/action counts unchanged after refused apply; pinned old snapshot retained.",
    ),
    "T22": (
        ["tests/test_approval_service.py", "tests/test_workflow_schema.py"],
        COMMON,
        "Actual authenticated correction yields 1565000 paise; same-key retry and concurrent decision/apply yield one action.",
        "Reject is terminal, mismatched idempotency key, competing reviewer, orphan and four injected transactional failures refused.",
        "Independent signed SQL SUM, preserved replay, one applied audit/action, rollback of links/revisions/runs/allocations.",
    ),
    "T23": (
        ["tests/test_jobs.py", "tests/test_campaign_budget.py"],
        COMMON,
        "Persisted queue/claim/heartbeat, real killed worker replaced in separate process; attempt and campaign counters conserved.",
        "Expired lease, stale append/publish, exhausted tool budget, timeout, unreserved trace, forged delivery identity and disabled LIVE refused.",
        "Actual PostgreSQL attempts, steps, counters, proposal/action counts and competing synthetic reservation caps asserted; zero provider traffic.",
    ),
    "T24": (
        ["tests/test_jobs.py", "tests/test_offline_diagnoses.py",
         "tests/test_adversarial_investigation.py"],
        COMMON,
        "Actual API 202 and terminal offline worker results, RULES and FIXTURE proposal and abstention, typed diagnoses and real separate replacement worker process.",
        "No LIVE fallback, revoked initiator, stale lease, note-only evidence, timeout and forged evidence provenance cannot publish success.",
        "Actual PostgreSQL case/job/trace/proposal/action assertions; remote disposable execution only, not user-local verification.",
    ),
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    batch.SPECS = SPECS
    batch.main(args.out)
