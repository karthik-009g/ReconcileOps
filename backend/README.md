# Backend bootstrap (T04)

Python 3.12 and uv 0.13.10 required. Use the project container or CI rather than changing the host Python. Set explicit development/test database configuration; copy root .env.example to .env and replace placeholders locally. Never commit secrets. Test database must be named reconcileops_test, demo database reconcileops_demo. Do not reset either database from this bootstrap.

From backend with Python 3.12 and uv installed: `uv sync --locked`, `uv run --locked alembic upgrade head`, `uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000`. The lockfile is resolved from a successful CI install and committed exactly; CI now requires locked installation and runs an actual HTTP server start/stop smoke. Locked CI run 46025876528 passed all six tests, real HTTP startup/shutdown, migrations and stopped-database 503; see docs/receipts/T04/ci-attempt-003.json. Run `uv run --locked pytest -q -m 'not integration'` for isolated checks; full pytest requires explicit disposable PostgreSQL configuration.

The baseline migration is deliberately empty. There is no financial schema, agent, authentication or financial action yet. Readiness checks PostgreSQL SELECT 1; liveness does not depend on PostgreSQL.
