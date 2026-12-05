"""Transaction-local workflow invalidation and append-only redacted audit."""
from uuid import uuid4

from sqlalchemy import select

from app.db import models as m

POLICY="resolution-v1"


def audit(conn,mid,actor,subject_type,subject_id,action,now,*,before=None,after=None,payload=None):
    conn.execute(m.audit_events.insert().values(merchant_id=mid,actor_id=actor,subject_type=subject_type,
        subject_id=subject_id,action=action,before_digest=before,after_digest=after,correlation_id=str(uuid4()),
        policy_version=POLICY,redacted_payload=payload or {},occurred_at=now))


def supersede(conn,mid,case_id,now,reason):
    """Caller holds merchant then case lock. Preserve all prior artifacts."""
    for row in conn.execute(select(m.resolution_proposals).where(m.resolution_proposals.c.merchant_id==mid,
            m.resolution_proposals.c.case_id==case_id,
            m.resolution_proposals.c.state.in_(["PROPOSED","APPROVED"])).with_for_update()).mappings():
        conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==row["id"]).values(state="STALE"))
        audit(conn,mid,None,"PROPOSAL",row["id"],"STALE",now,before=row["proposal_digest"],payload={"reason":reason})
    for row in conn.execute(select(m.investigations).where(m.investigations.c.merchant_id==mid,
            m.investigations.c.case_id==case_id,
            m.investigations.c.status.in_(["QUEUED","RUNNING"])).with_for_update()).mappings():
        conn.execute(m.investigations.update().where(m.investigations.c.id==row["id"]).values(
            status="STALE",lease_token=None,lease_until=None,finished_at=now,error_json={"code":reason}))
        audit(conn,mid,None,"INVESTIGATION",row["id"],"STALE",now,payload={"reason":reason})


def invalidate_revision(conn,mid,now,except_case=None):
    rows=conn.execute(select(m.exception_cases).where(m.exception_cases.c.merchant_id==mid,
        m.exception_cases.c.workflow_state.in_(["INVESTIGATING","AWAITING_REVIEW","APPROVED"]))
        .order_by(m.exception_cases.c.id).with_for_update()).mappings().all()
    for case in rows:
        if case["id"]==except_case:
            continue
        supersede(conn,mid,case["id"],now,"REVISION_CHANGED")
        conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==case["id"]).values(
            workflow_state="OPEN",evidence_version=case["evidence_version"]+1,
            workflow_version=case["workflow_version"]+1,updated_at=now))
        audit(conn,mid,None,"CASE",case["id"],"CONTEXT_INVALIDATED",now,payload={"reason":"REVISION_CHANGED"})
