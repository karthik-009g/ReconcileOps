"""Reviewer-only decision/apply; no arbitrary proposal creation endpoint."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import ApiError
from app.core.security import Identity, require_role
from app.services.approval_service import ResolutionError, apply, decide

router=APIRouter(tags=["resolution"])
Reviewer=Annotated[Identity,Depends(require_role("REVIEWER"))]
Key=Annotated[str,Header(alias="Idempotency-Key",min_length=1,max_length=128)]


class ApplyBody(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    expected_proposal_digest: str=Field(pattern=r"^[0-9a-f]{64}$")


class DecisionBody(ApplyBody):
    reason: str=Field(min_length=1,max_length=1024)


def failure(exc):
    status={
        "NOT_FOUND":404,
        "FORBIDDEN":403,
        "SELF_REVIEW":403,
        "CAMPAIGN_UNAUTHORIZED":403,
        "MODEL_NOT_ALLOWED":403,
        "UNAUTHENTICATED":401,
        "INVALID_DECISION":422,
        "INVALID_IDEMPOTENCY_KEY":422,
        "LIVE_DISABLED":503,
    }.get(exc.code,409)
    return ApiError(status,exc.code,"Resolution request could not be completed.")


@router.post("/proposals/{proposal_id}/approve")
def approve(proposal_id: UUID,body: DecisionBody,request: Request,user: Reviewer,key: Key):
    try:
        return decide(request.app.state.engine,user,proposal_id,body.expected_proposal_digest,key,"APPROVE",body.reason)
    except ResolutionError as exc:
        raise failure(exc) from None


@router.post("/proposals/{proposal_id}/reject")
def reject(proposal_id: UUID,body: DecisionBody,request: Request,user: Reviewer,key: Key):
    try:
        return decide(request.app.state.engine,user,proposal_id,body.expected_proposal_digest,key,"REJECT",body.reason)
    except ResolutionError as exc:
        raise failure(exc) from None


@router.post("/proposals/{proposal_id}/apply")
def apply_proposal(proposal_id: UUID,body: ApplyBody,request: Request,user: Reviewer,key: Key):
    try:
        return apply(request.app.state.engine,user,proposal_id,body.expected_proposal_digest,key)
    except ResolutionError as exc:
        raise failure(exc) from None
