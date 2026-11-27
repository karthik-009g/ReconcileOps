"""Explicit installation ownership. Legacy markers remain reset-ineligible."""
import sqlalchemy as sa

from alembic import op

revision="0007_fixture_installation"
down_revision="0006_controlled_resolution"
branch_labels=None
depends_on=None


def upgrade():
    # Do not automatically claim or authorize an existing legacy database.
    op.add_column("fixture_ownership",sa.Column("installation_id",sa.Uuid(),nullable=True))


def downgrade():
    op.drop_column("fixture_ownership","installation_id")
