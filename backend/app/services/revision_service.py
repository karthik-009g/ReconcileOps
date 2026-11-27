"""Stable, scoped revision publication. Caller must hold the merchant row lock."""
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, select

from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value, source_set_digest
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
