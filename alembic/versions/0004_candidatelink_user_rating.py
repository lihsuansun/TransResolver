"""add user_rating to candidatelink

Revision ID: 0004
Revises: 0003
Create Date: 2026-05-21
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_candidatelink_user_rating"
down_revision = "0003_edition_source_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("candidatelink", sa.Column("user_rating", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("candidatelink", "user_rating")
