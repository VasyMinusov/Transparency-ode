"""timezone-aware timestamps

PostgreSQL: timestamp without time zone → timestamp with time zone.
SQLite хранит время как текст; изменение безопасно и не переписывает данные.

Revision ID: 4b9c7d2a1f30
Revises: d7df931878fc
Create Date: 2026-12-04
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "4b9c7d2a1f30"
down_revision: Union[str, Sequence[str], None] = "d7df931878fc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("decisions") as batch:
        batch.alter_column("created_at", type_=sa.DateTime(timezone=True),
                           existing_type=sa.DateTime(), existing_nullable=False)
        batch.alter_column("updated_at", type_=sa.DateTime(timezone=True),
                           existing_type=sa.DateTime(), existing_nullable=False)
    with op.batch_alter_table("audit_events") as batch:
        batch.alter_column("created_at", type_=sa.DateTime(timezone=True),
                           existing_type=sa.DateTime(), existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("audit_events") as batch:
        batch.alter_column("created_at", type_=sa.DateTime(),
                           existing_type=sa.DateTime(timezone=True), existing_nullable=False)
    with op.batch_alter_table("decisions") as batch:
        batch.alter_column("updated_at", type_=sa.DateTime(),
                           existing_type=sa.DateTime(timezone=True), existing_nullable=False)
        batch.alter_column("created_at", type_=sa.DateTime(),
                           existing_type=sa.DateTime(timezone=True), existing_nullable=False)
