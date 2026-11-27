"""Disposable browser fixture and independent SQL verification; credentials never printed."""
import argparse
import json
from pathlib import Path
from secrets import token_hex
from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.core.config import Settings
from app.core.security import PASSWORD
from app.db import models as m
from app.db.session import build_engine
from app.domain.parser import parse_csv
from scripts.smoke_financial_http import NAMES, ROOT, rewrite


def create(engine,path):
    code="BROWSER-"+uuid4().hex
    account={}
    with engine.begin() as conn:
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        for role in ("ANALYST","REVIEWER"):
            email=uuid4().hex+"@test.invalid"
            password=token_hex(24)
            conn.execute(m.users.insert().values(merchant_id=mid,email=email,role=role,
                                                password_hash=PASSWORD.hash(password)))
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
