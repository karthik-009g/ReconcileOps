"""Strict JSON tool allowlist, bounded actual deliveries and replayable safe trace."""
import base64
import hashlib
import hmac
import json
import re
import secrets
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent.models import ManifestBuilder
from app.agent.tools import candidate_preview
from app.domain.canonical import canonical_digest
from app.domain.money import parse_minor
from app.ml.navigation import configured_policy, rank_notes

MAX_CALLS=12
PAGE_SIZE=20


class ToolError(ValueError):
    pass


class Args(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")


class Empty(Args):
    pass


class Page(Args):
    cursor: str | None=Field(default=None,max_length=4096)


class SearchEvents(Page):
    reference: str | None=Field(default=None,min_length=1,max_length=128)
    event_type: Literal["PAYMENT","FEE","REFUND","RESERVE","ADJUSTMENT"] | None=None
    amount_minor: str | None=Field(default=None,max_length=20)


class SearchEvidence(Page):
    query: str=Field(min_length=1,max_length=128)
    kind: Literal["NOTE","PROVIDER_MAP"] | None=None
    limit: int=Field(default=3,ge=1,le=20)


class GetSource(Args):
    stable_key: str=Field(min_length=1,max_length=2058)


class Simulate(Args):
    event_key: str=Field(min_length=1,max_length=2058)


SCHEMAS={"get_case_summary":Empty,"list_payout_events":Page,"search_related_events":SearchEvents,
         "search_operational_evidence":SearchEvidence,"get_source_evidence":GetSource,
         "simulate_candidate_link":Simulate}


def schemas():
    return [{"name":name,"parameters":schema.model_json_schema()} for name,schema in SCHEMAS.items()]


def matches(query,text):
    return query.casefold() in text.casefold()


class Registry:
    def __init__(self,scope,job_id,arm="FIXTURE",attempt=1,ranking_policy=None):
        if arm not in {"FIXTURE","AGENT_LIVE","RULES","FIXED_LIVE"}:
            raise ValueError("unsupported arm")
        self.scope=scope
        self.manifest=ManifestBuilder(scope,job_id,arm,attempt)
        self.trace=[]
        self.secret=secrets.token_bytes(32)
        self.ranking_policy=ranking_policy if ranking_policy is not None else configured_policy()

    def _cursor(self,query_digest,after):
        body=json.dumps([self.scope.scope_digest,query_digest,after],separators=(",",":")).encode()
        return base64.urlsafe_b64encode(hmac.new(self.secret,body,hashlib.sha256).digest()+body).decode().rstrip("=")

    def _after(self,token,query_digest):
        if token is None:
            return None
        try:
            raw=base64.b64decode(token+"="*(-len(token)%4),altchars=b"-_",validate=True)
            sig,body=raw[:32],raw[32:]
            if not hmac.compare_digest(sig,hmac.new(self.secret,body,hashlib.sha256).digest()):
                raise ValueError
            scope,query,after=json.loads(body)
            if scope!=self.scope.scope_digest or query!=query_digest or not isinstance(after,str):
                raise ValueError
            return after
        except (ValueError,TypeError,UnicodeError):
            raise ToolError("INVALID_CURSOR") from None

    def _page(self,name,args,records):
        query_digest=canonical_digest({"tool":name,"args":args.model_dump(exclude={"cursor"})})
        after=self._after(args.cursor,query_digest)
        ordered=sorted(records,key=lambda r:r.stable_key)
        if after is not None:
            if not any(r.stable_key==after for r in ordered):
                raise ToolError("INVALID_CURSOR")
            ordered=[r for r in ordered if r.stable_key>after]
        selected=ordered[:PAGE_SIZE]
        more=len(ordered)>PAGE_SIZE
        return {"records":[r.wire() for r in selected],"truncated":more,
                "next_cursor":self._cursor(query_digest,selected[-1].stable_key) if more else None,
                "remaining_count":max(0,len(ordered)-len(selected))},selected

    def _execute(self,name,args):
        records=self.scope.records
        if name=="get_case_summary":
            # Summary only reveals calculated keys, not full payload records.
            return {"case_key":self.scope.case_key,"observation":self.scope.observation.payload(),
                    "coverage":dict(self.scope.coverage),"scope_digest":self.scope.scope_digest},[]
        if name=="list_payout_events":
            return self._page(name,args,[records[k] for k in self.scope.linked_events])
        if name=="search_related_events":
            if args.reference is None and args.event_type is None and args.amount_minor is None:
                raise ToolError("FILTER_REQUIRED")
            amount=parse_minor(args.amount_minor) if args.amount_minor is not None else None
            rows=[r for r in records.values() if r.source_type=="EVENTS"
                  and r.stable_key not in self.scope.assigned_events
                  and (args.event_type is None or r.payload["event_type"]==args.event_type)
                  and (amount is None or parse_minor(r.payload["signed_amount_minor"])==amount)
                  and (args.reference is None or any(matches(args.reference,r.payload[k])
                       for k in ("event_id","source_reference","settlement_batch_id")))]
            return self._page(name,args,rows)
        if name=="search_operational_evidence":
            if not args.query.strip():
                raise ToolError("FILTER_REQUIRED")
            rows=[r for r in records.values() if r.source_type=="EVIDENCE"
                  and (args.kind is None or r.payload["kind"]==args.kind)
                  and any(matches(args.query,str(r.payload[k] or "")) for k in
                          ("record_id","lookup_key","source_reference","text","event_ref","payout_ref"))]
            if args.kind=="NOTE" and self.manifest.arm!="RULES":
                ranked,rank_info,meta,order_digest=rank_notes(self.scope,args.query,rows,self.ranking_policy)
                query_digest=canonical_digest({"tool":name,"args":args.model_dump(exclude={"cursor"}),
                                               "ordering":order_digest})
                after=self._after(args.cursor,query_digest)
                offset=0
                if after is not None:
                    keys=[r.stable_key for r in ranked]
                    if after not in keys:
                        raise ToolError("INVALID_CURSOR")
                    offset=keys.index(after)+1
                selected=ranked[offset:offset+args.limit]
                more=offset+len(selected)<len(ranked)
                return {"records":[r.wire() for r in selected],"ranking":meta,
                    "ranks":rank_info[offset:offset+args.limit],
                    "truncated":more or meta["excluded_count"]>0,
                    "next_cursor":self._cursor(query_digest,selected[-1].stable_key) if more else None,
                    "remaining_count":len(ranked)-offset-len(selected)+meta["excluded_count"]},selected
            return self._page(name,args,rows)
        if name=="get_source_evidence":
            row=records.get(args.stable_key)
            if row is None:
                raise ToolError("NOT_FOUND")
            return {"record":row.wire()},[row]
        if name=="simulate_candidate_link":
            result=candidate_preview(self.scope,args.event_key)
            # Preview deliberately does not deliver undisclosed full facts.
            return result,[]
        raise ToolError("UNKNOWN_TOOL")

    def call(self,name,arguments,call_id=None):
        started=perf_counter()
        if self.manifest.budget_consumed>=MAX_CALLS and self.manifest.arm!="RULES":
            raise ToolError("CALL_BUDGET_EXHAUSTED")
        self.manifest.budget_consumed+=1
        sequence=self.manifest.budget_consumed
        cid=call_id or f"call-{sequence}"
        if not isinstance(cid,str) or not cid or len(cid)>128:
            raise ToolError("INVALID_CALL_ID")
        if any(row["call_id"]==cid for row in self.trace):
            raise ToolError("DUPLICATE_CALL_ID")
        request_digest=None
        known_tool=isinstance(name,str) and name in SCHEMAS
        try:
            if not known_tool:
                raise ToolError("UNKNOWN_TOOL")
            if not isinstance(arguments,dict) or len(json.dumps(arguments,ensure_ascii=True,allow_nan=False))>8192:
                raise ToolError("INVALID_ARGUMENTS")
            args=SCHEMAS[name].model_validate(arguments)
            request_digest=canonical_digest({"tool":name,"args":args.model_dump()})
            result,delivered=self._execute(name,args)
            self.manifest.delivered(delivered,cid)
            self.trace.append({"call_id":cid,"tool":name,"request_digest":request_digest,
                "result_digest":canonical_digest(result),"evidence_keys":[r.stable_key for r in delivered],
                "status":"OK","elapsed_ms":round((perf_counter()-started)*1000),
                **({"ranking":result["ranking"],"ranks":result["ranks"]} if "ranking" in result else {})})
            return result
        except (ValidationError,ValueError,TypeError,KeyError) as exc:
            code=str(exc) if isinstance(exc,ToolError) else "INVALID_ARGUMENTS_OR_SCOPE"
            self.trace.append({"call_id":cid,"tool":name if known_tool else "UNKNOWN",
                "request_digest":request_digest,"result_digest":None,"evidence_keys":[],
                "status":code,"elapsed_ms":round((perf_counter()-started)*1000)})
            raise ToolError(code) from None

    def exhaustive_rules_read(self):
        """Unrestricted deterministic baseline, no artificial call cap."""
        if self.manifest.arm!="RULES":
            raise ToolError("WRONG_ARM")
        records=[self.scope.records[k] for k in sorted(self.scope.records)]
        self.manifest.delivered(records,"rules-exhaustive")
        return [r.wire() for r in records]

    def fixed_context(self, max_records: int = PAGE_SIZE, max_chars: int | None = None) -> dict[str, Any]:
        """Deterministic tiered context packing; never counts undelivered facts."""
        if self.manifest.arm != "FIXED_LIVE":
            raise ToolError("WRONG_ARM")
        if max_records < 0:
            raise ToolError("INVALID_ARGUMENTS")
        entity_id = self.scope.case_key.split(":", 1)[1]
        payout_rec = self.scope.records.get(self.scope.case_key)
        batch_id = (
            payout_rec.payload.get("settlement_batch_id")
            if payout_rec is not None and payout_rec.source_type == "PAYOUTS"
            else None
        )
        refs: set[str] = {self.scope.case_key, entity_id}
        if isinstance(batch_id, str) and batch_id:
            refs.add(batch_id)
        for key in self.scope.linked_events:
            ev = self.scope.records.get(key)
            if ev is not None:
                for field in ("event_id", "source_reference"):
                    val = ev.payload.get(field)
                    if isinstance(val, str) and val:
                        refs.add(val)
        for rec in self.scope.records.values():
            if rec.source_type == "BANK":
                bref = rec.payload.get("bank_reference")
                if isinstance(bref, str) and bref:
                    refs.add(bref)
                desc = rec.payload.get("description")
                if isinstance(desc, str) and desc:
                    for tok in re.findall(r"[A-Za-z0-9_-]{3,}", desc):
                        refs.add(tok)
        cf_refs = [r.casefold() for r in sorted(refs) if len(r) >= 3]

        note_rows = [r for r in self.scope.records.values() if r.payload.get("kind") == "NOTE"]
        note_scores: dict[str, float] = {}
        ranking_meta: dict[str, Any] | None = None
        if note_rows:
            query_text = " ".join(sorted(refs)) or entity_id
            _, rank_info, ranking_meta, _ = rank_notes(self.scope, query_text, note_rows, self.ranking_policy)
            for info in rank_info:
                if info["score"] is not None:
                    note_scores[info["stable_key"]] = float(info["score"])

        def _tier(rec: Any) -> int:
            if (
                rec.stable_key == self.scope.case_key
                or rec.source_type in {"PAYOUTS", "BANK"}
                or rec.stable_key in self.scope.linked_events
            ):
                return 0
            p = rec.payload
            if p.get("payout_ref") == entity_id or (batch_id is not None and p.get("settlement_batch_id") == batch_id):
                return 1
            haystack = " ".join(
                str(p.get(k) or "")
                for k in ("record_id", "lookup_key", "source_reference", "payout_ref", "event_ref", "text", "event_id")
            ).casefold()
            if any(ref in haystack for ref in cf_refs):
                return 1
            return 2

        ordered = sorted(
            self.scope.records.values(),
            key=lambda r: (
                _tier(r),
                -(note_scores[r.stable_key] if r.payload.get("kind") == "NOTE" and r.stable_key in note_scores else 0.0),
                r.stable_key,
            ),
        )
        selected = []
        used_chars = 0
        for rec in ordered:
            if len(selected) >= max_records:
                break
            tier = _tier(rec)
            wire = rec.wire()
            rec_chars = len(json.dumps(wire, ensure_ascii=False, separators=(",", ":")))
            if max_chars is not None and tier > 0 and used_chars + rec_chars > max_chars:
                continue
            selected.append(rec)
            used_chars += rec_chars
        selected_keys = {r.stable_key for r in selected}
        excluded_keys = [r.stable_key for r in ordered if r.stable_key not in selected_keys]
        self.manifest.delivered(selected, "fixed-context")
        return {
            "records": [r.wire() for r in selected],
            "truncated": bool(excluded_keys),
            "excluded_keys": excluded_keys,
            "excluded_count": len(excluded_keys),
            "ranking": ranking_meta,
        }
