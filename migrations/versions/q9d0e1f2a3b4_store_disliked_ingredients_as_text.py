"""store disliked ingredients as text

Revision ID: q9d0e1f2a3b4
Revises: p8c3de426422
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "q9d0e1f2a3b4"
down_revision = "p8c3de426422"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "disliked_ingredients",
        sa.Column("ingredient", sa.String(length=100), nullable=True),
    )
    op.execute(
        """
        UPDATE disliked_ingredients d
        SET ingredient = i.name
        FROM ingredients i
        WHERE i.id = d.ingredient_id
        """
    )
    op.alter_column("disliked_ingredients", "ingredient", nullable=False)
    op.drop_constraint(
        "fk_disliked_ingredients_ingredient_id",
        "disliked_ingredients",
        type_="foreignkey",
    )
    op.drop_column("disliked_ingredients", "ingredient_id")


def downgrade() -> None:
    op.add_column(
        "disliked_ingredients",
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        """
        INSERT INTO ingredients (id, name)
        SELECT gen_random_uuid(), min(trim(d.ingredient))
        FROM disliked_ingredients d
        WHERE NOT EXISTS (
            SELECT 1 FROM ingredients i
            WHERE lower(trim(i.name)) = lower(trim(d.ingredient))
        )
        GROUP BY lower(trim(d.ingredient))
        """
    )
    op.execute(
        """
        UPDATE disliked_ingredients d
        SET ingredient_id = i.id
        FROM ingredients i
        WHERE lower(trim(i.name)) = lower(trim(d.ingredient))
        """
    )
    op.alter_column("disliked_ingredients", "ingredient_id", nullable=False)
    op.create_foreign_key(
        "fk_disliked_ingredients_ingredient_id",
        "disliked_ingredients",
        "ingredients",
        ["ingredient_id"],
        ["id"],
    )
    op.drop_column("disliked_ingredients", "ingredient")