"""Real database readiness checks and local configuration validation."""
import os

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app


def settings_for(url: str) -> Settings:
    return Settings(_env_file=None, app_env="test", database_url=url, live_enabled=False)


def test_import_and_liveness_without_database() -> None:
    settings = settings_for("postgresql+psycopg://u:p@127.0.0.1:1/reconcileops_test")
    with TestClient(create_app(settings)) as client:
        assert client.get("/health/live").json() == {"status": "ok"}
        assert client.get("/openapi.json").status_code == 200


def test_unreachable_database_is_not_ready() -> None:
    settings = settings_for("postgresql+psycopg://u:p@127.0.0.1:1/reconcileops_test")
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert client.get("/health/live").status_code == 200


def test_reject_sqlite() -> None:
    with pytest.raises(ValidationError):
        settings_for("sqlite:///test.db")


def test_reject_wrong_database_scope() -> None:
    settings = settings_for("postgresql+psycopg://u:p@localhost/reconcileops_demo")
    with pytest.raises(ValueError, match="Database name"):
        settings.validate_database_scope()


def test_live_disabled() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None, app_env="test",
            database_url="postgresql+psycopg://u:p@localhost/reconcileops_test",
            live_enabled=True,
        )


@pytest.mark.integration
def test_real_postgres_readiness() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.fail("Integration requires explicit DATABASE_URL")
    with TestClient(create_app(settings_for(url))) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
