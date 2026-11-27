"""Stable, scoped revision publication. Caller must hold the merchant row lock."""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, select

from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value, sha256_bytes, source_set_digest
from app.domain.event_rules import source_link_violations
from app.domain.input_schemas import EventInput, PayoutInput
from app.domain.money import minor_string

TABLES = {
    "PAYOUTS": (m.processor_payouts, "provider_payout_id", "payout_id"),
    "EVENTS": (m.processor_events, "provider_event_id", "event_id"),
    "BANK": (m.bank_entries, "bank_entry_id", "bank_entry_id"),
    "EVIDENCE": (m.operational_evidence, "record_id", "record_id"),
}
IST = ZoneInfo("Asia/Kolkata")


def scoped_rows(conn: Connection, table, merchant: UUID):
    return conn.execute(select(table).where(table.c.merchant_id == merchant)).mappings().all()


def source_payload(kind, row, code):
    _, internal, external = TABLES[kind]
    data = {k: v for k, v in row.items() if k not in {"id", "merchant_id", "raw_row_id"}}
    data["merchant_id"] = code
    data[external] = data.pop(internal)
    if kind == "EVENTS":
        data["payout_id"] = data.pop("source_payout_ref")
    for name in ("declared_amount_minor", "signed_amount_minor"):
        if name in data:
            data[name] = minor_string(data[name])
    return canonical_value(data)


def resolve_source_links(conn, merchant, code, now):
    payouts = {r["provider_payout_id"]: r for r in scoped_rows(conn, m.processor_payouts, merchant)}
    events = scoped_rows(conn, m.processor_events, merchant)
    links = {r["event_id"]: r for r in scoped_rows(conn, m.event_payout_links, merchant)}
    issues = []
    for e in events:
        explicit = e["source_payout_ref"]
        if explicit is None or explicit not in payouts:
            continue
        p = payouts[explicit]
        event = EventInput(event_id=e["provider_event_id"], merchant_id=code,
                           settlement_batch_id=e["settlement_batch_id"], payout_id=explicit,
                           event_type=e["event_type"], signed_amount_minor=e["signed_amount_minor"],
                           currency=e["currency"], status=e["status"], booked_at=e["booked_at"],
                           source_reference=e["source_reference"])
        payout = PayoutInput(payout_id=p["provider_payout_id"], merchant_id=code,
                             settlement_batch_id=p["settlement_batch_id"], currency=p["currency"],
                             declared_amount_minor=p["declared_amount_minor"], status=p["status"],
                             created_at=p["created_at"], cutoff_at=p["cutoff_at"],
                             expected_arrival_at=p["expected_arrival_at"])
        reasons = list(source_link_violations(event, payout))
        existing = links.get(e["id"])
        if existing is not None and (existing["payout_id"] != p["id"] or existing["basis"] != "SOURCE"):
            reasons.append("EXISTING_LINK_CONFLICT")
        if reasons:
            issues.append({"event_key":e["provider_event_id"],"payout_key":explicit,
                           "violations":sorted(set(reasons))})
        elif existing is None:
            conn.execute(m.event_payout_links.insert().values(merchant_id=merchant,
                         event_id=e["id"],payout_id=p["id"],basis="SOURCE",created_at=now))
    return sorted(issues,key=lambda r:(r["event_key"],r["payout_key"]))


def active_coverage(conn, merchant):
    rows = scoped_rows(conn,m.coverage_manifests,merchant)
    parents = {r["supersedes_id"] for r in rows if r["supersedes_id"] is not None}
    leaves = [r for r in rows if r["id"] not in parents]
    if len(leaves)>1:
        raise ValueError("conflicting active coverage chain")
    return leaves[0] if leaves else None


def scoped_coverage_facts(kind, rows, scope):
    name = {"PAYOUTS":"created_at","EVENTS":"booked_at","BANK":"value_date","EVIDENCE":"observed_at"}[kind]
    start,end = scope["start"],scope["end"]
    selected=[]
    for r in rows:
        stamp=r[name]
        day=stamp if kind=="BANK" else stamp.astimezone(IST).date()
        if start<=day.isoformat()<=end:
            selected.append(r)
    return selected


def build_manifest(conn, merchant, code, imported_source, link_issues):
    facts = []
    rows_by_kind = {}
    digests = {}
    raw = {r["id"]:r for r in scoped_rows(conn,m.raw_import_rows,merchant)}
    for kind,(table,internal,_) in TABLES.items():
        rows=scoped_rows(conn,table,merchant)
        rows_by_kind[kind]=rows
        for row in rows:
            original=raw.get(row["raw_row_id"])
            payload=source_payload(kind,row,code)
            digest=canonical_digest(payload)
            if original is None or original["validation_status"]!="VALID" or original["payload_sha256"]!=digest:
                raise ValueError("normalized fact and source provenance differ")
            if canonical_digest(original["payload_json"])!=digest:
                raise ValueError("raw canonical payload mismatch")
            item={"key":[code,kind,row[internal]],"payload_sha256":digest}
            facts.append(item)
            digests[kind,row[internal]]=item
    events={r["id"]:r["provider_event_id"] for r in rows_by_kind["EVENTS"]}
    payouts={r["id"]:r["provider_payout_id"] for r in rows_by_kind["PAYOUTS"]}
    links=[{"event_key":events[r["event_id"]],"payout_key":payouts[r["payout_id"]],
            "basis":r["basis"]} for r in scoped_rows(conn,m.event_payout_links,merchant)]
    known=set(conn.execute(select(m.import_batches.c.source_type).where(
        m.import_batches.c.merchant_id==merchant,m.import_batches.c.status=="SUCCEEDED")).scalars())
    known.add(imported_source)
    coverage=active_coverage(conn,merchant)
    coverage_payload=None
    readiness={}
    if coverage:
        scope=coverage["scope_json"]
        coverage_payload={"coverage_id":coverage["coverage_id"],
                          "payload_sha256":coverage["payload_sha256"],
                          "scope":scope,"sources":coverage["sources_json"]}
        for kind,(_,internal,_) in TABLES.items():
            expected=coverage["sources_json"][kind]
            actual=[digests[kind,r[internal]] for r in scoped_coverage_facts(kind,rows_by_kind[kind],scope)]
            ids=sorted(x["key"][-1] for x in actual)
            readiness[kind]=(kind in known and expected["complete"] is True
                             and ids==expected["expected_ids"]
                             and source_set_digest(actual)==expected["payload_sha256"])
    else:
        readiness={kind:False for kind in TABLES}
    return {"schema_version":1,"canonical_version":"canon-v1","merchant_code":code,
            "facts":sorted(facts,key=lambda x:x["key"]),
            "links":sorted(links,key=lambda x:(x["event_key"],x["payout_key"])),
            "known_sources":sorted(known),"coverage":coverage_payload,
            "coverage_readiness":readiness,"source_link_issues":link_issues}


def publish_revision(conn, merchant_row, source_type, now: datetime):
    mid,code=merchant_row["id"],merchant_row["code"]
    issues=resolve_source_links(conn,mid,code,now)
    manifest=build_manifest(conn,mid,code,source_type,issues)
    digest=canonical_digest(manifest)
    parent=merchant_row["current_revision_id"]
    prior=None
    if parent is not None:
        prior=conn.execute(select(m.dataset_revisions).where(
            m.dataset_revisions.c.id==parent,m.dataset_revisions.c.merchant_id==mid)).mappings().one()
        if canonical_digest(prior["manifest_json"])!=prior["manifest_sha256"]:
            raise ValueError("current revision manifest corrupt")
        if prior["manifest_sha256"]==digest:
            return prior["id"],False
    rid=conn.execute(m.dataset_revisions.insert().values(merchant_id=mid,
        revision_no=prior["revision_no"]+1 if prior else 1,parent_id=parent,
        published_at=now,manifest_json=manifest,manifest_sha256=digest,schema_version=1
    ).returning(m.dataset_revisions.c.id)).scalar_one()
    conn.execute(m.merchants.update().where(m.merchants.c.id==mid).values(current_revision_id=rid))
    return rid,True


class SnapshotIntegrityError(ValueError):
    """Explicit historical replay refusal; never fall back to current state."""


@dataclass(frozen=True)
class Snapshot:
    merchant_code: str
    revision_id: UUID
    revision_no: int
    revision_digest: str
    manifest: Mapping
    facts: Mapping
    links: tuple


def freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({k:freeze(v) for k,v in value.items()})
    if isinstance(value, list):
        return tuple(freeze(v) for v in value)
    return value


def load_snapshot(conn, merchant_id: UUID, revision_id: UUID) -> Snapshot:
    """Load only pinned business keys, verify normalized provenance and coverage.

    The caller selects merchant and revision under its authorization contract.
    Historical links and coverage come from the manifest, never the latest
    pointer. No writes; administrator tampering with both data and every
    digest is outside this checksum integrity contract.
    """
    if revision_id is None:
        raise SnapshotIntegrityError("EXPLICIT_REVISION_REQUIRED")
    try:
        merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==merchant_id)).mappings().one_or_none()
        revision=conn.execute(select(m.dataset_revisions).where(
            m.dataset_revisions.c.merchant_id==merchant_id,
            m.dataset_revisions.c.id==revision_id)).mappings().one_or_none()
        if merchant is None or revision is None:
            raise SnapshotIntegrityError("REVISION_NOT_FOUND")
        manifest=revision["manifest_json"]
        if (revision["schema_version"]!=1 or manifest["schema_version"]!=1
                or manifest["canonical_version"]!="canon-v1"
                or manifest["merchant_code"]!=merchant["code"]
                or canonical_digest(manifest)!=revision["manifest_sha256"]):
            raise SnapshotIntegrityError("REVISION_DIGEST_OR_SCHEMA_MISMATCH")
        code=merchant["code"]
        grouped={kind:{} for kind in TABLES}
        for item in manifest["facts"]:
            scope,kind,key=item["key"]
            if scope!=code or kind not in grouped or key in grouped[kind]:
                raise SnapshotIntegrityError("INVALID_OR_DUPLICATE_FACT_KEY")
            grouped[kind][key]=item["payload_sha256"]
        expected_keys=[list(item["key"]) for item in manifest["facts"]]
        if expected_keys!=sorted(expected_keys):
            raise SnapshotIntegrityError("UNSORTED_MANIFEST_KEYS")
        all_facts={}
        ids_by_kind={}
        actual_rows={}
        validated_batches={}
        for kind,(table,internal,_) in TABLES.items():
            expected=grouped[kind]
            rows=conn.execute(select(table).where(table.c.merchant_id==merchant_id,
                  table.c[internal].in_(list(expected)))).mappings().all() if expected else []
            if {r[internal] for r in rows}!=set(expected):
                raise SnapshotIntegrityError("MISSING_HISTORICAL_FACT")
            raw_ids=[r["raw_row_id"] for r in rows]
            raw_rows={r["id"]:r for r in conn.execute(select(m.raw_import_rows).where(
                m.raw_import_rows.c.merchant_id==merchant_id,
                m.raw_import_rows.c.id.in_(raw_ids))).mappings()} if raw_ids else {}
            payloads={}
            for row in rows:
                key=row[internal]
                payload=source_payload(kind,row,code)
                digest=canonical_digest(payload)
                raw=raw_rows.get(row["raw_row_id"])
                if (digest!=expected[key] or raw is None or raw["validation_status"]!="VALID"
                        or raw["payload_sha256"]!=digest or canonical_digest(raw["payload_json"])!=digest):
                    raise SnapshotIntegrityError("HISTORICAL_FACT_DIGEST_MISMATCH")
                bid=raw["batch_id"]
                batch=validated_batches.get(bid)
                if batch is None:
                    batch=conn.execute(select(m.import_batches).where(
                        m.import_batches.c.merchant_id==merchant_id,m.import_batches.c.id==bid
                    )).mappings().one_or_none()
                    if (batch is None or batch["status"]!="SUCCEEDED"
                            or batch["published_at"] is None or batch["published_at"]<batch["created_at"]
                            or batch["raw_content"] is None
                            or sha256_bytes(batch["raw_content"])!=batch["content_sha256"]):
                        raise SnapshotIntegrityError("HISTORICAL_BATCH_INTEGRITY")
                    validated_batches[bid]=batch
                if batch["source_type"]!=kind:
                    raise SnapshotIntegrityError("HISTORICAL_BATCH_SOURCE_MISMATCH")
                payloads[key]=payload
            ids_by_kind[kind]={r[internal]:r["id"] for r in rows}
            actual_rows[kind]=rows
            all_facts[kind]=[payloads[k] for k in sorted(payloads)]
        existing_links={r["event_id"]:r for r in scoped_rows(conn,m.event_payout_links,merchant_id)}
        seen=set()
        for link in manifest["links"]:
            event,payout,basis=link["event_key"],link["payout_key"],link["basis"]
            if event in seen or event not in ids_by_kind["EVENTS"] or payout not in ids_by_kind["PAYOUTS"]:
                raise SnapshotIntegrityError("INVALID_HISTORICAL_LINK")
            seen.add(event)
            row=existing_links.get(ids_by_kind["EVENTS"][event])
            if row is None or row["payout_id"]!=ids_by_kind["PAYOUTS"][payout] or row["basis"]!=basis:
                raise SnapshotIntegrityError("HISTORICAL_LINK_MISMATCH")
        coverage=manifest["coverage"]
        readiness={kind:False for kind in TABLES}
        known=manifest["known_sources"]
        if known!=sorted(set(known)) or not set(known)<={*TABLES,"COVERAGE"}:
            raise SnapshotIntegrityError("INVALID_SOURCE_PRESENCE")
        if coverage is not None:
            row=conn.execute(select(m.coverage_manifests).where(
                m.coverage_manifests.c.merchant_id==merchant_id,
                m.coverage_manifests.c.coverage_id==coverage["coverage_id"])).mappings().one_or_none()
            if row is None:
                raise SnapshotIntegrityError("MISSING_HISTORICAL_COVERAGE")
            parent=None
            if row["supersedes_id"] is not None:
                parent=conn.execute(select(m.coverage_manifests.c.coverage_id).where(
                    m.coverage_manifests.c.merchant_id==merchant_id,
                    m.coverage_manifests.c.id==row["supersedes_id"])).scalar_one_or_none()
                if parent is None:
                    raise SnapshotIntegrityError("MISSING_COVERAGE_PARENT")
            data={"schema_version":1,"merchant_id":code,"coverage_id":row["coverage_id"],
                  "supersedes_id":parent,"scope":row["scope_json"],"sources":row["sources_json"]}
            batch=conn.execute(select(m.import_batches).where(
                m.import_batches.c.merchant_id==merchant_id,m.import_batches.c.id==row["batch_id"]
            )).mappings().one_or_none()
            if (canonical_digest(data)!=row["payload_sha256"]
                    or row["payload_sha256"]!=coverage["payload_sha256"]
                    or row["scope_json"]!=coverage["scope"]
                    or row["sources_json"]!=coverage["sources"]
                    or batch is None or batch["status"]!="SUCCEEDED" or batch["source_type"]!="COVERAGE"
                    or batch["raw_content"] is None or sha256_bytes(batch["raw_content"])!=batch["content_sha256"]):
                raise SnapshotIntegrityError("HISTORICAL_COVERAGE_DIGEST_MISMATCH")
            for kind,(_,internal,_) in TABLES.items():
                selected=scoped_coverage_facts(kind,actual_rows[kind],coverage["scope"])
                entries=[{"key":[code,kind,r[internal]],"payload_sha256":grouped[kind][r[internal]]} for r in selected]
                declaration=coverage["sources"][kind]
                readiness[kind]=(kind in known and declaration["complete"] is True
                                 and sorted(e["key"][-1] for e in entries)==declaration["expected_ids"]
                                 and source_set_digest(entries)==declaration["payload_sha256"])
        if readiness!=manifest["coverage_readiness"]:
            raise SnapshotIntegrityError("HISTORICAL_COVERAGE_READINESS_MISMATCH")
        return Snapshot(code,revision_id,revision["revision_no"],revision["manifest_sha256"],
                        freeze(manifest),freeze(all_facts),freeze(manifest["links"]))
    except SnapshotIntegrityError:
        raise
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        raise SnapshotIntegrityError("INVALID_HISTORICAL_SNAPSHOT") from exc
