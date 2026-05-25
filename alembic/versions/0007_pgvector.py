"""add pgvector extension and title_vector columns

Revision ID: 0007_pgvector
Revises: 0006_edition_booktw_url
Create Date: 2026-05-25
"""

from alembic import op
import sqlalchemy as sa

revision = "0007_pgvector"
down_revision = "0006_edition_booktw_url"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("ALTER TABLE edition ADD COLUMN IF NOT EXISTS title_vector vector(384)")
    op.execute("ALTER TABLE work ADD COLUMN IF NOT EXISTS title_vector vector(384)")


def downgrade() -> None:
    op.execute("ALTER TABLE work DROP COLUMN IF EXISTS title_vector")
    op.execute("ALTER TABLE edition DROP COLUMN IF EXISTS title_vector")
    op.execute("DROP EXTENSION IF EXISTS vector")
