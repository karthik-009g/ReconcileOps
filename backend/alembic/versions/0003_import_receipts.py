"""Preserve bounded raw attempt bytes and original publication pointer."""
import sqlalchemy as sa

from alembic import op

revision = "0003_import_receipts"
down_revision = "0002_core_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("import_batches", sa.Column("raw_content", sa.LargeBinary(), nullable=True))
    op.add_column("import_batches", sa.Column("published_revision_id", sa.Uuid(), nullable=True))
    op.create_check_constraint("ck_batch_raw_size", "import_batches",
                               "raw_content IS NULL OR octet_length(raw_content) <= 5242880")
    op.create_foreign_key("fk_batches_published_revision_scope", "import_batches", "dataset_revisions",
                          ["merchant_id", "published_revision_id"], ["merchant_id", "id"])


def downgrade() -> None:
    op.drop_constraint("fk_batches_published_revision_scope", "import_batches", type_="foreignkey")
    op.drop_constraint("ck_batch_raw_size", "import_batches", type_="check")
    op.drop_column("import_batches", "published_revision_id")
    op.drop_column("import_batches", "raw_content")
