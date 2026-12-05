"""Explicit demo bootstrap; never resets or prints credentials."""
import argparse
import os

from sqlalchemy import select

from app.core.config import Settings
from app.db import models as m
from app.db.seed import seed
from app.db.session import build_engine
from app.services.import_service import ActorContext, import_source
from scripts.smoke_financial_http import NAMES, ROOT


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-demo",action="store_true")
    args=parser.parse_args()
    settings=Settings()
    if settings.app_env!="development":
        raise SystemExit("demo seed requires development")
    analyst=os.environ.get("DEMO_ANALYST_PASSWORD","")
    reviewer=os.environ.get("DEMO_REVIEWER_PASSWORD","")
    engine=build_engine(settings)
    try:
        with engine.begin() as conn:
            ids=seed(conn,analyst,reviewer)
            installation=conn.execute(select(m.fixture_ownership.c.installation_id)).scalar_one()
        if args.import_demo:
            actor=ActorContext(ids["M-001:ANALYST"],1,ids["M-001"])
            for kind,name in NAMES.items():
                result=import_source(engine,actor,kind,name,(ROOT/name).read_bytes())
                if result.status!="SUCCEEDED":
                    raise RuntimeError("demo source import refused")
        print("Synthetic demo seed complete. Installation ID:",installation)
        print("Users: analyst@m-001.invalid and reviewer@m-001.invalid (passwords from environment).")
    finally:
        engine.dispose()


if __name__=="__main__":
    main()
