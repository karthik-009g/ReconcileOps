"""Disposable browser fixture and independent SQL verification; credentials never printed."""
import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex
from uuid import UUID, uuid4

import jwt
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.security import PASSWORD, signing_key
from app.db import models as m
from app.db.session import build_engine
from app.domain.parser import parse_csv
from scripts.smoke_financial_http import NAMES, ROOT, rewrite


def create(engine,path,with_stale=True):
    code="BROWSER-"+uuid4().hex
    account={}
    with engine.begin() as conn:
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        for role in ("ANALYST","REVIEWER"):
            email=uuid4().hex+"@test.invalid"
            password=token_hex(24)
            uid=conn.execute(m.users.insert().values(merchant_id=mid,email=email,role=role,
                password_hash=PASSWORD.hash(password)).returning(m.users.c.id)).scalar_one()
            if role=="ANALYST" and with_stale:
                settings=Settings()
                if settings.app_env!="test":
                    raise ValueError("disposable browser fixture only")
                then=int(datetime.now(UTC).timestamp())-1000
                account["expired_token"]=jwt.encode({"sub":str(uid),"merchant_id":str(mid),"role":role,
                    "auth_version":1,"iss":settings.jwt_issuer,"aud":settings.jwt_audience,
                    "iat":then,"nbf":then,"exp":then+60,"jti":str(uuid4())},signing_key(settings),algorithm="HS256")
            account[role.lower()+"_email"]=email
            account[role.lower()+"_password"]=password
    directory=path.parent/"sources"
    directory.mkdir(parents=True,exist_ok=False)
    data={kind:rewrite((ROOT/name).read_bytes(),code) for kind,name in NAMES.items() if kind!="COVERAGE"}
    data["EVIDENCE"]=data["EVIDENCE"].replace(b"Look up",b"Look up")
    # Append harmless escaped rendering control to an existing NOTE only.
    raw=data["EVIDENCE"].decode().splitlines()
    for i,line in enumerate(raw):
        if ",NOTE," in line:
            raw[i]=line+" <img src=x onerror=alert(1)>"
    data["EVIDENCE"]=("\n".join(raw)+"\n").encode()
    cov=json.loads((ROOT/"coverage.json").read_text())
    cov["merchant_id"]=code
    for kind,raw in data.items():
        cov["sources"][kind]["payload_sha256"]=parse_csv(raw,kind).payload_sha256
    data["COVERAGE"]=json.dumps(cov).encode()
    for kind,raw in data.items():
        (directory/NAMES[kind]).write_bytes(raw)
    path.write_text(json.dumps(account|{"merchant_id":str(mid),"directory":str(directory),"files":NAMES}))
    path.chmod(0o600)
    if with_stale:
        stale=path.parent/"stale"
        stale.mkdir(mode=0o700)
        create(engine,stale/"fixture.json",False)
        late=raw_note(code_from_fixture(stale/"fixture.json"))
        (stale/"sources"/"late-note.csv").write_bytes(late)
        rejected=path.parent/"rejected"
        rejected.mkdir(mode=0o700)
        create(engine,rejected/"fixture.json",False)


def code_from_fixture(path):
    # Read the exact merchant code from the synthetic source file.
    with (path.parent/"sources"/NAMES["PAYOUTS"]).open() as stream:
        return next(csv.DictReader(stream))["merchant_id"]


def raw_note(code):
    return ("record_id,merchant_id,kind,lookup_key,event_ref,payout_ref,observed_at,source_reference,text\n"
            f"NOTE-LATE,{code},NOTE,RSV-1,,,2026-11-23T10:06:00+05:30,LATE-1,New synthetic note\n").encode()


def verify(engine,path):
    mid=UUID(json.loads(path.read_text())["merchant_id"])
    with engine.connect() as conn:
        for table,expected in ((m.event_payout_links,4),(m.applied_actions,1),(m.approval_decisions,1)):
            assert conn.execute(select(func.count()).select_from(table).where(table.c.merchant_id==mid)).scalar_one()==expected
        total=conn.execute(select(func.sum(m.processor_events.c.signed_amount_minor))
            .join(m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id)
            .where(m.processor_events.c.merchant_id==mid,m.event_payout_links.c.merchant_id==mid)).scalar_one()
        assert total==1565000
        assert conn.execute(select(func.count()).select_from(m.import_batches).where(
            m.import_batches.c.merchant_id==mid,m.import_batches.c.status=="SUCCEEDED")).scalar_one()==5
    stale_path=path.parent/"stale"/"fixture.json"
    stale_mid=UUID(json.loads(stale_path.read_text())["merchant_id"])
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==stale_mid)).scalar_one()==0
        assert conn.execute(select(func.count()).select_from(m.approval_decisions).where(
            m.approval_decisions.c.merchant_id==stale_mid)).scalar_one()==0
        assert conn.execute(select(m.resolution_proposals.c.state).where(
            m.resolution_proposals.c.merchant_id==stale_mid)).scalar_one()=="STALE"
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==stale_mid)).scalar_one()==3
    rejected_mid=UUID(json.loads((path.parent/"rejected"/"fixture.json").read_text())["merchant_id"])
    with engine.connect() as conn:
        assert conn.execute(select(m.resolution_proposals.c.state).where(
            m.resolution_proposals.c.merchant_id==rejected_mid)).scalar_one()=="REJECTED"
        assert conn.execute(select(m.approval_decisions.c.decision).where(
            m.approval_decisions.c.merchant_id==rejected_mid)).scalar_one()=="REJECT"
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==rejected_mid)).scalar_one()==0
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==rejected_mid)).scalar_one()==3
        case=conn.execute(select(m.exception_cases).where(
            m.exception_cases.c.merchant_id==rejected_mid)).mappings().one()
        assert case["workflow_state"]=="OPEN"
        assert conn.execute(select(m.reconciliation_observations.c.classification).where(
            m.reconciliation_observations.c.id==case["latest_observation_id"])).scalar_one()=="AMOUNT_MISMATCH"
    print("Browser rejection negative: REJECTED, OPEN, mismatch unchanged, 3 original links, no action PASS")
    print("Browser stale negative: no approval/action, original 3 links retained PASS")
    print("Browser independent SQL: 5 successful imports, 4 event links, 1 approval, 1 applied action, sum 1565000 PASS")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("create","verify"))
    parser.add_argument("path",type=Path)
    args=parser.parse_args()
    settings=Settings()
    if settings.app_env!="test":
        raise SystemExit("disposable test database required")
    engine=build_engine(settings)
    try:
        (create if args.mode=="create" else verify)(engine,args.path)
    finally:
        engine.dispose()
