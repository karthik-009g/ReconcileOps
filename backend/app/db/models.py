"""Core PostgreSQL schema; later workflow tables are intentionally not present."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from app.db.session import Base

merchants = sa.Table(
    "merchants", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("code", sa.Text(), nullable=False),
    sa.Column("current_revision_id", sa.Uuid(), nullable=True),
    sa.Column("current_run_id", sa.Uuid(), nullable=True),
    sa.Column("latest_current_as_of", sa.DateTime(timezone=True), nullable=True),
    sa.UniqueConstraint("code", name="uq_merchants_code"),
    sa.CheckConstraint("length(code) > 0", name="ck_merchants_code"),
)

users = sa.Table(
    "users", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("email", sa.Text(), nullable=False),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("password_hash", sa.Text(), nullable=False),
    sa.Column("role", sa.Text(), nullable=False),
    sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    sa.Column("auth_version", sa.Integer(), nullable=False, server_default=sa.text('1')),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_users_merchant"),
    sa.UniqueConstraint("email", name="uq_users_email"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_users_scope_id"),
    sa.CheckConstraint("role IN ('ANALYST','REVIEWER')", name="ck_users_role"),
    sa.CheckConstraint("auth_version > 0", name="ck_users_auth_version"),
)

import_batches = sa.Table(
    "import_batches", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("source_type", sa.Text(), nullable=False),
    sa.Column("filename", sa.Text(), nullable=False),
    sa.Column("content_sha256", sa.Text(), nullable=False),
    sa.Column("row_count", sa.Integer(), nullable=False),
    sa.Column("status", sa.Text(), nullable=False),
    sa.Column("actor_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("error_json", pg.JSONB(), nullable=True),
    sa.Column("raw_content", sa.LargeBinary(), nullable=True),
    sa.Column("published_revision_id", sa.Uuid(), nullable=True),
    sa.CheckConstraint("raw_content IS NULL OR octet_length(raw_content) <= 5242880", name="ck_batch_raw_size"),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_import_batches_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","actor_id"], ["users.merchant_id","users.id"], name="fk_import_batches_actor_id_scope"),
    sa.UniqueConstraint("merchant_id", "source_type", "content_sha256", name="uq_import_batches_identity"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_import_batches_scope_id"),
    sa.CheckConstraint("source_type IN ('PAYOUTS','EVENTS','BANK','EVIDENCE','COVERAGE')", name="ck_import_batches_source_type"),
    sa.CheckConstraint("status IN ('RECEIVED','SUCCEEDED','FAILED')", name="ck_import_batches_status"),
    sa.CheckConstraint("row_count >= 0", name="ck_import_batches_row_count"),
    sa.CheckConstraint("length(content_sha256) = 64 AND content_sha256 ~ '^[0-9a-f]{64}$'", name="ck_content_sha256_sha256"),
)

raw_import_rows = sa.Table(
    "raw_import_rows", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("batch_id", sa.Uuid(), nullable=False),
    sa.Column("row_number", sa.Integer(), nullable=False),
    sa.Column("payload_json", pg.JSONB(), nullable=False),
    sa.Column("payload_sha256", sa.Text(), nullable=False),
    sa.Column("validation_status", sa.Text(), nullable=False),
    sa.Column("error_json", pg.JSONB(), nullable=True),
    sa.ForeignKeyConstraint(["merchant_id","batch_id"], ["import_batches.merchant_id","import_batches.id"], name="fk_raw_import_rows_batch_id_scope"),
    sa.UniqueConstraint("batch_id", "row_number", name="uq_raw_import_rows_batch_row"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_raw_import_rows_scope_id"),
    sa.CheckConstraint("row_number > 0", name="ck_raw_import_rows_number"),
    sa.CheckConstraint("validation_status IN ('VALID','INVALID')", name="ck_raw_import_rows_validation"),
    sa.CheckConstraint("length(payload_sha256) = 64 AND payload_sha256 ~ '^[0-9a-f]{64}$'", name="ck_payload_sha256_sha256"),
)

processor_payouts = sa.Table(
    "processor_payouts", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("provider_payout_id", sa.Text(), nullable=False),
    sa.Column("settlement_batch_id", sa.Text(), nullable=False),
    sa.Column("currency", sa.Text(), nullable=False),
    sa.Column("declared_amount_minor", sa.BigInteger(), nullable=False),
    sa.Column("status", sa.Text(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expected_arrival_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("raw_row_id", sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_processor_payouts_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","raw_row_id"], ["raw_import_rows.merchant_id","raw_import_rows.id"], name="fk_processor_payouts_raw_row_id_scope"),
    sa.UniqueConstraint("merchant_id", "provider_payout_id", name="uq_payouts_business_id"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_payouts_scope_id"),
    sa.CheckConstraint("currency = 'INR'", name="ck_payouts_currency"),
    sa.CheckConstraint("status = 'FINALIZED'", name="ck_payouts_status"),
    sa.CheckConstraint("declared_amount_minor > 0", name="ck_payouts_amount"),
    sa.CheckConstraint("cutoff_at <= created_at AND created_at <= expected_arrival_at", name="ck_payouts_time_order"),
    sa.CheckConstraint("length(provider_payout_id)>0 AND length(settlement_batch_id)>0", name="ck_payouts_identifiers"),
)

processor_events = sa.Table(
    "processor_events", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("provider_event_id", sa.Text(), nullable=False),
    sa.Column("settlement_batch_id", sa.Text(), nullable=False),
    sa.Column("source_payout_ref", sa.Text(), nullable=True),
    sa.Column("event_type", sa.Text(), nullable=False),
    sa.Column("signed_amount_minor", sa.BigInteger(), nullable=False),
    sa.Column("currency", sa.Text(), nullable=False),
    sa.Column("status", sa.Text(), nullable=False),
    sa.Column("booked_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("source_reference", sa.Text(), nullable=False),
    sa.Column("raw_row_id", sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_processor_events_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","raw_row_id"], ["raw_import_rows.merchant_id","raw_import_rows.id"], name="fk_processor_events_raw_row_id_scope"),
    sa.UniqueConstraint("merchant_id", "provider_event_id", name="uq_events_business_id"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_events_scope_id"),
    sa.CheckConstraint("currency = 'INR'", name="ck_events_currency"),
    sa.CheckConstraint("status = 'FINALIZED'", name="ck_events_status"),
    sa.CheckConstraint("(event_type = 'PAYMENT' AND signed_amount_minor > 0) OR (event_type IN ('FEE','REFUND','RESERVE') AND signed_amount_minor < 0) OR (event_type = 'ADJUSTMENT' AND signed_amount_minor <> 0)", name="ck_events_type_sign"),
    sa.CheckConstraint("length(provider_event_id)>0 AND length(settlement_batch_id)>0 AND length(source_reference)>0 AND (source_payout_ref IS NULL OR length(source_payout_ref)>0)", name="ck_events_identifiers"),
)

bank_entries = sa.Table(
    "bank_entries", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("bank_entry_id", sa.Text(), nullable=False),
    sa.Column("bank_reference", sa.Text(), nullable=False),
    sa.Column("currency", sa.Text(), nullable=False),
    sa.Column("signed_amount_minor", sa.BigInteger(), nullable=False),
    sa.Column("value_date", sa.Date(), nullable=False),
    sa.Column("description", sa.Text(), nullable=False),
    sa.Column("raw_row_id", sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_bank_entries_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","raw_row_id"], ["raw_import_rows.merchant_id","raw_import_rows.id"], name="fk_bank_entries_raw_row_id_scope"),
    sa.UniqueConstraint("merchant_id", "bank_entry_id", name="uq_bank_business_id"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_bank_scope_id"),
    sa.CheckConstraint("currency = 'INR'", name="ck_bank_currency"),
    sa.CheckConstraint("signed_amount_minor <> 0", name="ck_bank_amount"),
    sa.CheckConstraint("length(bank_entry_id)>0 AND length(bank_reference)>0", name="ck_bank_identifiers"),
)

operational_evidence = sa.Table(
    "operational_evidence", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("record_id", sa.Text(), nullable=False),
    sa.Column("kind", sa.Text(), nullable=False),
    sa.Column("lookup_key", sa.Text(), nullable=False),
    sa.Column("event_ref", sa.Text(), nullable=True),
    sa.Column("payout_ref", sa.Text(), nullable=True),
    sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("source_reference", sa.Text(), nullable=False),
    sa.Column("text", sa.Text(), nullable=False),
    sa.Column("raw_row_id", sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_operational_evidence_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","raw_row_id"], ["raw_import_rows.merchant_id","raw_import_rows.id"], name="fk_operational_evidence_raw_row_id_scope"),
    sa.UniqueConstraint("merchant_id", "record_id", name="uq_evidence_business_id"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_evidence_scope_id"),
    sa.CheckConstraint("(kind = 'NOTE' AND event_ref IS NULL AND payout_ref IS NULL) OR (kind = 'PROVIDER_MAP' AND event_ref IS NOT NULL AND payout_ref IS NOT NULL AND length(event_ref)>0 AND length(payout_ref)>0)", name="ck_evidence_kind"),
    sa.CheckConstraint("length(record_id)>0 AND length(lookup_key)>0 AND length(source_reference)>0", name="ck_evidence_identifiers"),
)

coverage_manifests = sa.Table(
    "coverage_manifests", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("coverage_id", sa.Text(), nullable=False),
    sa.Column("supersedes_id", sa.Uuid(), nullable=True),
    sa.Column("scope_json", pg.JSONB(), nullable=False),
    sa.Column("sources_json", pg.JSONB(), nullable=False),
    sa.Column("payload_sha256", sa.Text(), nullable=False),
    sa.Column("batch_id", sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_coverage_manifests_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","batch_id"], ["import_batches.merchant_id","import_batches.id"], name="fk_coverage_manifests_batch_id_scope"),
    sa.UniqueConstraint("merchant_id", "coverage_id", name="uq_coverage_business_id"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_coverage_scope_id"),
    sa.UniqueConstraint("supersedes_id", name="uq_coverage_parent"),
    sa.ForeignKeyConstraint(["merchant_id","supersedes_id"], ["coverage_manifests.merchant_id","coverage_manifests.id"], name="fk_coverage_manifests_supersedes_id_scope"),
    sa.CheckConstraint("supersedes_id IS NULL OR supersedes_id <> id", name="ck_coverage_nonself"),
    sa.CheckConstraint("length(payload_sha256) = 64 AND payload_sha256 ~ '^[0-9a-f]{64}$'", name="ck_payload_sha256_sha256"),
)

dataset_revisions = sa.Table(
    "dataset_revisions", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("revision_no", sa.Integer(), nullable=False),
    sa.Column("parent_id", sa.Uuid(), nullable=True),
    sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("manifest_json", pg.JSONB(), nullable=False),
    sa.Column("manifest_sha256", sa.Text(), nullable=False),
    sa.Column("schema_version", sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_dataset_revisions_merchant"),
    sa.UniqueConstraint("merchant_id", "revision_no", name="uq_revisions_number"),
    sa.UniqueConstraint("merchant_id", "id", name="uq_revisions_scope_id"),
    sa.ForeignKeyConstraint(["merchant_id","parent_id"], ["dataset_revisions.merchant_id","dataset_revisions.id"], name="fk_dataset_revisions_parent_id_scope"),
    sa.CheckConstraint("(revision_no = 1 AND parent_id IS NULL) OR (revision_no > 1 AND parent_id IS NOT NULL AND parent_id <> id)", name="ck_revisions_parent"),
    sa.CheckConstraint("schema_version > 0", name="ck_revisions_schema"),
    sa.CheckConstraint("length(manifest_sha256) = 64 AND manifest_sha256 ~ '^[0-9a-f]{64}$'", name="ck_manifest_sha256_sha256"),
)

event_payout_links = sa.Table(
    "event_payout_links", Base.metadata,
    sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
    sa.Column("merchant_id", sa.Uuid(), nullable=False),
    sa.Column("event_id", sa.Uuid(), nullable=False),
    sa.Column("payout_id", sa.Uuid(), nullable=False),
    sa.Column("basis", sa.Text(), nullable=False),
    sa.Column("proposal_id", sa.Uuid(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_event_payout_links_merchant"),
    sa.ForeignKeyConstraint(["merchant_id","event_id"], ["processor_events.merchant_id","processor_events.id"], name="fk_event_payout_links_event_id_scope"),
    sa.ForeignKeyConstraint(["merchant_id","payout_id"], ["processor_payouts.merchant_id","processor_payouts.id"], name="fk_event_payout_links_payout_id_scope"),
    sa.UniqueConstraint("event_id", name="uq_event_links_event"),
    sa.CheckConstraint("basis = 'SOURCE' AND proposal_id IS NULL", name="ck_event_links_source_only"),
)

fixture_ownership = sa.Table(
    "fixture_ownership", Base.metadata,
    sa.Column("id", sa.Integer(), primary_key=True),
    sa.Column("owner_tag", sa.Text(), nullable=False),
    sa.Column("database_name", sa.Text(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("id = 1", name="ck_fixture_ownership_singleton"),
    sa.CheckConstraint("owner_tag = 'reconcileops-synthetic-v2'", name="ck_fixture_ownership_tag"),
    sa.CheckConstraint("database_name IN ('reconcileops_demo','reconcileops_test')", name="ck_fixture_ownership_database"),
)

# Deferrable construction ordering, not a deferred integrity check.
merchants.append_constraint(sa.ForeignKeyConstraint(
    ["id", "current_revision_id"], ["dataset_revisions.merchant_id", "dataset_revisions.id"],
    name="fk_merchants_current_revision_scope", use_alter=True,
))

import_batches.append_constraint(sa.ForeignKeyConstraint(
    ["merchant_id", "published_revision_id"], ["dataset_revisions.merchant_id", "dataset_revisions.id"],
    name="fk_batches_published_revision_scope", use_alter=True,
))

class Merchant(Base):
    __table__ = merchants

class User(Base):
    __table__ = users

class ImportBatch(Base):
    __table__ = import_batches

class RawImportRow(Base):
    __table__ = raw_import_rows

class ProcessorPayout(Base):
    __table__ = processor_payouts

class ProcessorEvent(Base):
    __table__ = processor_events

class BankEntry(Base):
    __table__ = bank_entries

class OperationalEvidence(Base):
    __table__ = operational_evidence

class CoverageManifest(Base):
    __table__ = coverage_manifests

class DatasetRevision(Base):
    __table__ = dataset_revisions

class EventPayoutLink(Base):
    __table__ = event_payout_links

class FixtureOwnership(Base):
    __table__ = fixture_ownership

