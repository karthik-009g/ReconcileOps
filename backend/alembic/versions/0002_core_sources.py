"""Core financial source, identity, coverage, revision and link constraints.

Revision ID: 0002_core_sources
Revises: 0001_bootstrap
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision = "0002_core_sources"
down_revision = "0001_bootstrap"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "merchants",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("current_revision_id", sa.Uuid(), nullable=True),
        sa.Column("current_run_id", sa.Uuid(), nullable=True),
        sa.Column("latest_current_as_of", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("code", name="uq_merchants_code"),
        sa.CheckConstraint("length(code) > 0", name="ck_merchants_code"),
    )
    op.create_table(
        "users",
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
    op.create_table(
        "import_batches",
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
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_import_batches_merchant"),
        sa.ForeignKeyConstraint(["merchant_id","actor_id"], ["users.merchant_id","users.id"], name="fk_import_batches_actor_id_scope"),
        sa.UniqueConstraint("merchant_id", "source_type", "content_sha256", name="uq_import_batches_identity"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_import_batches_scope_id"),
        sa.CheckConstraint("source_type IN ('PAYOUTS','EVENTS','BANK','EVIDENCE','COVERAGE')", name="ck_import_batches_source_type"),
        sa.CheckConstraint("status IN ('RECEIVED','SUCCEEDED','FAILED')", name="ck_import_batches_status"),
        sa.CheckConstraint("row_count >= 0", name="ck_import_batches_row_count"),
        sa.CheckConstraint("length(content_sha256) = 64 AND content_sha256 ~ '^[0-9a-f]{64}$'", name="ck_content_sha256_sha256"),
    )
    op.create_table(
        "raw_import_rows",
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
    op.create_table(
        "processor_payouts",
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
    op.create_table(
        "processor_events",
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
    op.create_table(
        "bank_entries",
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
    op.create_table(
        "operational_evidence",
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
    op.create_table(
        "coverage_manifests",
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
    op.create_table(
        "dataset_revisions",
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
    op.create_table(
        "event_payout_links",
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
    op.create_table(
        "fixture_ownership",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_tag", sa.Text(), nullable=False),
        sa.Column("database_name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_fixture_ownership_singleton"),
        sa.CheckConstraint("owner_tag = 'reconcileops-synthetic-v2'", name="ck_fixture_ownership_tag"),
        sa.CheckConstraint("database_name IN ('reconcileops_demo','reconcileops_test')", name="ck_fixture_ownership_database"),
    )
    op.create_foreign_key(
        "fk_merchants_current_revision_scope", "merchants", "dataset_revisions",
        ["id", "current_revision_id"], ["merchant_id", "id"],
    )
    op.execute("""
        CREATE FUNCTION reject_immutable_source_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'immutable source row: %', TG_TABLE_NAME
                USING ERRCODE = '23514';
        END;
        $$;
    """)
    for table in ["processor_payouts","processor_events","bank_entries","operational_evidence","coverage_manifests","dataset_revisions","event_payout_links"]:
        op.execute(f"CREATE TRIGGER immutable_source BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION reject_immutable_source_mutation()")
    op.execute("""
        CREATE FUNCTION guard_raw_row_finalized() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE batch_status text;
        BEGIN
            IF TG_OP = 'INSERT' THEN
                SELECT status INTO batch_status FROM import_batches WHERE id = NEW.batch_id FOR SHARE;
            ELSE
                SELECT status INTO batch_status FROM import_batches WHERE id = OLD.batch_id FOR SHARE;
            END IF;
            IF batch_status IS DISTINCT FROM 'RECEIVED' THEN
                RAISE EXCEPTION 'finalized or missing import batch' USING ERRCODE = '23514';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            IF TG_OP = 'UPDATE' AND (NEW.batch_id <> OLD.batch_id OR NEW.merchant_id <> OLD.merchant_id) THEN
                RAISE EXCEPTION 'raw import scope immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE FUNCTION reject_finalized_batch_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status <> 'RECEIVED' THEN
                RAISE EXCEPTION 'finalized batch immutable' USING ERRCODE = '23514';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("CREATE TRIGGER guard_finalized_batch BEFORE UPDATE OR DELETE ON import_batches "
               "FOR EACH ROW EXECUTE FUNCTION reject_finalized_batch_mutation()")
    op.execute("CREATE TRIGGER guard_finalized_raw BEFORE INSERT OR UPDATE OR DELETE "
               "ON raw_import_rows FOR EACH ROW EXECUTE FUNCTION guard_raw_row_finalized()")


def downgrade() -> None:
    op.drop_constraint("fk_merchants_current_revision_scope", "merchants", type_="foreignkey")
    op.drop_table("fixture_ownership")
    op.drop_table("event_payout_links")
    op.drop_table("dataset_revisions")
    op.drop_table("coverage_manifests")
    op.drop_table("operational_evidence")
    op.drop_table("bank_entries")
    op.drop_table("processor_events")
    op.drop_table("processor_payouts")
    op.drop_table("raw_import_rows")
    op.drop_table("import_batches")
    op.drop_table("users")
    op.drop_table("merchants")
    op.execute("DROP FUNCTION reject_finalized_batch_mutation()")
    op.execute("DROP FUNCTION guard_raw_row_finalized()")
    op.execute("DROP FUNCTION reject_immutable_source_mutation()")
