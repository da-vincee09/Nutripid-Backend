from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from features.recipe_suggestions.models.recipe_suggestion import RecipeSuggestion


def create(db: Session, suggestion: RecipeSuggestion) -> RecipeSuggestion:
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)
    return suggestion


def save(db: Session, suggestion: RecipeSuggestion) -> RecipeSuggestion:
    db.commit()
    db.refresh(suggestion)
    return suggestion


def get_by_id(db: Session, suggestion_id: UUID) -> RecipeSuggestion | None:
    return db.get(RecipeSuggestion, suggestion_id)


def list_by_profile(db: Session, profile_id: UUID) -> list[RecipeSuggestion]:
    return list(
        db.scalars(
            select(RecipeSuggestion)
            .where(RecipeSuggestion.profile_id == profile_id)
            .order_by(RecipeSuggestion.created_at.desc())
        )
    )


def list_all(db: Session, status: str | None = None) -> list[RecipeSuggestion]:
    query = select(RecipeSuggestion).order_by(RecipeSuggestion.created_at.desc())
    if status:
        query = query.where(RecipeSuggestion.status == status)
    return list(db.scalars(query))


def count_since(db: Session, profile_id: UUID, since: datetime) -> int:
    return db.execute(
        select(func.count())
        .select_from(RecipeSuggestion)
        .where(
            RecipeSuggestion.profile_id == profile_id,
            RecipeSuggestion.created_at >= since,
        )
    ).scalar_one()


def delete(db: Session, suggestion: RecipeSuggestion) -> None:
    db.delete(suggestion)
    db.commit()