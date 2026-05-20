"""create work and edition tables

Revision ID: 0001_create_work_edition
Revises:
Create Date: 2026-05-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_create_work_edition"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "work",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("original_title", sa.String(), nullable=False),
        sa.Column("original_author", sa.String(), nullable=False),
        sa.Column("original_language", sa.String(), nullable=False),
        sa.Column("original_isbn", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "edition",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("author", sa.String(), nullable=False),
        sa.Column("isbn", sa.String(), nullable=True),
        sa.Column("work_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["work_id"], ["work.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_edition_language"), "edition", ["language"])
    op.create_index(op.f("ix_edition_title"), "edition", ["title"])


def downgrade() -> None:
    op.drop_index(op.f("ix_edition_title"), table_name="edition")
    op.drop_index(op.f("ix_edition_language"), table_name="edition")
    op.drop_table("edition")
    op.drop_table("work")
