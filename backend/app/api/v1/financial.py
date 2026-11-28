"""Authenticated financial vertical slice; no investigator or approval writes."""
import base64
import hashlib
import hmac
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select

from app.core.errors import ApiError
from app.core.security import Identity, current_identity, require_role, scoped_one, signing_key
from app.db import models as m
from app.domain.canonical import canonical_value
from app.domain.money import minor_string
from app.domain.parser import MAX_UPLOAD, parse_timestamp
from app.domain.reconciler import visible
from app.services.import_service import ActorContext, ImportRejected, import_source
from app.services.reconcile_service import run_reconciliation
from app.services.revision_service import TABLES, SnapshotIntegrityError, load_snapshot

router=APIRouter(tags=["financial"])
User=Annotated[Identity,Depends(current_identity)]
Analyst=Annotated[Identity,Depends(require_role("ANALYST"))]
SourceType=Literal["PAYOUTS","EVENTS","BANK","EVIDENCE","COVERAGE"]
Limit=Annotated[int,Query(ge=1,le=100)]
Cursor=Annotated[str | None,Query(max_length=4096)]


class Schema(BaseModel):
    model_config=ConfigDict(extra="forbid")


class ImportResponse(Schema):
    batch_id: UUID
    status: Literal["SUCCEEDED","FAILED","RECEIVED"]
    row_count: int
    revision_id: UUID | None
    error_code: str | None
    reused: bool


class ImportErrorRow(Schema):
    row_number: int
    code: str


class ImportDetail(Schema):
    batch_id: UUID
    status: str
    source_type: str
    filename: str
    content_sha256: str
    row_count: int
    revision_id: UUID | None
    error_code: str | None
    errors: list[ImportErrorRow]
    next_cursor: str | None


class RunRequest(Schema):
    mode: Literal["CURRENT","REPLAY"]
    as_of: datetime | None=None
    prior_run_id: UUID | None=None
    rules_version: Literal["financial-v1"]="financial-v1"

    @field_validator("as_of",mode="before")
    @classmethod
    def explicit_iso_timestamp(cls,value):
        if value is None:
            return None
        if not isinstance(value,str):
            raise ValueError("explicit ISO timestamp required")
        return parse_timestamp(value)


class RunResponse(Schema):
    run_id: UUID
    revision_id: UUID
    output_digest: str
    observation_count: int


class ObservationResponse(Schema):
    entity_type: Literal["PAYOUT","BANK"]
    entity_key: str
    financial_classification: str
    declared_minor: str | None
    computed_minor: str | None
    actual_minor: str | None
    difference_minor: str | None
    declared_difference_minor: str | None
    linked_event_keys: list[str]
    eligible_bank_keys: list[str]
    related_bank_keys: list[str]
    allocated_bank_key: str | None
    reasons: list[str]
    relevant_digest: str


class RunDetail(Schema):
    run_id: UUID
    revision_id: UUID
    mode: Literal["CURRENT","REPLAY"]
    as_of: datetime
    rules_version: str
    output_digest: str
    observations: list[ObservationResponse]
    next_cursor: str | None


class PayoutResponse(Schema):
    payout_id: str
    settlement_batch_id: str
    currency: Literal["INR"]
    declared_amount_minor: str
    status: Literal["FINALIZED"]
    created_at: str
    cutoff_at: str
    expected_arrival_at: str
    observation: ObservationResponse | None


class PayoutPage(Schema):
    revision_id: UUID
    run_id: UUID | None
    items: list[PayoutResponse]
    next_cursor: str | None


class CaseResponse(Schema):
    case_id: UUID
    entity_type: Literal["PAYOUT","BANK"]
    entity_key: str
    revision_id: UUID
    as_of: datetime
    workflow_state: str
    episode: int
    evidence_version: int
    workflow_version: int
    current_visible: bool
    observation: ObservationResponse
    evidence_keys: list[str]
    coverage_readiness: dict[Literal["PAYOUTS","EVENTS","BANK","EVIDENCE"],bool]


class CasePage(Schema):
    items: list[CaseResponse]
    next_cursor: str | None


class EvidenceResponse(Schema):
    stable_key: str
    revision_id: UUID
    payload_digest: str
    filename: str
    row_number: int
    fields: dict[str,str | None]
    authority: Literal["SOURCE_FACT","TYPED_PROVIDER_MAP","UNTRUSTED_NOTE"]


def actor(user):
    return ActorContext(user.user_id,user.auth_version,user.merchant_id)


def not_found():
    return ApiError(404,"NOT_FOUND","Resource not found.")


def service_error(code,details=None):
    status=({"FORBIDDEN":403,"WRONG_MERCHANT":403,"UPLOAD_TOO_LARGE":413,
             "RUN_NOT_FOUND":404,"SOURCE_ID_CONFLICT":409,"COVERAGE_PARENT_CONFLICT":409,
             "IMPORT_IN_PROGRESS":409,"IMPORT_NOT_PENDING":409,"STALE_AS_OF":409,
             "REPLAY_DIVERGENCE":409,"RULES_VERSION_UNAVAILABLE":409,
             "NO_DATASET_REVISION":409,"DATA_INTEGRITY_ERROR":409,"INTERNAL_ERROR":500}
             .get(code,422))
    return ApiError(status,code,"Financial request could not be completed.",details)


@contextmanager
def reader(request,user) -> Iterator:
    # Recheck identity in the same read transaction. Share-lock merchant first,
    # then identity, matching the writer lock order; no external calls under lock.
    with request.app.state.engine.begin() as conn:
        merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==user.merchant_id)
                              .with_for_update(read=True)).mappings().one_or_none()
        row=conn.execute(select(m.users).where(m.users.c.id==user.user_id,
            m.users.c.merchant_id==user.merchant_id).with_for_update(read=True)).mappings().one_or_none()
        if (merchant is None or row is None or not row["active"] or row["role"]!=user.role
                or row["auth_version"]!=user.auth_version):
            raise ApiError(401,"UNAUTHENTICATED","Invalid or expired credentials.")
        yield conn,merchant


def encode_cursor(request,user,scope,last):
    body=json.dumps([str(user.merchant_id),scope,last],separators=(",",":"),ensure_ascii=True).encode()
    signature=hmac.new(signing_key(request.app.state.settings).encode(),body,hashlib.sha256).digest()
    return base64.urlsafe_b64encode(signature+body).decode().rstrip("=")


def decode_cursor(request,user,scope,cursor):
    if cursor is None:
        return None
    try:
        raw=base64.b64decode(cursor+"="*(-len(cursor)%4),altchars=b"-_",validate=True)
        signature,body=raw[:32],raw[32:]
        check=hmac.new(signing_key(request.app.state.settings).encode(),body,hashlib.sha256).digest()
        if not hmac.compare_digest(signature,check):
            raise ValueError("signature")
        mid,expected,last=json.loads(body)
        if mid!=str(user.merchant_id) or expected!=scope:
            raise ValueError("scope")
        return last
    except (ValueError,TypeError,UnicodeError):
        raise ApiError(409,"INVALID_CURSOR","Cursor is invalid or stale.") from None


def page(request,user,scope,items,key,limit,cursor):
    after=decode_cursor(request,user,scope,cursor)
    if after is not None and not isinstance(after,str):
        raise ApiError(409,"INVALID_CURSOR","Cursor is invalid or stale.")
    items=sorted(items,key=key)
    if after is not None:
        if not any(key(x)==after for x in items):
            raise ApiError(409,"INVALID_CURSOR","Cursor is invalid or stale.")
        items=[x for x in items if key(x)>after]
    selected=items[:limit]
    next_cursor=encode_cursor(request,user,scope,key(selected[-1])) if len(items)>limit else None
    return selected,next_cursor


def snapshot_for(conn,mid,rid):
    if rid is None:
        raise not_found()
    if conn.execute(select(m.dataset_revisions.c.id).where(m.dataset_revisions.c.id==rid,
                    m.dataset_revisions.c.merchant_id==mid)).scalar_one_or_none() is None:
        raise not_found()
    try:
        return load_snapshot(conn,mid,rid)
    except SnapshotIntegrityError:
        raise ApiError(409,"SNAPSHOT_INTEGRITY","Pinned source integrity could not be verified.") from None


@router.post("/imports",response_model=ImportResponse,status_code=201)
def create_import(request: Request,user: Analyst,source_type: Annotated[SourceType,Form()],
                  file: Annotated[UploadFile,File()]):
    try:
        raw=file.file.read(MAX_UPLOAD+1)
        result=import_source(request.app.state.engine,actor(user),source_type,file.filename or "",raw)
    except ImportRejected as exc:
        raise service_error(exc.code) from None
    finally:
        file.file.close()
    if result.status!="SUCCEEDED":
        raise service_error(result.error_code or "INTERNAL_ERROR",{"batch_id":str(result.batch_id),
                             "row_count":result.row_count,"reused":result.reused})
    return ImportResponse(**vars(result))


@router.get("/imports/{batch_id}",response_model=ImportDetail)
def import_detail(batch_id: UUID,request: Request,user: User,limit: Limit=25,cursor: Cursor=None):
    with reader(request,user) as (conn,_):
        batch=scoped_one(conn,m.import_batches,batch_id,user)
        errors=conn.execute(select(m.raw_import_rows.c.row_number,m.raw_import_rows.c.error_json)
            .where(m.raw_import_rows.c.merchant_id==user.merchant_id,m.raw_import_rows.c.batch_id==batch_id,
                   m.raw_import_rows.c.validation_status=="INVALID")).mappings().all()
        selected,nxt=page(request,user,["import",str(batch_id),batch["status"]],errors,
                          lambda r:f'{r["row_number"]:010d}',limit,cursor)
        return ImportDetail(batch_id=batch_id,status=batch["status"],source_type=batch["source_type"],
            filename=batch["filename"],content_sha256=batch["content_sha256"],row_count=batch["row_count"],
            revision_id=batch["published_revision_id"],error_code=batch["error_json"]["code"] if batch["error_json"] else None,
            errors=[ImportErrorRow(row_number=r["row_number"],code=r["error_json"]["code"]) for r in selected],
            next_cursor=nxt)


@router.post("/reconciliation-runs",response_model=RunResponse,status_code=201)
def create_run(body: RunRequest,request: Request,user: Analyst):
    try:
        result=run_reconciliation(request.app.state.engine,actor(user),body.as_of,body.mode,body.prior_run_id)
    except ImportRejected as exc:
        raise service_error(exc.code) from None
    except SnapshotIntegrityError:
        raise ApiError(409,"SNAPSHOT_INTEGRITY","Pinned source integrity could not be verified.") from None
    return RunResponse(**vars(result))


def observation(row):
    amounts={key:None if row[column] is None else minor_string(row[column]) for key,column in
        (("computed_minor","expected_minor"),("declared_minor","declared_minor"),("actual_minor","actual_minor"),
         ("difference_minor","difference_minor"),("declared_difference_minor","declared_difference_minor"))}
    evidence,candidates=row["evidence_json"],row["candidate_keys_json"]
    return ObservationResponse(entity_type=row["entity_type"],entity_key=row["stable_entity_key"],
        financial_classification=row["classification"],**amounts,
        linked_event_keys=evidence["linked_event_keys"],reasons=evidence["reasons"],
        eligible_bank_keys=candidates["eligible"],related_bank_keys=candidates["related"],
        allocated_bank_key=candidates["allocated_bank_key"],relevant_digest=row["relevant_hash"])


def run_rows(conn,mid,rid):
    return conn.execute(select(m.reconciliation_observations).where(
        m.reconciliation_observations.c.merchant_id==mid,m.reconciliation_observations.c.run_id==rid)).mappings().all()


@router.get("/reconciliation-runs/{run_id}",response_model=RunDetail)
def run_detail(run_id: UUID,request: Request,user: User,limit: Limit=25,cursor: Cursor=None):
    with reader(request,user) as (conn,_):
        run=scoped_one(conn,m.reconciliation_runs,run_id,user)
        selected,nxt=page(request,user,["run",str(run_id)],run_rows(conn,user.merchant_id,run_id),
                          lambda r:r["entity_type"]+":"+r["stable_entity_key"],limit,cursor)
        return RunDetail(run_id=run_id,revision_id=run["revision_id"],mode=run["mode"],as_of=run["as_of"],
            rules_version=run["rules_version"],output_digest=run["output_digest"],
            observations=[observation(r) for r in selected],next_cursor=nxt)


def payout_data(conn,merchant,user,revision_id):
    rid=revision_id or merchant["current_revision_id"]
    snapshot=snapshot_for(conn,user.merchant_id,rid)
    run_id=merchant["current_run_id"]
    obs={}
    if run_id:
        run=scoped_one(conn,m.reconciliation_runs,run_id,user)
        if run["revision_id"]==rid:
            obs={r["stable_entity_key"]:observation(r) for r in run_rows(conn,user.merchant_id,run_id)
                 if r["entity_type"]=="PAYOUT"}
        else:
            run_id=None
    items=[PayoutResponse(**{k:v for k,v in row.items() if k!="merchant_id"},
                          observation=obs.get(row["payout_id"])) for row in snapshot.facts["PAYOUTS"]]
    return rid,run_id,items


@router.get("/payouts",response_model=PayoutPage)
def payouts(request: Request,user: User,revision_id: UUID | None=None,limit: Limit=25,cursor: Cursor=None):
    with reader(request,user) as (conn,merchant):
        rid,run_id,items=payout_data(conn,merchant,user,revision_id)
        selected,nxt=page(request,user,["payout",str(rid),str(run_id)],items,lambda r:r.payout_id,limit,cursor)
        return PayoutPage(revision_id=rid,run_id=run_id,items=selected,next_cursor=nxt)


@router.get("/payouts/{payout_id}",response_model=PayoutResponse)
def payout_detail(payout_id: str,request: Request,user: User,revision_id: UUID | None=None):
    with reader(request,user) as (conn,merchant):
        _,_,items=payout_data(conn,merchant,user,revision_id)
        result=next((row for row in items if row.payout_id==payout_id),None)
        if result is None:
            raise not_found()
        return result


def case_context(conn,user,case):
    row=scoped_one(conn,m.reconciliation_observations,case["latest_observation_id"],user)
    run=scoped_one(conn,m.reconciliation_runs,row["run_id"],user)
    snap=snapshot_for(conn,user.merchant_id,run["revision_id"])
    obs=observation(row)
    facts={}
    if obs.entity_type=="BANK":
        facts={("BANK",r["bank_entry_id"]):r for r in visible(snap,"BANK",run["as_of"])
               if r["bank_entry_id"]==obs.entity_key}
    else:
        payout=next((r for r in visible(snap,"PAYOUTS",run["as_of"]) if r["payout_id"]==obs.entity_key),None)
        if payout is None:
            raise ApiError(409,"SNAPSHOT_INTEGRITY","Pinned payout missing.")
        facts["PAYOUTS",obs.entity_key]=payout
        events=[r for r in visible(snap,"EVENTS",run["as_of"])
                if r["settlement_batch_id"]==payout["settlement_batch_id"] or r["event_id"] in obs.linked_event_keys]
        event_keys={r["event_id"] for r in events}
        facts.update({("EVENTS",r["event_id"]):r for r in events})
        facts.update({("BANK",r["bank_entry_id"]):r for r in visible(snap,"BANK",run["as_of"])
                      if r["bank_entry_id"] in obs.related_bank_keys})
        # Notes are navigation leads only. Exact source references in text or
        # lookup fields scope the click-through; unrelated notes are not exposed.
        refs={r["source_reference"] for r in events}|{obs.entity_key}
        for r in visible(snap,"EVIDENCE",run["as_of"]):
            if ((r["kind"]=="PROVIDER_MAP" and (r["event_ref"] in event_keys or r["payout_ref"]==obs.entity_key))
                    or (r["kind"]=="NOTE" and (r["lookup_key"] in refs or r["source_reference"] in refs
                        or any(ref in r["text"] for ref in refs)))):
                facts["EVIDENCE",r["record_id"]]=r
    return run,obs,facts,dict(snap.manifest["coverage_readiness"])


PREFIX={"PAYOUTS":"PAYOUT","EVENTS":"EVENT","BANK":"BANK","EVIDENCE":"EVIDENCE"}


def public_case(conn,user,case):
    run,obs,facts,coverage=case_context(conn,user,case)
    return CaseResponse(case_id=case["id"],entity_type=case["entity_type"],entity_key=case["stable_entity_key"],
        revision_id=run["revision_id"],as_of=run["as_of"],workflow_state=case["workflow_state"],
        episode=case["episode"],evidence_version=case["evidence_version"],workflow_version=case["workflow_version"],
        current_visible=case["current_visible"],observation=obs,
        evidence_keys=sorted(PREFIX[k]+":"+v for k,v in facts),coverage_readiness=coverage)


@router.get("/cases",response_model=CasePage)
def cases(request: Request,user: User,limit: Limit=25,cursor: Cursor=None,
          financial: Annotated[str | None,Query(max_length=40)]=None,
          workflow: Annotated[str | None,Query(max_length=40)]=None):
    with reader(request,user) as (conn,merchant):
        query=select(m.exception_cases).where(m.exception_cases.c.merchant_id==user.merchant_id,
                    m.exception_cases.c.current_visible.is_(True))
        if workflow is not None:
            query=query.where(m.exception_cases.c.workflow_state==workflow)
        if financial is not None:
            query=query.join(m.reconciliation_observations,
                m.reconciliation_observations.c.id==m.exception_cases.c.latest_observation_id).where(
                m.reconciliation_observations.c.merchant_id==user.merchant_id,
                m.reconciliation_observations.c.classification==financial)
        rows=conn.execute(query).mappings().all()
        scope=["cases",str(merchant["current_run_id"])]
        if financial is not None or workflow is not None:
            scope.extend([financial,workflow])
        selected,nxt=page(request,user,scope,rows,
                          lambda r:r["entity_type"]+":"+r["stable_entity_key"],limit,cursor)
        return CasePage(items=[public_case(conn,user,row) for row in selected],next_cursor=nxt)


@router.get("/cases/{case_id}",response_model=CaseResponse)
def case_detail(case_id: UUID,request: Request,user: User):
    with reader(request,user) as (conn,_):
        return public_case(conn,user,scoped_one(conn,m.exception_cases,case_id,user))


@router.get("/cases/{case_id}/evidence/{key:path}",response_model=EvidenceResponse)
def evidence(case_id: UUID,key: str,request: Request,user: User):
    with reader(request,user) as (conn,_):
        case=scoped_one(conn,m.exception_cases,case_id,user)
        run,_,facts,_=case_context(conn,user,case)
        selected=next(((kind,stable,payload) for (kind,stable),payload in facts.items()
                       if PREFIX[kind]+":"+stable==key),None)
        if selected is None:
            raise not_found()
        kind,stable,payload=selected
        table,column,_=TABLES[kind]
        raw=conn.execute(select(m.raw_import_rows.c.row_number,m.raw_import_rows.c.payload_sha256,
            m.import_batches.c.filename).select_from(m.raw_import_rows).join(table,table.c.raw_row_id==m.raw_import_rows.c.id)
            .join(m.import_batches,m.import_batches.c.id==m.raw_import_rows.c.batch_id)
            .where(table.c.merchant_id==user.merchant_id,table.c[column]==stable,
                   m.raw_import_rows.c.merchant_id==user.merchant_id,m.import_batches.c.merchant_id==user.merchant_id)
            ).mappings().one()
        authority=("UNTRUSTED_NOTE" if kind=="EVIDENCE" and payload["kind"]=="NOTE" else
                   "TYPED_PROVIDER_MAP" if kind=="EVIDENCE" else "SOURCE_FACT")
        fields=canonical_value({k:v for k,v in payload.items() if k!="merchant_id"})
        return EvidenceResponse(stable_key=key,revision_id=run["revision_id"],payload_digest=raw["payload_sha256"],
            filename=raw["filename"],row_number=raw["row_number"],fields=fields,authority=authority)
