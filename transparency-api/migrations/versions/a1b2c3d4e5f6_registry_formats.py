"""registry: custom JSON format schemas

Revision ID: a1b2c3d4e5f6
Revises: b6f2d8a4c910
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = ("b6f2d8a4c910", "1f3a8c6d9e21")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "registry_formats" not in inspector.get_table_names():
        op.create_table(
            "registry_formats",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("description", sa.String(), nullable=False),
            sa.Column("target", sa.String(), nullable=False),
            sa.Column("capabilities", sa.JSON(), nullable=False),
            sa.Column("fields", sa.JSON(), nullable=False),
            sa.Column("sample", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("registry_formats") as batch:
            batch.create_index(batch.f("ix_registry_formats_target"), ["target"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "registry_formats" in inspector.get_table_names():
        op.drop_table("registry_formats")
