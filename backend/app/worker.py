"""Single investigation worker process. No migrations or unapproved live calls."""
import argparse
import time
from pathlib import Path

from sqlalchemy import text

from app.core.config import Settings
from app.core.logging import configure_logging, get_logger
from app.db.session import build_engine
from app.services.job_service import execute_one, sweep_expired_jobs

HEARTBEAT = Path("/tmp/reconcileops-worker-heartbeat")
_LOG = get_logger("reconcileops.worker")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--healthcheck", action="store_true")
    args = parser.parse_args()
    if args.healthcheck:
        try:
            age = time.time() - HEARTBEAT.stat().st_mtime
            raise SystemExit(0 if 0 <= age <= 100 else 1)
        except OSError:
            raise SystemExit(1) from None
    configure_logging()
    settings = Settings()
    settings.validate_startup(require_provider_key=settings.live_enabled)
    engine = build_engine(settings)
    _LOG.info(
        "worker_started",
        app_env=settings.app_env,
        live_enabled=settings.live_enabled,
        llm_mode=settings.llm_mode,
        provider=settings.llm_provider,
        model=settings.active_llm_model or None,
    )
    try:
        if args.once:
            sweep_expired_jobs(engine)
            execute_one(engine, settings=settings)
            return
        while True:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1")).scalar_one()
            HEARTBEAT.touch()
            sweep_expired_jobs(engine)
            if not execute_one(engine, settings=settings):
                time.sleep(0.5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
