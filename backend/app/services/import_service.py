"""T09 durable attempts and atomic normalized publication.

Internal service only; caller supplies a server-authenticated identity and
auth_version, never a merchant selected from the request body. No HTTP route
is exposed before authentication/authorization is implemented.
"""
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePath
from uuid import UUID

from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError

from app.db import models as m
from app.domain.canonical import canonical_value, sha256_bytes
from app.domain.parser import (
    MAX_UPLOAD,
    SourceValidationError,
    parse_coverage,
    parse_csv,
    validate_row,
)
from app.services.revision_service import TABLES, active_coverage, publish_revision
from app.services.workflow_state import invalidate_revision


@dataclass(frozen=True)
class ActorContext:
    user_id: UUID
    auth_version: int
    merchant_id: UUID | None = None


@dataclass(frozen=True)
class ImportResult:
    batch_id: UUID
    status: str
    row_count: int
    revision_id: UUID | None
    error_code: str | None
    reused: bool


class ImportRejected(ValueError):
    def __init__(self, code, row_number=None):
        self.code=code
        self.row_number=row_number
        super().__init__(code)


def lock_actor(conn, actor):
    identity=conn.execute(select(m.users.c.merchant_id).where(m.users.c.id==actor.user_id)).scalar_one_or_none()
    if identity is None or (actor.merchant_id is not None and actor.merchant_id!=identity):
        raise ImportRejected("FORBIDDEN")
    merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==identity).with_for_update()).mappings().one()
    current=conn.execute(select(m.users).where(m.users.c.id==actor.user_id).with_for_update()).mappings().one_or_none()
    if (current is None or current["merchant_id"]!=identity or not current["active"]
            or current["role"]!="ANALYST" or current["auth_version"]!=actor.auth_version):
        raise ImportRejected("FORBIDDEN")
    return merchant


def batch_result(row,reused):
    error=row["error_json"]
    return ImportResult(row["id"],row["status"],row["row_count"],row["published_revision_id"],
                        error["code"] if error else None,reused)


def read_batch(conn, mid, bid):
    return conn.execute(select(m.import_batches).where(m.import_batches.c.id==bid,
        m.import_batches.c.merchant_id==mid)).mappings().one()


def reserve_attempt(engine, actor, kind, filename, raw, now):
    with engine.begin() as conn:
        merchant=lock_actor(conn,actor)
        mid=merchant["id"]
        digest=sha256_bytes(raw)
        existing=conn.execute(select(m.import_batches).where(
            m.import_batches.c.merchant_id==mid,m.import_batches.c.source_type==kind,
            m.import_batches.c.content_sha256==digest).with_for_update()).mappings().one_or_none()
        if existing:
            if existing["status"]=="RECEIVED":
                raise ImportRejected("IMPORT_IN_PROGRESS")
            return mid,existing["id"],batch_result(existing,True)
        bid=conn.execute(m.import_batches.insert().values(merchant_id=mid,actor_id=actor.user_id,
            source_type=kind,filename=filename,content_sha256=digest,raw_content=raw,
            row_count=0,status="RECEIVED",created_at=now).returning(m.import_batches.c.id)).scalar_one()
        return mid,bid,None


def finalize_failure(engine, mid, bid, code, row_number=None, rows=()):
    # A failed normalized transaction has already rolled back. Record only
    # the bounded attempt and invalid raw rows, in a fresh transaction.
    error={"code":code,"row_number":row_number}
    with engine.begin() as conn:
        conn.execute(select(m.merchants.c.id).where(m.merchants.c.id==mid).with_for_update()).one()
        batch=read_batch(conn,mid,bid)
        if batch["status"]!="RECEIVED":
            return batch_result(batch,True)
        for row in rows:
            # Do not retain normalized rows from another merchant. Raw bytes
            # remain confined to this internal receipt, never evidence output.
            conn.execute(m.raw_import_rows.insert().values(merchant_id=mid,batch_id=bid,
                row_number=row.row_number,payload_json=row.payload,payload_sha256=row.payload_sha256,
                validation_status="INVALID",error_json=error))
        conn.execute(m.import_batches.update().where(m.import_batches.c.id==bid,
            m.import_batches.c.merchant_id==mid).values(status="FAILED",row_count=len(rows),error_json=error))
        return batch_result(read_batch(conn,mid,bid),False)


def publish_csv(conn, merchant, bid, parsed):
    mid,code=merchant["id"],merchant["code"]
    table,internal,external=TABLES[parsed.source_type]
    if any(row.payload["merchant_id"]!=code for row in parsed.rows):
        raise ImportRejected("WRONG_MERCHANT")
    incoming={row.key[-1]:row for row in parsed.rows}
    prior={}
    if incoming:
        statement=select(table.c[internal],m.raw_import_rows.c.payload_sha256).join(
            m.raw_import_rows,table.c.raw_row_id==m.raw_import_rows.c.id
        ).where(table.c.merchant_id==mid,m.raw_import_rows.c.merchant_id==mid,
                table.c[internal].in_(list(incoming)))
        prior=dict(conn.execute(statement).tuples().all())
    for row in parsed.rows:
        if row.key[-1] in prior and prior[row.key[-1]]!=row.payload_sha256:
            raise ImportRejected("SOURCE_ID_CONFLICT",row.row_number)
    validated=[(row,validate_row(row)) for row in parsed.rows]
    for row,typed in validated:
        raw_id=conn.execute(m.raw_import_rows.insert().values(merchant_id=mid,batch_id=bid,
            row_number=row.row_number,payload_json=row.payload,payload_sha256=row.payload_sha256,
            validation_status="VALID").returning(m.raw_import_rows.c.id)).scalar_one()
        if row.key[-1] in prior:
            continue
        data=typed.model_dump()
        data["merchant_id"]=mid
        data[internal]=data.pop(external)
        if parsed.source_type=="EVENTS":
            data["source_payout_ref"]=data.pop("payout_id")
        conn.execute(table.insert().values(**data,raw_row_id=raw_id))
    return len(parsed.rows)


def publish_coverage(conn, merchant, bid, parsed):
    model,_,digest=parsed
    mid,code=merchant["id"],merchant["code"]
    if model.merchant_id!=code:
        raise ImportRejected("WRONG_MERCHANT")
    previous=conn.execute(select(m.coverage_manifests).where(
        m.coverage_manifests.c.merchant_id==mid,
        m.coverage_manifests.c.coverage_id==model.coverage_id)).mappings().one_or_none()
    if previous:
        if previous["payload_sha256"]!=digest:
            raise ImportRejected("SOURCE_ID_CONFLICT")
        return 1
    active=active_coverage(conn,mid)
    if (active["coverage_id"] if active else None)!=model.supersedes_id:
        raise ImportRejected("COVERAGE_PARENT_CONFLICT")
    conn.execute(m.coverage_manifests.insert().values(merchant_id=mid,coverage_id=model.coverage_id,
        supersedes_id=active["id"] if active else None,scope_json=canonical_value(model.scope.model_dump()),
        sources_json=canonical_value({k:v.model_dump() for k,v in model.sources.items()}),
        payload_sha256=digest,batch_id=bid))
    return 1


def import_source(engine: Engine, actor: ActorContext, kind: str, filename: str, raw: bytes) -> ImportResult:
    if kind not in {*TABLES,"COVERAGE"}:
        raise ImportRejected("UNSUPPORTED_SOURCE")
    if not isinstance(raw,bytes) or len(raw)>MAX_UPLOAD:
        raise ImportRejected("UPLOAD_TOO_LARGE")
    if (not isinstance(filename,str) or not filename or len(filename)>255
            or PurePath(filename).name!=filename or "/" in filename or "\\" in filename
            or any(ord(c)<32 for c in filename)):
        raise ImportRejected("INVALID_FILENAME")
    now=datetime.now(UTC)
    mid,bid,existing=reserve_attempt(engine,actor,kind,filename,raw,now)
    if existing is not None:
        return existing
    parsed_rows=()
    try:
        parsed=parse_coverage(raw) if kind=="COVERAGE" else parse_csv(raw,kind,semantic=False)
        if kind!="COVERAGE":
            parsed_rows=parsed.rows
        with engine.begin() as conn:
            merchant=lock_actor(conn,actor)
            if merchant["id"]!=mid:
                raise ImportRejected("FORBIDDEN")
            batch=read_batch(conn,mid,bid)
            if batch["status"]!="RECEIVED":
                raise ImportRejected("IMPORT_NOT_PENDING")
            count=(publish_coverage(conn,merchant,bid,parsed) if kind=="COVERAGE"
                   else publish_csv(conn,merchant,bid,parsed))
            rid,changed=publish_revision(conn,merchant,kind,datetime.now(UTC))
            if changed:
                invalidate_revision(conn,mid,datetime.now(UTC))
            conn.execute(m.import_batches.update().where(m.import_batches.c.id==bid,
                m.import_batches.c.merchant_id==mid).values(status="SUCCEEDED",row_count=count,
                published_revision_id=rid,published_at=datetime.now(UTC)))
            return batch_result(read_batch(conn,mid,bid),False)
    except SourceValidationError as exc:
        return finalize_failure(engine,mid,bid,"INVALID_SOURCE",exc.row_number,parsed_rows)
    except ImportRejected as exc:
        # Cross-scope rows are not materialized in raw-row tables; exact bytes
        # remain internal and are never exposed to the investigator.
        rows=() if exc.code in {"FORBIDDEN","WRONG_MERCHANT"} else parsed_rows
        return finalize_failure(engine,mid,bid,exc.code,exc.row_number,rows)
    except (SQLAlchemyError,ValueError):
        return finalize_failure(engine,mid,bid,"DATA_INTEGRITY_ERROR",None,parsed_rows)
    except Exception:
        finalize_failure(engine,mid,bid,"INTERNAL_ERROR")
        raise
