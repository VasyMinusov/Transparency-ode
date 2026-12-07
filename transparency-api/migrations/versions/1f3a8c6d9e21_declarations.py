"""declarations: synthetic income, expenses, property and liabilities

Revision ID: 1f3a8c6d9e21
Revises: 9c1e5a7b2d40
Create Date: 2026-12-04
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "1f3a8c6d9e21"
down_revision: Union[str, Sequence[str], None] = "9c1e5a7b2d40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "declarations" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "declarations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("person_external_id", sa.String(), nullable=False),
        sa.Column("person_name", sa.String(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("income_total", sa.Float(), nullable=False),
        sa.Column("expenses_total", sa.Float(), nullable=False),
        sa.Column("property_value", sa.Float(), nullable=False),
        sa.Column("liabilities_total", sa.Float(), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=False),
        sa.Column("data_source", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("person_external_id", "year",
                            name="uq_declaration_person_year"),
    )
    with op.batch_alter_table("declarations") as batch:
        batch.create_index(batch.f("ix_declarations_person_external_id"),
                           ["person_external_id"], unique=False)
        batch.create_index(batch.f("ix_declarations_person_name"),
                           ["person_name"], unique=False)
        batch.create_index(batch.f("ix_declarations_year"), ["year"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("declarations") as batch:
        batch.drop_index(batch.f("ix_declarations_year"))
        batch.drop_index(batch.f("ix_declarations_person_name"))
        batch.drop_index(batch.f("ix_declarations_person_external_id"))
    op.drop_table("declarations")
