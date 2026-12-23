"""add ai planner plans and card provenance

Revision ID: 003_add_ai_planner
Revises: 002_add_run_diff_text
Create Date: 2026-12-24 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "003_add_ai_planner"
down_revision: str | None = "002_add_run_diff_text"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DRAFTING'"),
        ),
        sa.Column("summary", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column(
            "draft_cards",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "revision_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "feedback_history",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("log_text", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFTING', 'READY_FOR_REVIEW', 'APPROVED', 'FAILED', 'DISCARDED')",
            name="ck_plans_status",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_plans_project_id_projects",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plans"),
    )
    op.create_index(
        "ix_plans_project_id_created_at",
        "plans",
        ["project_id", "created_at"],
        unique=False,
    )
    op.add_column(
        "cards",
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_cards_plan_id_plans",
        "cards",
        "plans",
        ["plan_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_cards_plan_id", "cards", ["plan_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cards_plan_id", table_name="cards")
    op.drop_constraint("fk_cards_plan_id_plans", "cards", type_="foreignkey")
    op.drop_column("cards", "plan_id")
    op.drop_index("ix_plans_project_id_created_at", table_name="plans")
    op.drop_table("plans")
