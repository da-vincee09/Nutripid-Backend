"""add servings to meal_plan_entries

Revision ID: r0e1f2a3b4c5
Revises: q9d0e1f2a3b4
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "r0e1f2a3b4c5"
down_revision = "q9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing entries become 1 serving.
    op.add_column(
        "meal_plan_entries",
        sa.Column(
            "servings",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.create_check_constraint(
        "ck_meal_plan_entries_servings_positive",
        "meal_plan_entries",
        "servings > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_meal_plan_entries_servings_positive",
        "meal_plan_entries",
        type_="check",
    )
    op.drop_column("meal_plan_entries", "servings")