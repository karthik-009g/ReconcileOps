"""Scoped asynchronous investigation and proposal reads."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, select

from app.agent.tools import load_scope
from app.api.v1.financial import PREFIX, User, case_context, reader
from app.api.v1.resolution import failure
from app.core.security import Identity, require_role, scoped_one
from app.db import models as m
from app.ml.navigation import configured_policy, rank_notes
from app.services.approval_service import ResolutionError
from app.services.job_service import enqueue

router=APIRouter(tags=["investigations"])
Analyst=Annotated[Identity,Depends(require_role("ANALYST"))]


class StartBody(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    mode: Literal["RULES","FIXTURE","FIXED_LIVE","AGENT_LIVE"]
    campaign_id: Annotated[UUID,Field(strict=False)] | None=None


@router.post("/cases/{case_id}/investigations",status_code=202)
def start(case_id: UUID,body: StartBody,request: Request,user: Analyst):
    try:
        jid=enqueue(
            request.app.state.engine,
            user,
            case_id,
            body.mode,
            settings=getattr(request.app.state,"settings",None),
            campaign_id=body.campaign_id,
        )
        return {"investigation_id":str(jid)}
    except ResolutionError as exc:
        raise failure(exc) from None


@router.get("/investigations/{job_id}")
def detail(job_id: UUID,request: Request,user: User):
    with reader(request,user) as (conn,_):
        job=scoped_one(conn,m.investigations,job_id,user)
        pid=conn.execute(select(m.resolution_proposals.c.id).where(m.resolution_proposals.c.merchant_id==user.merchant_id,
            m.resolution_proposals.c.investigation_id==job_id)).scalar_one_or_none()
        return {"investigation_id":str(job_id),"case_id":str(job["case_id"]),"status":job["status"],
                "mode":job["mode"],"attempt":job["attempt_no"],"counters":job["counters_json"],
                "finding":job["finding_json"],"error":job["error_json"],"proposal_id":str(pid) if pid else None}


@router.get("/proposals/{proposal_id}")
def proposal(proposal_id: UUID,request: Request,user: User):
    with reader(request,user) as (conn,_):
        row=scoped_one(conn,m.resolution_proposals,proposal_id,user)
        return {"proposal_id":str(proposal_id),"case_id":str(row["case_id"]),"state":row["state"],
                "proposal_digest":row["proposal_digest"],"action":row["action_args_json"],
                "simulation":row["simulation_json"],"verification":row["verifier_json"],
                "candidate":row["claims_json"],"manifest":row["manifest_json"],
                "creation_workflow_version":row["creation_workflow_version"]}



@router.get("/cases/{case_id}/history")
def history(case_id: UUID,request: Request,user: User):
    """Bounded case-scoped history, including persisted job IDs after re-login."""
    with reader(request,user) as (conn,_):
        scoped_one(conn,m.exception_cases,case_id,user)
        jobs=conn.execute(select(m.investigations).where(m.investigations.c.merchant_id==user.merchant_id,
            m.investigations.c.case_id==case_id).order_by(m.investigations.c.requested_at.desc(),
            m.investigations.c.id.desc()).limit(21)).mappings().all()
        proposals=conn.execute(select(m.resolution_proposals.c.id,m.resolution_proposals.c.investigation_id,
            m.resolution_proposals.c.state).where(m.resolution_proposals.c.merchant_id==user.merchant_id,
            m.resolution_proposals.c.case_id==case_id,m.resolution_proposals.c.investigation_id.in_(
                [j["id"] for j in jobs[:20]]))).mappings().all()
        by_job={p["investigation_id"]:p for p in proposals}
        audit=m.audit_events
        job_ids=select(m.investigations.c.id).where(m.investigations.c.merchant_id==user.merchant_id,
            m.investigations.c.case_id==case_id)
        proposal_ids=select(m.resolution_proposals.c.id).where(m.resolution_proposals.c.merchant_id==user.merchant_id,
            m.resolution_proposals.c.case_id==case_id)
        events=conn.execute(select(audit).where(audit.c.merchant_id==user.merchant_id,or_(
            and_(audit.c.subject_type=="CASE",audit.c.subject_id==case_id),
            and_(audit.c.subject_type=="INVESTIGATION",audit.c.subject_id.in_(job_ids)),
            and_(audit.c.subject_type=="PROPOSAL",audit.c.subject_id.in_(proposal_ids))))
            .order_by(audit.c.occurred_at.desc(),audit.c.id.desc()).limit(101)).mappings().all()
        return {"jobs":[{"investigation_id":str(j["id"]),"status":j["status"],"mode":j["mode"],
                "proposal_id":str(by_job[j["id"]]["id"]) if j["id"] in by_job else None,
                "proposal_state":by_job[j["id"]]["state"] if j["id"] in by_job else None}
                for j in jobs[:20]],"jobs_truncated":len(jobs)>20,
                "audit":[{"id":str(e["id"]),"subject_type":e["subject_type"],"action":e["action"],
                    "occurred_at":e["occurred_at"].isoformat(),"actor_id":str(e["actor_id"]) if e["actor_id"] else None,
                    "after_digest":e["after_digest"],"before_digest":e["before_digest"]} for e in events[:100]],
                "audit_truncated":len(events)>100}



@router.get("/cases/{case_id}/ranked-leads")
def ranked_leads(case_id: UUID,request: Request,user: User,
                 query: Annotated[str,Query(min_length=1,max_length=128)],
                 limit: Annotated[int,Query(ge=1,le=20)]=3):
    """User-requested read-only NOTE navigation, not investigation authority.

    The case evidence endpoint's narrower click-through scope is authoritative
    for browser disclosure. No raw unrelated merchant note leaves this route.
    """
    with reader(request,user) as (conn,_):
        case=scoped_one(conn,m.exception_cases,case_id,user)
        run,_,facts,_=case_context(conn,user,case)
        scope=load_scope(conn,user.merchant_id,run["revision_id"],
                         case["entity_type"]+":"+case["stable_entity_key"],run["as_of"])
        keys={PREFIX[k]+":"+v for k,v in facts}
        records=[r for r in scope.records.values() if r.stable_key in keys and r.payload.get("kind")=="NOTE"
                 and any(query.casefold() in str(r.payload.get(k) or "").casefold()
                         for k in ("record_id","lookup_key","source_reference","text"))]
        _,ranks,meta,order_digest=rank_notes(scope,query,records,configured_policy())
        return {"ranks":ranks[:limit],"ranking":meta,"order_digest":order_digest,
                "truncated":len(ranks)>limit or meta["excluded_count"]>0,"remaining_count":
                max(0,len(ranks)-limit)+meta["excluded_count"],
                "mode":"USER_NAVIGATION_READ_ONLY","revision_id":str(run["revision_id"])}
