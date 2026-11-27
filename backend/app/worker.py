"""Single offline worker process. No migrations or live provider calls."""
import argparse
import time

from app.core.config import Settings
from app.db.session import build_engine
from app.services.job_service import execute_one


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    engine=build_engine(Settings())
    try:
        if args.once:
            execute_one(engine)
            return
        while True:
            if not execute_one(engine):
                time.sleep(.5)
    finally:
        engine.dispose()


if __name__=="__main__":
    main()
