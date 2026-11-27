FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
ENV UV_NO_PROGRESS=1 UV_COMPILE_BYTECODE=1
WORKDIR /app/backend
RUN pip install --no-cache-dir uv==0.13.10
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev

FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/backend/.venv/bin:$PATH"
RUN groupadd -g 10001 app && useradd -u 10001 -g app -m app
WORKDIR /app/backend
COPY --from=build /app/backend/.venv ./.venv
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./
COPY backend/scripts ./scripts
COPY artifacts/models/ranker-v1 /app/artifacts/models/ranker-v1
COPY datasets/fixtures/dev-draft-v1/F02 /app/datasets/fixtures/dev-draft-v1/F02
COPY scripts/reset_demo.py /app/scripts/reset_demo.py
USER app
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
