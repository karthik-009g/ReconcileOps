"""Persist complete reconciliation runs and immutable observation history."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision = "0004_reconciliation"
down_revision = "0003_import_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("initiated_by", sa.Uuid(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("rules_version", sa.Text(), nullable=False),
        sa.Column("rules_config_json", pg.JSONB(), nullable=False),
        sa.Column("rules_digest", sa.Text(), nullable=False),
        sa.Column("input_digest", sa.Text(), nullable=False),
        sa.Column("output_digest", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_reconciliation_runs_merchant"),
        sa.ForeignKeyConstraint(["merchant_id","revision_id"], ["dataset_revisions.merchant_id","dataset_revisions.id"], name="fk_reconciliation_runs_revision_id_scope"),
        sa.ForeignKeyConstraint(["merchant_id","initiated_by"], ["users.merchant_id","users.id"], name="fk_reconciliation_runs_initiated_by_scope"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_runs_scope_id"),
        sa.CheckConstraint("mode IN ('CURRENT','REPLAY')", name="ck_runs_mode"),
        sa.CheckConstraint("ended_at >= started_at", name="ck_runs_time"),
        sa.CheckConstraint("rules_digest ~ '^[0-9a-f]{64}$'", name="ck_rules_digest_sha256"),
        sa.CheckConstraint("input_digest ~ '^[0-9a-f]{64}$'", name="ck_input_digest_sha256"),
        sa.CheckConstraint("output_digest ~ '^[0-9a-f]{64}$'", name="ck_output_digest_sha256"),
    )
    op.create_table(
        "reconciliation_observations",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("stable_entity_key", sa.Text(), nullable=False),
        sa.Column("payout_id", sa.Uuid(), nullable=True),
        sa.Column("bank_entry_id", sa.Uuid(), nullable=True),
        sa.Column("classification", sa.Text(), nullable=False),
        sa.Column("expected_minor", sa.BigInteger(), nullable=True),
        sa.Column("declared_minor", sa.BigInteger(), nullable=True),
        sa.Column("actual_minor", sa.BigInteger(), nullable=True),
        sa.Column("difference_minor", sa.BigInteger(), nullable=True),
        sa.Column("declared_difference_minor", sa.BigInteger(), nullable=True),
        sa.Column("evidence_json", pg.JSONB(), nullable=False),
        sa.Column("candidate_keys_json", pg.JSONB(), nullable=False),
        sa.Column("relevant_hash", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","run_id"], ["reconciliation_runs.merchant_id","reconciliation_runs.id"], name="fk_reconciliation_observations_run_id_scope"),
        sa.ForeignKeyConstraint(["merchant_id","payout_id"], ["processor_payouts.merchant_id","processor_payouts.id"], name="fk_reconciliation_observations_payout_id_scope"),
        sa.ForeignKeyConstraint(["merchant_id","bank_entry_id"], ["bank_entries.merchant_id","bank_entries.id"], name="fk_reconciliation_observations_bank_entry_id_scope"),
        sa.UniqueConstraint("run_id", "entity_type", "stable_entity_key", name="uq_observations_run_entity"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_observations_scope_id"),
        sa.UniqueConstraint("merchant_id", "entity_type", "stable_entity_key", "id", name="uq_observations_entity_scope"),
        sa.CheckConstraint("(entity_type='PAYOUT' AND payout_id IS NOT NULL AND bank_entry_id IS NULL AND classification<>'UNMATCHED_BANK_CREDIT') OR (entity_type='BANK' AND bank_entry_id IS NOT NULL AND payout_id IS NULL AND classification='UNMATCHED_BANK_CREDIT')", name="ck_observations_entity"),
        sa.CheckConstraint("classification IN ('DATA_INTEGRITY_ERROR','INCOMPLETE_SOURCE','AMBIGUOUS_MATCH','AMOUNT_MISMATCH','MATCHED','TIMING_DIFFERENCE','PENDING_NOT_DUE','MISSING_BANK_ENTRY','UNMATCHED_BANK_CREDIT')", name="ck_observations_classification"),
        sa.CheckConstraint("classification <> 'MATCHED' OR (expected_minor IS NOT NULL AND declared_minor IS NOT NULL AND actual_minor IS NOT NULL AND difference_minor IS NOT NULL AND declared_difference_minor IS NOT NULL AND expected_minor > 0 AND expected_minor=declared_minor AND expected_minor=actual_minor AND difference_minor=0 AND declared_difference_minor=0)", name="ck_observations_match"),
        sa.CheckConstraint("relevant_hash ~ '^[0-9a-f]{64}$'", name="ck_relevant_hash_sha256"),
    )
    op.create_table(
        "match_allocations",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("payout_id", sa.Uuid(), nullable=False),
        sa.Column("bank_entry_id", sa.Uuid(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("created_run_id", sa.Uuid(), nullable=False),
        sa.Column("invalidated_run_id", sa.Uuid(), nullable=True),
        sa.Column("invalidation_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["merchant_id","payout_id"], ["processor_payouts.merchant_id","processor_payouts.id"], name="fk_match_allocations_payout_id_scope"),
        sa.ForeignKeyConstraint(["merchant_id","bank_entry_id"], ["bank_entries.merchant_id","bank_entries.id"], name="fk_match_allocations_bank_entry_id_scope"),
        sa.ForeignKeyConstraint(["merchant_id","created_run_id"], ["reconciliation_runs.merchant_id","reconciliation_runs.id"], name="fk_match_allocations_created_run_id_scope"),
        sa.ForeignKeyConstraint(["merchant_id","invalidated_run_id"], ["reconciliation_runs.merchant_id","reconciliation_runs.id"], name="fk_match_allocations_invalidated_run_id_scope"),
        sa.CheckConstraint("amount_minor > 0", name="ck_allocations_amount"),
        sa.CheckConstraint("(invalidated_run_id IS NULL AND invalidation_reason IS NULL) OR (invalidated_run_id IS NOT NULL AND invalidation_reason IS NOT NULL AND invalidated_run_id<>created_run_id)", name="ck_allocations_invalidation"),
    )
    op.create_table(
        "exception_cases",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("stable_entity_key", sa.Text(), nullable=False),
        sa.Column("latest_observation_id", sa.Uuid(), nullable=False),
        sa.Column("episode", sa.Integer(), nullable=False),
        sa.Column("workflow_state", sa.Text(), nullable=False),
        sa.Column("evidence_version", sa.Integer(), nullable=False),
        sa.Column("workflow_version", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_exception_cases_merchant"),
        sa.ForeignKeyConstraint(["merchant_id","entity_type","stable_entity_key","latest_observation_id"], ["reconciliation_observations.merchant_id","reconciliation_observations.entity_type","reconciliation_observations.stable_entity_key","reconciliation_observations.id"], name="fk_cases_latest_observation_scope"),
        sa.UniqueConstraint("merchant_id", "entity_type", "stable_entity_key", name="uq_cases_entity"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_cases_scope_id"),
        sa.CheckConstraint("entity_type IN ('PAYOUT','BANK')", name="ck_cases_entity"),
        sa.CheckConstraint("episode > 0 AND evidence_version > 0 AND workflow_version > 0", name="ck_cases_versions"),
        sa.CheckConstraint("workflow_state IN ('OPEN','NEEDS_EVIDENCE','INVESTIGATING','AWAITING_REVIEW','APPROVED','RESOLVED_BY_DATA','RESOLVED_BY_ACTION')", name="ck_cases_workflow"),
    )
    op.create_index("uq_active_allocation_payout","match_allocations",["payout_id"],unique=True,
                    postgresql_where=sa.text("invalidated_run_id IS NULL"))
    op.create_index("uq_active_allocation_bank","match_allocations",["bank_entry_id"],unique=True,
                    postgresql_where=sa.text("invalidated_run_id IS NULL"))
    op.create_foreign_key("fk_merchants_current_run_scope","merchants","reconciliation_runs",
                          ["id","current_run_id"],["merchant_id","id"])
    for table in ("reconciliation_runs","reconciliation_observations"):
        op.execute(f"CREATE TRIGGER immutable_source BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION reject_immutable_source_mutation()")
    op.execute("""
        CREATE FUNCTION guard_allocation_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'allocation history cannot be deleted' USING ERRCODE='23514';
            END IF;
            IF OLD.invalidated_run_id IS NOT NULL OR NEW.invalidated_run_id IS NULL
                OR NEW.id <> OLD.id OR NEW.merchant_id <> OLD.merchant_id
                OR NEW.payout_id <> OLD.payout_id OR NEW.bank_entry_id <> OLD.bank_entry_id
                OR NEW.amount_minor <> OLD.amount_minor OR NEW.created_run_id <> OLD.created_run_id THEN
                RAISE EXCEPTION 'allocation may only be invalidated once' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("CREATE TRIGGER guard_allocation_history BEFORE UPDATE OR DELETE ON match_allocations "
               "FOR EACH ROW EXECUTE FUNCTION guard_allocation_history()")


def downgrade() -> None:
    op.drop_constraint("fk_merchants_current_run_scope","merchants",type_="foreignkey")
    op.drop_table("exception_cases")
    op.drop_table("match_allocations")
    op.drop_table("reconciliation_observations")
    op.drop_table("reconciliation_runs")
    op.execute("DROP FUNCTION guard_allocation_history()")
