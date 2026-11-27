"""Allow explicitly named isolated test DB markers."""
from alembic import op

revision="0008_reset_scope"
down_revision="0007_fixture_installation"
branch_labels=None
depends_on=None


def upgrade():
    op.drop_constraint("ck_fixture_ownership_database","fixture_ownership",type_="check")
    op.create_check_constraint("ck_fixture_ownership_database","fixture_ownership",
        "database_name = 'reconcileops_demo' OR database_name ~ '^reconcileops_test(_[a-z0-9]{1,24})?$'")


def downgrade():
    op.drop_constraint("ck_fixture_ownership_database","fixture_ownership",type_="check")
    op.create_check_constraint("ck_fixture_ownership_database","fixture_ownership",
        "database_name IN ('reconcileops_demo','reconcileops_test')")
