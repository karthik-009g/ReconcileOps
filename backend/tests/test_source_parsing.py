"""T08 parser, money, canonical serialization, and fixture parity."""
import csv
import io
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from app.domain.canonical import canonical_bytes, canonical_digest
from app.domain.event_rules import normalized_bank_reference, source_link_violations
from app.domain.money import (
    MAX_MINOR,
    MIN_MINOR,
    MoneyError,
    difference_minor,
    minor_string,
    parse_minor,
    sum_minor,
)
from app.domain.parser import (
    HEADERS,
    MAX_ROWS,
    MAX_UPLOAD,
    SourceValidationError,
    parse_coverage,
    parse_csv,
    parse_date,
    parse_timestamp,
    validate_row,
)

FIXTURE = Path(__file__).resolve().parents[2]/"datasets/fixtures/DEV-WORKED"
NAMES = {"PAYOUTS":"processor_payouts.csv","EVENTS":"processor_events.csv",
         "BANK":"bank_entries.csv","EVIDENCE":"operational_evidence.csv"}


def source(source_type, **changes):
    with (FIXTURE/NAMES[source_type]).open(encoding="utf-8",newline="") as stream:
        row=next(csv.DictReader(stream))
    row.update(changes)
    output=io.StringIO(newline="")
    writer=csv.DictWriter(output,fieldnames=HEADERS[source_type],lineterminator="\n")
    writer.writeheader()
    writer.writerow(row)
    return output.getvalue().encode()


@pytest.mark.parametrize("value,expected", [("0",0),("1",1),("-1",-1),
    (str(MIN_MINOR),MIN_MINOR),(str(MAX_MINOR),MAX_MINOR)])
def test_money_roundtrip(value,expected):
    assert parse_minor(value)==expected
    assert minor_string(expected)==value


@pytest.mark.parametrize("value", ["+1","-0","00","01","-01","1.0"," 1","1 ","1e2",
    "１","١","",str(MAX_MINOR+1),str(MIN_MINOR-1)])
def test_money_rejects(value):
    with pytest.raises(MoneyError):
        parse_minor(value)


def test_exact_intermediate_and_difference():
    assert sum_minor([MAX_MINOR,1,-1])==MAX_MINOR
    assert sum_minor([-1,MAX_MINOR,1])==MAX_MINOR
    with pytest.raises(MoneyError):
        sum_minor([MAX_MINOR,1])
    with pytest.raises(MoneyError):
        difference_minor(MAX_MINOR,MIN_MINOR)
    with pytest.raises(MoneyError):
        minor_string(True)


@pytest.mark.parametrize("kind", NAMES)
def test_frozen_worked_canonical_hash(kind):
    coverage=json.loads((FIXTURE/"coverage.json").read_text())
    raw=(FIXTURE/NAMES[kind]).read_bytes()
    parsed=parse_csv(raw,kind)
    assert parsed.payload_sha256==coverage["sources"][kind]["payload_sha256"]
    assert sorted(row.key[-1] for row in parsed.rows)==coverage["sources"][kind]["expected_ids"]
    for row in parsed.rows:
        assert validate_row(row)


def test_order_independent_source_set():
    raw=(FIXTURE/NAMES["EVENTS"]).read_bytes()
    lines=raw.splitlines(keepends=True)
    reordered=lines[0]+b"".join(reversed(lines[1:]))
    first=parse_csv(raw,"EVENTS")
    second=parse_csv(reordered,"EVENTS")
    assert first.content_sha256!=second.content_sha256
    assert first.payload_sha256==second.payload_sha256


@pytest.mark.parametrize("raw", [b"\xff\xfe", b"\xef\xbb\xbfhello",b"abc\x00def",
    b"event_id,event_id\nx,x\n",b"event_id\n",b"",
    (",".join(HEADERS["EVENTS"])+"\n\"unterminated").encode(),
    (",".join(HEADERS["EVENTS"])+"\n\n").encode(),
    (",".join(HEADERS["EVENTS"])+"\na,b\n").encode()])
def test_bad_csv(raw):
    with pytest.raises(SourceValidationError):
        parse_csv(raw,"EVENTS")


def test_duplicate_identity_and_limits():
    raw=source("EVENTS")
    header,row=raw.splitlines(keepends=True)
    with pytest.raises(SourceValidationError,match="duplicate"):
        parse_csv(header+row+row,"EVENTS")
    with pytest.raises(SourceValidationError,match="limit"):
        parse_csv(b"x"*(MAX_UPLOAD+1),"EVENTS")
    rows=b"".join(row.replace(b"EV-1,",f"EV-{i+100}, ".encode().rstrip()+b"") for i in range(MAX_ROWS+1))
    with pytest.raises(SourceValidationError,match="row count"):
        parse_csv(header+rows,"EVENTS")


@pytest.mark.parametrize("override", [
    {"event_type":"PAYMENT","signed_amount_minor":"-1"},{"event_type":"FEE","signed_amount_minor":"1"},
    {"event_type":"REFUND","signed_amount_minor":"1"},{"event_type":"RESERVE","signed_amount_minor":"1"},
    {"event_type":"ADJUSTMENT","signed_amount_minor":"0"},{"event_type":"UNKNOWN"},
    {"currency":"USD"},{"status":"PENDING"},{"source_reference":""},
    {"event_id":"\t"},{"booked_at":"2026-11-20T08:00:00"},{"signed_amount_minor":"-0"}])
def test_invalid_events(override):
    with pytest.raises(SourceValidationError):
        parse_csv(source("EVENTS",**override),"EVENTS")


def test_conflict_syntax_preserves_changed_status_before_semantics():
    original=parse_csv(source("EVENTS"),"EVENTS").rows[0]
    changed=parse_csv(source("EVENTS",status="PENDING"),"EVENTS",semantic=False).rows[0]
    assert changed.key==original.key and changed.payload_sha256!=original.payload_sha256
    with pytest.raises(SourceValidationError):
        validate_row(changed)


def test_payout_bank_and_evidence_semantics():
    for kind,change in [("PAYOUTS",{"declared_amount_minor":"0"}),
                        ("PAYOUTS",{"cutoff_at":"2026-11-25T00:00:00Z"}),
                        ("BANK",{"signed_amount_minor":"0"}),("BANK",{"bank_reference":"é"}),
                        ("EVIDENCE",{"event_ref":""}),("EVIDENCE",{"kind":"NOTE"}),
                        ("EVIDENCE",{"text":"a"*1025})]:
        with pytest.raises(SourceValidationError):
            parse_csv(source(kind,**change),kind)
    debit=validate_row(parse_csv(source("BANK",signed_amount_minor="-50"),"BANK").rows[0])
    assert debit.signed_amount_minor==-50


@pytest.mark.parametrize("value",["2026-02-30","20261120","2026-1-01","2026-11-20T00:00:00"])
def test_dates(value):
    with pytest.raises(ValueError):
        parse_date(value)


@pytest.mark.parametrize("value",["2026-11-20 01:00:00Z","2026-11-20T01:00:00",
    "2026-11-20T01:00:00+01:99","2026-11-20T01:00:00.1234567Z","2026-02-30T00:00:00Z"])
def test_timestamps(value):
    with pytest.raises(ValueError):
        parse_timestamp(value)


def test_canonical_nfc_utc_types_and_order():
    a={"name":"e\u0301","at":parse_timestamp("2026-11-20T05:30:00+05:30"),
       "date":date(2026,11,20),"ordered":[3,2,1],"amount":"-50","null":None}
    b=dict(reversed(list(a.items())))
    b["name"]="é"
    b["at"]=datetime(2026,11,20,tzinfo=UTC)
    assert canonical_bytes(a)==canonical_bytes(b)
    assert b"2026-11-20T00:00:00.000000Z" in canonical_bytes(a)
    assert canonical_digest(a)!=canonical_digest(a|{"ordered":[1,2,3]})
    for invalid in [{"x":1.1},{"é":1,"e\u0301":2},{"x":datetime(2026,1,1)}]:
        with pytest.raises(ValueError):
            canonical_bytes(invalid)


def test_coverage_contract_and_reordered_ids():
    raw=(FIXTURE/"coverage.json").read_bytes()
    model,raw_hash,digest=parse_coverage(raw)
    data=json.loads(raw)
    for entry in data["sources"].values():
        entry["expected_ids"].reverse()
    _,other,other_digest=parse_coverage(json.dumps(data).encode())
    assert raw_hash!=other and digest==other_digest
    assert model.scope.timezone=="Asia/Kolkata"
    for change in [lambda x:x.update(schema_version=True),
                   lambda x:x["scope"].update(timezone="UTC"),
                   lambda x:x["sources"]["BANK"].update(complete="true"),
                   lambda x:x["sources"]["BANK"].update(expected_ids=["A","A"]),
                   lambda x:x["sources"]["BANK"].update(payload_sha256="bad"),
                   lambda x:x.update(supersedes_id=x["coverage_id"])]:
        d=json.loads(raw)
        change(d)
        with pytest.raises(SourceValidationError):
            parse_coverage(json.dumps(d).encode())
    with pytest.raises(SourceValidationError):
        parse_coverage(b'{"schema_version":1,"schema_version":1}')


def test_same_source_link_predicates():
    payout=validate_row(parse_csv(source("PAYOUTS"),"PAYOUTS").rows[0])
    event=validate_row(parse_csv(source("EVENTS"),"EVENTS").rows[0])
    assert source_link_violations(event,payout)==()
    assert "WRONG_BATCH" in source_link_violations(event.model_copy(update={"settlement_batch_id":"other"}),payout)
    assert "AFTER_CUTOFF" in source_link_violations(event.model_copy(update={"booked_at":datetime(2026,11,21,tzinfo=UTC)}),payout)
    assert "WRONG_MERCHANT" in source_link_violations(event.model_copy(update={"merchant_id":"M-002"}),payout)
    assert "WRONG_EXPLICIT_REFERENCE" in source_link_violations(event.model_copy(update={"payout_id":None}),payout)
    assert normalized_bank_reference(" PO-1001 ")=="po-1001"
    assert normalized_bank_reference("PO-1002")!=normalized_bank_reference("PO-1001")
