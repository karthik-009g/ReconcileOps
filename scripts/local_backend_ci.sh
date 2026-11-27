#!/usr/bin/env bash
# Fail closed on any actual command failure. No user database deletion.
set -euo pipefail
cd /app/backend
test "$APP_ENV" = test
uv sync --locked
uv run --locked ruff check .
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
uv run --locked pytest -q
uv run --locked python -m scripts.check_sign_mutation
uv run --locked python ../scripts/run_benchmark.py --suite deterministic --out /verification/financial
python ../scripts/verify_deterministic.py /verification/financial
uv run --locked python ../scripts/run_benchmark.py --suite investigation --split heldout --arms rules,fixture --out /verification/investigation
python ../scripts/verify_benchmark.py /verification/investigation
uv run --locked python -m scripts.ranking_eda --data ../datasets/ranking --out /verification/ranking-eda.json
uv run --locked python ../scripts/train_ranker.py --data ../datasets/ranking --out /verification/trained
PYTHONPATH=. uv run --locked python ../scripts/verify_model_reproduction.py --data ../datasets/ranking --frozen ../artifacts/models/ranker-v1 --fresh /verification/trained --out /verification/trained/reproduction.json
uv run --locked python ../scripts/evaluate_ranker.py --data ../datasets/ranking --model ../artifacts/models/ranker-v1 --out /verification/ranking
python ../scripts/verify_ranking.py /verification/ranking
uv run --locked python scripts/smoke_http.py
uv run --locked python -m scripts.smoke_financial_http
echo "LOCAL BACKEND COMMANDS COMPLETED WITH EXIT 0"
