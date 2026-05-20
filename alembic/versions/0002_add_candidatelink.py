"""add candidatelink table and make edition.work_id nullable

Revision ID: 0002_add_candidatelink
Revises: 0001_create_work_edition
Create Date: 2026-05-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_candidatelink"
down_revision: str | None = "0001_create_work_edition"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("edition", "work_id", nullable=True)

    op.create_table(
        "candidatelink",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("edition_id", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("candidate_title", sa.String(), nullable=False),
        sa.Column("candidate_author", sa.String(), nullable=False),
        sa.Column("candidate_language", sa.String(), nullable=True),
        sa.Column("candidate_year", sa.Integer(), nullable=True),
        sa.Column("candidate_isbn", sa.String(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("is_best", sa.Boolean(), nullable=False, server_default="false"),
        sa.ForeignKeyConstraint(["edition_id"], ["edition.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_candidatelink_edition_id"), "candidatelink", ["edition_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_candidatelink_edition_id"), table_name="candidatelink")
    op.drop_table("candidatelink")
    op.alter_column("edition", "work_id", nullable=False)
