"""Frozen benchmark CLI. All live arms are explicitly blocked."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.core.config import Settings
from app.db.session import build_engine
from app.evaluation.benchmark import run

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite",choices=["investigation"],required=True)
    parser.add_argument("--split",choices=["heldout"],required=True)
    parser.add_argument("--arms",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    settings=Settings()
    if settings.app_env!="test":
        raise SystemExit("Benchmark requires disposable test database")
    engine=build_engine(settings)
    try:
        run(engine,args.out,args.arms.upper().split(","))
    finally:
        engine.dispose()
