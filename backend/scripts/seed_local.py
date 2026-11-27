"""Seed only an explicitly named local synthetic database."""
import os

from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.db.seed import seed
from app.db.session import build_engine


def main() -> None:
    settings = Settings()
    url = make_url(settings.database_url.get_secret_value())
    if url.host not in {"127.0.0.1", "localhost", "db", "::1"}:
        raise ValueError("seed is restricted to local/demo database")
    engine = build_engine(settings)
    try:
        with engine.begin() as conn:
            seed(conn, os.environ["DEMO_ANALYST_PASSWORD"], os.environ["DEMO_REVIEWER_PASSWORD"])
    finally:
        engine.dispose()
    print("Synthetic fixture ownership and two scoped analyst/reviewer pairs verified")


if __name__ == "__main__":
    main()
