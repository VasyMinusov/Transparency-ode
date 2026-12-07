"""documents: uploads, extracted facts, review queue

Revision ID: 9c1e5a7b2d40
Revises: 4b9c7d2a1f30
Create Date: 2026-12-04
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9c1e5a7b2d40"
down_revision: Union[str, Sequence[str], None] = "4b9c7d2a1f30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # create_all при старте демо мог уже создать таблицу: миграция идемпотентна.
    if "documents" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("mime", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("facts", sa.JSON(), nullable=False),
        sa.Column("entity_ids", sa.JSON(), nullable=False),
        sa.Column("text_excerpt", sa.Text(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("reviewer", sa.String(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("documents") as batch:
        batch.create_index(batch.f("ix_documents_sha256"), ["sha256"], unique=True)
        batch.create_index(batch.f("ix_documents_status"), ["status"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_index(batch.f("ix_documents_status"))
        batch.drop_index(batch.f("ix_documents_sha256"))
    op.drop_table("documents")
