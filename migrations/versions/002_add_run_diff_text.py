"""add run diff text

Revision ID: 002_add_run_diff_text
Revises: 001_initial_schema
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "002_add_run_diff_text"
down_revision: str | None = "001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("diff_text", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_runs", "diff_text")
