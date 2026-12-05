"""Scoped workflow records and deferred approved-link integrity."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision = "0006_controlled_resolution"
down_revision = "0005_case_visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_links_scope_id","event_payout_links",["merchant_id","id"])
    op.create_table(
        "campaign_budgets",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_campaign_budgets_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_campaign_budgets_scope"),
        sa.Column("authorized_by", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("caps_json", pg.JSONB(), nullable=False),
        sa.Column("price_assumptions_json", pg.JSONB(), nullable=False),
        sa.Column("reserved_json", pg.JSONB(), nullable=False),
        sa.Column("observed_json", pg.JSONB(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","authorized_by"], ["users.merchant_id","users.id"], name="fk_campaigns_authorized_by"),
        sa.CheckConstraint("status IN ('ACTIVE','EXHAUSTED','REVOKED','EXPIRED')", name="ck_campaigns_status"),
    )
    op.create_table(
        "investigations",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_investigations_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_investigations_scope"),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("initiator_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("observation_hash", sa.Text(), nullable=False),
        sa.Column("case_evidence_version", sa.Integer(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rules_digest", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("queue_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_claim_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("counters_json", pg.JSONB(), nullable=False),
        sa.Column("limit_json", pg.JSONB(), nullable=False),
        sa.Column("finding_json", pg.JSONB(), nullable=True),
        sa.Column("error_json", pg.JSONB(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("campaign_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["merchant_id","case_id"], ["exception_cases.merchant_id","exception_cases.id"], name="fk_jobs_case_id"),
        sa.ForeignKeyConstraint(["merchant_id","initiator_id"], ["users.merchant_id","users.id"], name="fk_jobs_initiator_id"),
        sa.ForeignKeyConstraint(["merchant_id","revision_id"], ["dataset_revisions.merchant_id","dataset_revisions.id"], name="fk_jobs_revision_id"),
        sa.ForeignKeyConstraint(["merchant_id","campaign_id"], ["campaign_budgets.merchant_id","campaign_budgets.id"], name="fk_jobs_campaign_id"),
        sa.UniqueConstraint("merchant_id", "case_id", "id", name="uq_jobs_case_scope"),
        sa.CheckConstraint("mode IN ('RULES','FIXTURE','FIXED_LIVE','AGENT_LIVE')", name="ck_jobs_mode"),
        sa.CheckConstraint("status IN ('QUEUED','RUNNING','COMPLETED','NEEDS_EVIDENCE','FAILED','EXPIRED','STALE')", name="ck_jobs_status"),
        sa.CheckConstraint("requested_at <= queue_expires_at AND queue_expires_at <= deadline_at AND (lease_until IS NULL OR lease_until <= deadline_at)", name="ck_jobs_times"),
        sa.CheckConstraint("case_evidence_version > 0 AND attempt_no BETWEEN 0 AND 2", name="ck_jobs_versions"),
        sa.CheckConstraint("(status='RUNNING' AND lease_token IS NOT NULL AND lease_until IS NOT NULL AND first_claim_at IS NOT NULL) OR (status<>'RUNNING' AND lease_token IS NULL AND lease_until IS NULL)", name="ck_jobs_lease"),
        sa.CheckConstraint("(status IN ('QUEUED','RUNNING') AND finished_at IS NULL) OR (status NOT IN ('QUEUED','RUNNING') AND finished_at IS NOT NULL)", name="ck_jobs_terminal"),
        sa.CheckConstraint("(mode IN ('RULES','FIXTURE') AND campaign_id IS NULL AND provider IS NULL AND model IS NULL) OR (mode IN ('FIXED_LIVE','AGENT_LIVE') AND campaign_id IS NOT NULL AND provider IS NOT NULL AND model IS NOT NULL AND prompt_version IS NOT NULL)", name="ck_jobs_provider"),
        sa.CheckConstraint("observation_hash ~ '^[0-9a-f]{64}$'", name="ck_jobs_observation_hash"),
        sa.CheckConstraint("rules_digest ~ '^[0-9a-f]{64}$'", name="ck_jobs_rules_digest"),
    )
    op.create_table(
        "investigation_steps",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_investigation_steps_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_investigation_steps_scope"),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("provider_request_id", sa.Text(), nullable=True),
        sa.Column("request_digest", sa.Text(), nullable=False),
        sa.Column("redacted_payload_json", pg.JSONB(), nullable=False),
        sa.Column("result_digest", sa.Text(), nullable=True),
        sa.Column("evidence_keys_json", pg.JSONB(), nullable=False),
        sa.Column("elapsed_ms", sa.Integer(), nullable=False),
        sa.Column("reserved_tokens_json", pg.JSONB(), nullable=False),
        sa.Column("observed_tokens_json", pg.JSONB(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","investigation_id"], ["investigations.merchant_id","investigations.id"], name="fk_steps_investigation_id"),
        sa.UniqueConstraint("investigation_id", "attempt_no", "sequence_no", name="uq_steps_sequence"),
        sa.CheckConstraint("kind IN ('MODEL_REQUEST','TOOL','RESULT','ERROR')", name="ck_steps_kind"),
        sa.CheckConstraint("attempt_no > 0 AND sequence_no > 0 AND elapsed_ms >= 0", name="ck_steps_numbers"),
        sa.CheckConstraint("request_digest ~ '^[0-9a-f]{64}$'", name="ck_steps_request_digest"),
        sa.CheckConstraint("result_digest IS NULL OR result_digest ~ '^[0-9a-f]{64}$'", name="ck_steps_result_digest"),
    )
    op.create_table(
        "resolution_proposals",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_resolution_proposals_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_resolution_proposals_scope"),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("initiator_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("observation_hash", sa.Text(), nullable=False),
        sa.Column("case_evidence_version", sa.Integer(), nullable=False),
        sa.Column("creation_workflow_version", sa.Integer(), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("rules_digest", sa.Text(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("action_args_json", pg.JSONB(), nullable=False),
        sa.Column("claims_json", pg.JSONB(), nullable=False),
        sa.Column("manifest_json", pg.JSONB(), nullable=False),
        sa.Column("simulation_json", pg.JSONB(), nullable=False),
        sa.Column("verifier_json", pg.JSONB(), nullable=False),
        sa.Column("proposal_digest", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","case_id"], ["exception_cases.merchant_id","exception_cases.id"], name="fk_proposals_case_id"),
        sa.ForeignKeyConstraint(["merchant_id","initiator_id"], ["users.merchant_id","users.id"], name="fk_proposals_initiator_id"),
        sa.ForeignKeyConstraint(["merchant_id","revision_id"], ["dataset_revisions.merchant_id","dataset_revisions.id"], name="fk_proposals_revision_id"),
        sa.ForeignKeyConstraint(["merchant_id","case_id","investigation_id"], ["investigations.merchant_id","investigations.case_id","investigations.id"], name="fk_proposals_job_case"),
        sa.UniqueConstraint("investigation_id", name="uq_proposals_investigation"),
        sa.CheckConstraint("state IN ('PROPOSED','APPROVED','REJECTED','APPLIED','STALE')", name="ck_proposals_state"),
        sa.CheckConstraint("case_evidence_version > 0 AND creation_workflow_version > 0", name="ck_proposals_versions"),
        sa.CheckConstraint("jsonb_typeof(action_args_json)='object' AND action_args_json ?& ARRAY['action_type','event_key','payout_key'] AND action_args_json->>'action_type'='LINK_EXISTING_EVENT' AND jsonb_typeof(action_args_json->'event_key')='string' AND jsonb_typeof(action_args_json->'payout_key')='string' AND action_args_json - ARRAY['action_type','event_key','payout_key'] = '{}'::jsonb", name="ck_proposals_action"),
        sa.CheckConstraint("observation_hash ~ '^[0-9a-f]{64}$'", name="ck_proposals_observation_hash"),
        sa.CheckConstraint("rules_digest ~ '^[0-9a-f]{64}$'", name="ck_proposals_rules_digest"),
        sa.CheckConstraint("proposal_digest ~ '^[0-9a-f]{64}$'", name="ck_proposals_proposal_digest"),
    )
    op.create_table(
        "approval_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_approval_decisions_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_approval_decisions_scope"),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approved_digest", sa.Text(), nullable=False),
        sa.Column("evidence_version", sa.Integer(), nullable=False),
        sa.Column("workflow_version_after", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("request_digest", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","proposal_id"], ["resolution_proposals.merchant_id","resolution_proposals.id"], name="fk_decisions_proposal_id"),
        sa.ForeignKeyConstraint(["merchant_id","reviewer_id"], ["users.merchant_id","users.id"], name="fk_decisions_reviewer_id"),
        sa.UniqueConstraint("proposal_id", name="uq_decisions_proposal"),
        sa.UniqueConstraint("reviewer_id", "idempotency_key", name="uq_decisions_key"),
        sa.CheckConstraint("decision IN ('APPROVE','REJECT')", name="ck_decisions_decision"),
        sa.CheckConstraint("evidence_version > 0 AND workflow_version_after > 0", name="ck_decisions_versions"),
        sa.CheckConstraint("length(reason) BETWEEN 1 AND 1024 AND length(idempotency_key) BETWEEN 1 AND 128", name="ck_decisions_text"),
        sa.CheckConstraint("approved_digest ~ '^[0-9a-f]{64}$'", name="ck_decisions_approved_digest"),
        sa.CheckConstraint("request_digest ~ '^[0-9a-f]{64}$'", name="ck_decisions_request_digest"),
    )
    op.create_table(
        "applied_actions",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_applied_actions_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_applied_actions_scope"),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("event_link_id", sa.Uuid(), nullable=False),
        sa.Column("resulting_revision_id", sa.Uuid(), nullable=False),
        sa.Column("verification_run_id", sa.Uuid(), nullable=False),
        sa.Column("applied_by", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("request_digest", sa.Text(), nullable=False),
        sa.Column("result_json", pg.JSONB(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","proposal_id"], ["resolution_proposals.merchant_id","resolution_proposals.id"], name="fk_actions_proposal_id"),
        sa.ForeignKeyConstraint(["merchant_id","event_link_id"], ["event_payout_links.merchant_id","event_payout_links.id"], name="fk_actions_event_link_id"),
        sa.ForeignKeyConstraint(["merchant_id","resulting_revision_id"], ["dataset_revisions.merchant_id","dataset_revisions.id"], name="fk_actions_resulting_revision_id"),
        sa.ForeignKeyConstraint(["merchant_id","verification_run_id"], ["reconciliation_runs.merchant_id","reconciliation_runs.id"], name="fk_actions_verification_run_id"),
        sa.ForeignKeyConstraint(["merchant_id","applied_by"], ["users.merchant_id","users.id"], name="fk_actions_applied_by"),
        sa.UniqueConstraint("proposal_id", name="uq_actions_proposal"),
        sa.UniqueConstraint("event_link_id", name="uq_actions_link"),
        sa.UniqueConstraint("applied_by", "idempotency_key", name="uq_actions_key"),
        sa.CheckConstraint("length(idempotency_key) BETWEEN 1 AND 128", name="ck_actions_key"),
        sa.CheckConstraint("request_digest ~ '^[0-9a-f]{64}$'", name="ck_actions_request_digest"),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], name="fk_audit_events_merchant"),
        sa.UniqueConstraint("merchant_id", "id", name="uq_audit_events_scope"),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("subject_type", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("before_digest", sa.Text(), nullable=True),
        sa.Column("after_digest", sa.Text(), nullable=True),
        sa.Column("correlation_id", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.Text(), nullable=False),
        sa.Column("redacted_payload", pg.JSONB(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["merchant_id","actor_id"], ["users.merchant_id","users.id"], name="fk_audit_actor_id"),
        sa.CheckConstraint("before_digest IS NULL OR before_digest ~ '^[0-9a-f]{64}$'", name="ck_audit_before"),
        sa.CheckConstraint("after_digest IS NULL OR after_digest ~ '^[0-9a-f]{64}$'", name="ck_audit_after"),
    )
    op.drop_constraint("ck_event_links_source_only","event_payout_links",type_="check")
    op.create_check_constraint("ck_event_links_basis","event_payout_links","(basis='SOURCE' AND proposal_id IS NULL) OR (basis='APPROVED_ACTION' AND proposal_id IS NOT NULL)")
    op.create_foreign_key("fk_links_proposal_scope","event_payout_links","resolution_proposals",
                          ["merchant_id","proposal_id"],["merchant_id","id"])
    op.create_index("uq_active_job_case","investigations",["case_id"],unique=True,
                    postgresql_where=sa.text("status IN ('QUEUED','RUNNING')"))
    op.create_index("uq_active_proposal_case","resolution_proposals",["case_id"],unique=True,
                    postgresql_where=sa.text("state IN ('PROPOSED','APPROVED')"))
    for table in ("investigation_steps","approval_decisions","applied_actions","audit_events"):
        op.execute(f"CREATE TRIGGER immutable_source BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION reject_immutable_source_mutation()")
    op.execute("""
        CREATE FUNCTION guard_proposal_content() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP='DELETE' THEN
                RAISE EXCEPTION 'proposal history is immutable' USING ERRCODE='23514';
            END IF;
            IF (to_jsonb(NEW)-'state') IS DISTINCT FROM (to_jsonb(OLD)-'state')
               OR NOT ((OLD.state='PROPOSED' AND NEW.state IN ('APPROVED','REJECTED','STALE'))
                    OR (OLD.state='APPROVED' AND NEW.state IN ('APPLIED','STALE'))) THEN
                RAISE EXCEPTION 'illegal proposal mutation' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("CREATE TRIGGER guard_proposal_content BEFORE UPDATE OR DELETE ON resolution_proposals "
               "FOR EACH ROW EXECUTE FUNCTION guard_proposal_content()")
    op.execute("""
        CREATE FUNCTION check_approved_link_action() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE link_id uuid;
        BEGIN
            IF TG_TABLE_NAME='event_payout_links' THEN
                IF NEW.basis='SOURCE' THEN RETURN NEW; END IF;
                link_id := NEW.id;
            ELSIF TG_TABLE_NAME='resolution_proposals' THEN
                IF NEW.state<>'APPLIED' THEN RETURN NEW; END IF;
                SELECT id INTO link_id FROM event_payout_links WHERE proposal_id=NEW.id;
            ELSE
                link_id := NEW.event_link_id;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM event_payout_links l
                JOIN resolution_proposals p ON p.id=l.proposal_id AND p.merchant_id=l.merchant_id
                JOIN approval_decisions d ON d.proposal_id=p.id AND d.merchant_id=l.merchant_id
                JOIN applied_actions a ON a.event_link_id=l.id AND a.proposal_id=p.id AND a.merchant_id=l.merchant_id
                JOIN reconciliation_runs r ON r.id=a.verification_run_id AND r.merchant_id=l.merchant_id
                JOIN processor_events e ON e.id=l.event_id AND e.merchant_id=l.merchant_id
                JOIN processor_payouts po ON po.id=l.payout_id AND po.merchant_id=l.merchant_id
                JOIN reconciliation_observations o ON o.run_id=r.id AND o.merchant_id=l.merchant_id
                  AND o.payout_id=po.id AND o.classification='MATCHED'
                WHERE l.id=link_id AND l.basis='APPROVED_ACTION' AND p.state='APPLIED'
                  AND d.decision='APPROVE' AND d.approved_digest=p.proposal_digest
                  AND d.reviewer_id<>p.initiator_id AND a.applied_by=d.reviewer_id
                  AND r.revision_id=a.resulting_revision_id AND r.mode='CURRENT'
                  AND e.source_payout_ref IS NULL
                  AND p.action_args_json->>'event_key'='EVENT:'||e.provider_event_id
                  AND p.action_args_json->>'payout_key'='PAYOUT:'||po.provider_payout_id
            ) THEN
                RAISE EXCEPTION 'approved link requires matching applied action and verification' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE FUNCTION guard_approval_identity() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM resolution_proposals p JOIN users u
                  ON u.id=NEW.reviewer_id AND u.merchant_id=NEW.merchant_id
                WHERE p.id=NEW.proposal_id AND p.merchant_id=NEW.merchant_id
                  AND p.state='PROPOSED' AND p.proposal_digest=NEW.approved_digest
                  AND p.initiator_id<>NEW.reviewer_id AND u.role='REVIEWER' AND u.active
            ) THEN
                RAISE EXCEPTION 'invalid approval identity or proposal digest' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("CREATE TRIGGER guard_approval_identity BEFORE INSERT ON approval_decisions "
               "FOR EACH ROW EXECUTE FUNCTION guard_approval_identity()")
    op.execute("CREATE CONSTRAINT TRIGGER proposal_applied_action AFTER INSERT OR UPDATE ON resolution_proposals "
               "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_approved_link_action()")
    for table in ("event_payout_links","applied_actions"):
        op.execute(f"CREATE CONSTRAINT TRIGGER approved_link_action AFTER INSERT ON {table} "
                   "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_approved_link_action()")


def downgrade() -> None:
    # Refuse downgrading a database with approved links rather than discard history.
    op.execute("DO $$ BEGIN IF EXISTS (SELECT 1 FROM event_payout_links WHERE basis='APPROVED_ACTION') "
               "THEN RAISE EXCEPTION 'approved link history prevents downgrade'; END IF; END $$")
    op.execute("DROP TRIGGER approved_link_action ON event_payout_links")
    op.drop_constraint("fk_links_proposal_scope","event_payout_links",type_="foreignkey")
    op.drop_constraint("ck_event_links_basis","event_payout_links",type_="check")
    op.create_check_constraint("ck_event_links_source_only","event_payout_links","basis='SOURCE' AND proposal_id IS NULL")
    op.drop_table("audit_events")
    op.drop_table("applied_actions")
    op.drop_table("approval_decisions")
    op.drop_table("resolution_proposals")
    op.drop_table("investigation_steps")
    op.drop_table("investigations")
    op.drop_table("campaign_budgets")
    op.drop_constraint("uq_links_scope_id","event_payout_links",type_="unique")
    op.execute("DROP FUNCTION check_approved_link_action()")
    op.execute("DROP FUNCTION guard_proposal_content()")
    op.execute("DROP FUNCTION guard_approval_identity()")
