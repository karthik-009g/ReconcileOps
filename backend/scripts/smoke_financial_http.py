"""Actual TCP HTTP financial vertical smoke on disposable PostgreSQL only."""
import csv
import io
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from secrets import token_hex
from uuid import uuid4

import httpx
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.security import PASSWORD
from app.db import models as m
from app.db.session import build_engine
from app.domain.parser import parse_csv

ROOT=Path(__file__).resolve().parents[2]/"datasets/fixtures/dev-draft-v1/F02"
NAMES={"PAYOUTS":"processor_payouts.csv","EVENTS":"processor_events.csv",
       "BANK":"bank_entries.csv","EVIDENCE":"operational_evidence.csv","COVERAGE":"coverage.json"}


def rewrite(raw,code):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8")))
    out=io.StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=reader.fieldnames,lineterminator="\n")
    writer.writeheader()
    for row in reader:
        writer.writerow(row|{"merchant_id":code})
    return out.getvalue().encode()


def main():
    settings=Settings()
    if settings.app_env!="test":
        raise RuntimeError("refuse smoke outside disposable test database")
    engine=build_engine(settings)
    code="HTTP-"+uuid4().hex
    email=uuid4().hex+"@test.invalid"
    password=token_hex(24)
    reviewer_email=uuid4().hex+"@test.invalid"
    reviewer_password=token_hex(24)
    with engine.begin() as conn:
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        conn.execute(m.users.insert().values(merchant_id=mid,email=email,role="ANALYST",
                                             password_hash=PASSWORD.hash(password)))
        conn.execute(m.users.insert().values(merchant_id=mid,email=reviewer_email,role="REVIEWER",
                                             password_hash=PASSWORD.hash(reviewer_password)))
    data={k:rewrite((ROOT/n).read_bytes(),code) for k,n in NAMES.items() if k!="COVERAGE"}
    cov=json.loads((ROOT/"coverage.json").read_text())
    cov["merchant_id"]=code
    for kind,raw in data.items():
        cov["sources"][kind]["payload_sha256"]=parse_csv(raw,kind).payload_sha256
    data["COVERAGE"]=json.dumps(cov).encode()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        port=listener.getsockname()[1]
    proc=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1",
                           "--port",str(port)],env=os.environ|{"JWT_SECRET":token_hex(32)},
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=10) as client:
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                if proc.poll() is not None:
                    raise RuntimeError("server exited")
                try:
                    if client.get("/health/ready").status_code==200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.2)
            else:
                raise RuntimeError("server readiness timeout")
            login=client.post("/api/v1/auth/login",json={"email":email,"password":password})
            assert login.status_code==200
            client.headers["Authorization"]="Bearer "+login.json()["access_token"]
            for kind in NAMES:
                result=client.post("/api/v1/imports",data={"source_type":kind},
                                   files={"file":(NAMES[kind],data[kind])})
                assert result.status_code==201,(kind,result.status_code)
            run=client.post("/api/v1/reconciliation-runs",
                            json={"mode":"CURRENT","as_of":"2026-11-24T12:00:00+05:30"})
            assert run.status_code==201,run.status_code
            run_id=run.json()["run_id"]
            obs=client.get("/api/v1/reconciliation-runs/"+run_id).json()["observations"][0]
            assert obs["financial_classification"]=="AMOUNT_MISMATCH"
            assert obs["computed_minor"]=="1570000" and obs["difference_minor"]=="-5000"
            case=client.get("/api/v1/cases").json()["items"][0]
            assert client.get("/api/v1/cases",params={"financial":"AMOUNT_MISMATCH","workflow":"OPEN"}).json()["items"]==[case]
            assert client.get("/api/v1/cases",params={"financial":"MATCHED"}).json()["items"]==[]
            evidence=client.get(f"/api/v1/cases/{case['case_id']}/evidence/EVIDENCE:MAP-1")
            assert evidence.status_code==200 and evidence.json()["authority"]=="TYPED_PROVIDER_MAP"
            ranked=client.get(f"/api/v1/cases/{case['case_id']}/ranked-leads",params={"query":"RSV-1"})
            assert ranked.status_code==200
            assert ranked.json()["ranks"][0]["stable_key"]=="EVIDENCE:NOTE-1"
            assert ranked.json()["ranking"]["score_type"]=="NAVIGATION_RELEVANCE_NOT_AUTHORITY"
            replay=client.post("/api/v1/reconciliation-runs",json={"mode":"REPLAY","prior_run_id":run_id})
            assert replay.status_code==201 and replay.json()["output_digest"]==run.json()["output_digest"]
            assert client.get(f"/api/v1/cases/{case['case_id']}").json()==case
            with engine.connect() as conn:
                total=conn.execute(select(func.sum(m.processor_events.c.signed_amount_minor))
                    .join(m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id)
                    .where(m.processor_events.c.merchant_id==mid,m.event_payout_links.c.merchant_id==mid)).scalar_one()
                assert total==1570000
            print("TCP HTTP: authentication, five uploads, mismatch, evidence, pinned replay, independent SQL SUM PASS")
            path=f"/api/v1/cases/{case['case_id']}/investigations"
            assert client.post(path,json={"mode":"AGENT_LIVE"}).status_code==503
            start=client.post(path,json={"mode":"FIXTURE"})
            assert start.status_code==202
            jid=start.json()["investigation_id"]
            assert client.get(f"/api/v1/investigations/{jid}").json()["status"]=="QUEUED"
            # Separate process running the same production worker function,
            # scoped only for isolation from other disposable CI fixtures.
            worker_code="""from uuid import UUID
import sys
from app.core.config import Settings
from app.db.session import build_engine
from app.services.job_service import execute_one
engine=build_engine(Settings())
try:
    assert execute_one(engine,UUID(sys.argv[1]))
finally:
    engine.dispose()
"""
            worker=subprocess.run([sys.executable,"-c",worker_code,str(mid)],capture_output=True,
                                  check=False,timeout=30)
            assert worker.returncode==0,"worker process failed"
            job=client.get(f"/api/v1/investigations/{jid}").json()
            assert job["status"]=="COMPLETED" and job["counters"]["tools"]==5
            pid=job["proposal_id"]
            proposal=client.get(f"/api/v1/proposals/{pid}").json()
            assert proposal["verification"]["action_status"]=="ELIGIBLE"
            login=client.post("/api/v1/auth/login",json={"email":reviewer_email,"password":reviewer_password})
            assert login.status_code==200
            client.headers["Authorization"]="Bearer "+login.json()["access_token"]
            body={"expected_proposal_digest":proposal["proposal_digest"]}
            assert client.post(f"/api/v1/proposals/{pid}/approve",headers={"Idempotency-Key":"review"},
                               json=body|{"reason":"reviewed source evidence"}).status_code==200
            action=client.post(f"/api/v1/proposals/{pid}/apply",headers={"Idempotency-Key":"apply"},json=body)
            assert action.status_code==200 and action.json()["computed_minor"]=="1565000"
            assert client.post(f"/api/v1/proposals/{pid}/apply",headers={"Idempotency-Key":"apply"},
                               json=body).json()==action.json()
            resolved=client.get(f"/api/v1/cases/{case['case_id']}").json()
            assert resolved["workflow_state"]=="RESOLVED_BY_ACTION"
            assert resolved["observation"]["financial_classification"]=="MATCHED"
            with engine.connect() as conn:
                total=conn.execute(select(func.sum(m.processor_events.c.signed_amount_minor))
                    .join(m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id)
                    .where(m.processor_events.c.merchant_id==mid,m.event_payout_links.c.merchant_id==mid)).scalar_one()
                assert total==1565000
                assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
                    m.applied_actions.c.merchant_id==mid)).scalar_one()==1
            history=client.get(f"/api/v1/cases/{case['case_id']}/history")
            assert history.status_code==200
            assert history.json()["jobs"][0]["proposal_state"]=="APPLIED"
            assert {e["action"] for e in history.json()["audit"]}>={"QUEUED","PROPOSED","APPROVE","APPLIED"}
            assert client.get(f"/api/v1/cases/{uuid4()}/history").status_code==404
            print("TCP HTTP + separate worker: FIXTURE, reviewer approval, atomic apply, idempotency, SQL SUM PASS")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        engine.dispose()


if __name__=="__main__":
    main()
