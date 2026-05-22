"""add booktw_url to edition

Revision ID: 0006_edition_booktw_url
Revises: 0005_work_amazon_url
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_edition_booktw_url"
down_revision = "0005_work_amazon_url"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("edition", sa.Column("booktw_url", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("edition", "booktw_url")
