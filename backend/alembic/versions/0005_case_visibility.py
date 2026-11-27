"""Retain bank-only case history without counting obsolete unclaimed credits."""
import sqlalchemy as sa

from alembic import op

revision = "0005_case_visibility"
down_revision = "0004_reconciliation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exception_cases",sa.Column("current_visible",sa.Boolean(),nullable=False,
                                             server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("exception_cases","current_visible")
