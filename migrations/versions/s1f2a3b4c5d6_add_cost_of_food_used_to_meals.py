"""add cost_of_food_used to meals

Revision ID: s1f2a3b4c5d6
Revises: r0e1f2a3b4c5
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "s1f2a3b4c5d6"
down_revision = "r0e1f2a3b4c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "meals",
        sa.Column("cost_of_food_used", sa.Numeric(10, 2), nullable=True),
    )
    op.create_check_constraint(
        "ck_meals_cost_of_food_used_positive",
        "meals",
        "cost_of_food_used is null or cost_of_food_used > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_meals_cost_of_food_used_positive",
        "meals",
        type_="check",
    )
    op.drop_column("meals", "cost_of_food_used")