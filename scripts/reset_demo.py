"""Fail-closed reset preflight only. No destructive operations in this slice."""
import argparse
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.core.config import Settings
from app.db.reset_guard import ResetRefused, validate_target
from app.db.session import build_engine

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",required=True)
    parser.add_argument("--confirm",required=True)
    parser.add_argument("--installation-id",required=True,type=UUID)
    parser.add_argument("--check-only",action="store_true")
    args=parser.parse_args()
    try:
        settings=Settings()
        engine=build_engine(settings)
        try:
            with engine.begin() as conn:
                validate_target(conn,settings.app_env,args.target,args.confirm,args.installation_id)
        finally:
            engine.dispose()
    except ResetRefused as exc:
        print("RESET_REFUSED:",str(exc),file=sys.stderr)
        raise SystemExit(2) from None
    except Exception:
        print("RESET_REFUSED: TARGET_OR_MARKER_UNVERIFIED",file=sys.stderr)
        raise SystemExit(2) from None
    if not args.check_only:
        print("RESET_REFUSED: destructive reset not enabled; use fresh isolated volume",file=sys.stderr)
        raise SystemExit(2)
    print("Ownership preflight passed; no data changed.")
