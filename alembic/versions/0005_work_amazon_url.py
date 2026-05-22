"""add amazon_url to work

Revision ID: 0005_work_amazon_url
Revises: 0004_candidatelink_user_rating
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_work_amazon_url"
down_revision = "0004_candidatelink_user_rating"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("work", sa.Column("amazon_url", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("work", "amazon_url")
