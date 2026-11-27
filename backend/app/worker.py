"""Single offline worker process. No migrations or live provider calls."""
import argparse
import time
from pathlib import Path

from sqlalchemy import text

from app.core.config import Settings
from app.db.session import build_engine
from app.services.job_service import execute_one


HEARTBEAT=Path("/tmp/reconcileops-worker-heartbeat")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    parser.add_argument("--healthcheck",action="store_true")
    args=parser.parse_args()
    if args.healthcheck:
        try:
            age=time.time()-HEARTBEAT.stat().st_mtime
            raise SystemExit(0 if 0<=age<=100 else 1)
        except OSError:
            raise SystemExit(1) from None
    engine=build_engine(Settings())
    try:
        if args.once:
            execute_one(engine)
            return
        while True:
            with engine.connect() as conn:
                conn.execute(text('SELECT 1')).scalar_one()
            HEARTBEAT.touch()
            if not execute_one(engine):
                time.sleep(.5)
    finally:
        engine.dispose()


if __name__=="__main__":
    main()
