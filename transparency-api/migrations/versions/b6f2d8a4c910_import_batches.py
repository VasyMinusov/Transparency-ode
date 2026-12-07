"""imports: history of registry uploads + tender external id

Revision ID: b6f2d8a4c910
Revises: 9c1e5a7b2d40
Create Date: 2026-12-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b6f2d8a4c910"
down_revision: Union[str, Sequence[str], None] = "9c1e5a7b2d40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "import_batches" not in tables:
        op.create_table(
            "import_batches",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("format_id", sa.String(), nullable=False),
            sa.Column("filename", sa.String(), nullable=False),
            sa.Column("source", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("rows_total", sa.Integer(), nullable=False),
            sa.Column("rows_imported", sa.Integer(), nullable=False),
            sa.Column("rows_skipped", sa.Integer(), nullable=False),
            sa.Column("entities_created", sa.Integer(), nullable=False),
            sa.Column("relations_created", sa.Integer(), nullable=False),
            sa.Column("issues", sa.JSON(), nullable=False),
            sa.Column("actor", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("import_batches") as batch:
            batch.create_index(batch.f("ix_import_batches_format_id"), ["format_id"])
            batch.create_index(batch.f("ix_import_batches_source"), ["source"])
            batch.create_index(batch.f("ix_import_batches_status"), ["status"])
            batch.create_index(batch.f("ix_import_batches_created_at"), ["created_at"])

    if "tenders" in tables:
        columns = {column["name"] for column in inspector.get_columns("tenders")}
        if "external_id" not in columns:
            with op.batch_alter_table("tenders") as batch:
                batch.add_column(sa.Column("external_id", sa.String(), nullable=True))
                batch.create_index(batch.f("ix_tenders_external_id"), ["external_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "tenders" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("tenders")}
        if "external_id" in columns:
            with op.batch_alter_table("tenders") as batch:
                batch.drop_index(batch.f("ix_tenders_external_id"))
                batch.drop_column("external_id")
    if "import_batches" in inspector.get_table_names():
        op.drop_table("import_batches")
