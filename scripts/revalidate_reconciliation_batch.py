"""Second exact-head batch, using the previously verified financial harness.

Only T11–T13. No receipt for T14 until its API coverage is separately reviewed.
Do not modify the first batch's hash-pinned implementation.
"""
import argparse
from pathlib import Path

import revalidate_financial_batch as batch

COMMON = batch.COMMON + batch.DOMAIN + batch.IMPORT + [
    "scripts/revalidate_reconciliation_batch.py",
    ".github/workflows/reconciliation-revalidation.yml",
    "backend/app/domain/reconciler.py",
    "backend/app/services/reconcile_service.py",
]
SPECS = {
    "T11": (
        ["tests/test_reconciler.py"],
        COMMON + ["datasets/manifests/dev-operation-reference-v1.json",
                  "datasets/manifests/reference-snapshot-v2.json",
                  "datasets/manifests/isolated-reference-v1.json",
                  "datasets/fixtures/dev-draft-v1", "datasets/fixtures/dev-reference-isolated-v1",
                  "datasets/fixtures/dev-staged-v2/F11-SHARED"],
        "Production classifier compared against frozen DEV reference labels and exact arithmetic; bank-only observations and deterministic repeated classification.",
        "Isolated overflow/authority controls, incomplete sources and globally contested credit must not allocate.",
        "Actual PostgreSQL SUM over persisted linked event rows independently equals computed minor units in oracle tests.",
    ),
    "T12": (
        ["tests/test_reconcile_service.py"],
        COMMON,
        "CURRENT retains valid allocation; late bank resolves by data; recurrence and same-revision time change preserve case identity.",
        "Replay cannot alter operational state; ambiguity invalidates allocation; unavailable historical rules and stale as_of refuse.",
        "Actual SQL rows of allocation, revision, case, run and observation tables checked before/after replay and invalidation.",
    ),
    "T13": (
        ["tests/test_auth.py"],
        COMMON + ["backend/app", "backend/tests/test_auth.py"],
        "Real Argon2-authenticated identities and signed JWT /me response on PostgreSQL.",
        "Forged, expired, wrong audience or merchant, inactive user, revoked auth version, role change and password echo controls.",
        "Real scoped SQL identity checks; forbidden lookup and role controls assert unchanged business rows. Browser proxy separately verified.",
    ),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    # Original harness performs fresh disposable migration, exact clean-head
    # verification, verbose collection/execution parity and immutable evidence.
    batch.SPECS = SPECS
    batch.main(args.out)
