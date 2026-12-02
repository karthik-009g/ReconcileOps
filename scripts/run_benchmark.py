"""Frozen and live-ready A/B/C benchmark CLI. Live arms remain blocked unless explicitly authorized."""
import argparse
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.core.config import Settings
from app.db.session import build_engine
from app.evaluation.benchmark import run

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite",choices=["deterministic","investigation"],required=True)
    parser.add_argument("--split",choices=["heldout"])
    parser.add_argument("--arms")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--campaign-id")
    parser.add_argument("--oracle",type=Path)
    args=parser.parse_args()
    settings=Settings()
    if settings.app_env!="test":
        raise SystemExit("Benchmark requires disposable test database")
    if args.suite=="deterministic":
        from scripts.financial_regression_report import report
        from app.evaluation.deterministic import produce
        if args.arms is not None or args.split is not None:
            parser.error("deterministic does not take split or arms")
        if args.out.exists() and any(args.out.iterdir()):
            parser.error("refuse overwrite")
        report(args.out/"financial.json")
        produce(args.out/"financial.json",args.out)
        raise SystemExit(0)
    if args.split!="heldout" or not args.arms:
        parser.error("investigation requires heldout split and explicit arms")
    arms=[a.strip().upper() for a in args.arms.split(",") if a.strip()]
    provider=None
    campaign_uuid=UUID(args.campaign_id) if args.campaign_id else None
    if any(a in {"FIXED_LIVE","AGENT_LIVE"} for a in arms) and settings.live_enabled:
        from app.agent.provider import build_provider
        provider=build_provider(settings.llm_provider,settings=settings)
    engine=build_engine(settings)
    try:
        run(
            engine,
            args.out,
            arms,
            settings=settings,
            provider=provider,
            campaign_id=campaign_uuid,
            oracle_path=args.oracle,
        )
    finally:
        engine.dispose()
