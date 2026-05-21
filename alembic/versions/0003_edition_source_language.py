"""add source_language to edition

Revision ID: 0003_edition_source_language
Revises: 0002_add_candidatelink
Create Date: 2026-05-21

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_edition_source_language"
down_revision: str | None = "0002_add_candidatelink"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("edition", sa.Column("source_language", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("edition", "source_language")
