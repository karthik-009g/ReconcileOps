"""Exact candidate T14 API acceptance evidence; no ledger mutation."""
import argparse
from pathlib import Path

import revalidate_financial_batch as batch
from revalidate_reconciliation_batch import COMMON

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    batch.SPECS = {
        "T14": (
            ["tests/test_financial_api.py"],
            COMMON + ["backend/app", "backend/tests/test_auth.py",
                      "backend/tests/test_financial_api.py",
                      "scripts/revalidate_financial_api.py",
                      ".github/workflows/financial-api-revalidation.yml",
                      "datasets/fixtures/dev-draft-v1/F02",
                      "datasets/fixtures/dev-draft-v1/F03",
                      "datasets/fixtures/dev-staged-v2/F11-SHARED/initial"],
            "Authenticated five-file import, CURRENT and pinned REPLAY, detail and paginated collection APIs, typed monetary strings and scoped diagnostic witnesses.",
            "Wrong role/merchant, invalid source, oversize and query-only upload, invalid cursor, changed workflow, unknown revision and inaccessible evidence refused.",
            "Actual PostgreSQL signed SUM matches HTTP observation; foreign merchant imports and diagnostic applied-action counts independently verified zero.",
        ),
    }
    batch.main(args.out)
