"""Scoped asynchronous investigation and proposal reads."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.v1.financial import User, reader
from app.api.v1.resolution import failure
from app.core.security import Identity, require_role, scoped_one
from app.db import models as m
from app.services.approval_service import ResolutionError
from app.services.job_service import enqueue

router=APIRouter(tags=["investigations"])
Analyst=Annotated[Identity,Depends(require_role("ANALYST"))]


class StartBody(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    mode: Literal["RULES","FIXTURE","FIXED_LIVE","AGENT_LIVE"]


@router.post("/cases/{case_id}/investigations",status_code=202)
def start(case_id: UUID,body: StartBody,request: Request,user: Analyst):
    try:
        jid=enqueue(request.app.state.engine,user,case_id,body.mode)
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
                "creation_workflow_version":row["creation_workflow_version"]}
