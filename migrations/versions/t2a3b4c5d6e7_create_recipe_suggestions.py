"""create recipe_suggestions

Revision ID: t2a3b4c5d6e7
Revises: s1f2a3b4c5d6
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "t2a3b4c5d6e7"
down_revision = "s1f2a3b4c5d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recipe_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("ingredients_text", sa.Text(), nullable=False),
        sa.Column("steps_text", sa.Text(), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("contributor_name", sa.String(80), nullable=True),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("meal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["meal_id"], ["meals.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "status in ('pending', 'approved', 'rejected')",
            name="ck_recipe_suggestions_status",
        ),
    )
    op.create_index("ix_recipe_suggestions_profile_id", "recipe_suggestions", ["profile_id"])
    op.create_index("ix_recipe_suggestions_status", "recipe_suggestions", ["status"])
    # API uses a direct DB connection; RLS with no policies blocks Supabase's public API.
    op.execute("ALTER TABLE recipe_suggestions ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_recipe_suggestions_status", table_name="recipe_suggestions")
    op.drop_index("ix_recipe_suggestions_profile_id", table_name="recipe_suggestions")
    op.drop_table("recipe_suggestions")