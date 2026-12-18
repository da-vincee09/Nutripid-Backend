from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from core.config import settings
from features.recipe_suggestions import repository
from features.recipe_suggestions.models.recipe_suggestion import RecipeSuggestion
from features.recipe_suggestions.schemas import AdminSuggestionUpdate, SuggestionCreate

DAILY_LIMIT = 5  # per user, keeps the admin inbox from being flooded


def create_suggestion(db: Session, profile_id: UUID, data: SuggestionCreate) -> RecipeSuggestion:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    if repository.count_since(db, profile_id, since) >= DAILY_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"You can send up to {DAILY_LIMIT} suggestions per day.",
        )

    # Photos must come from our own storage (uploaded via /image).
    if data.image_url:
        prefix = settings.SUPABASE_URL.rstrip("/") + "/"
        if not data.image_url.startswith(prefix):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid image URL",
            )

    return repository.create(
        db,
        RecipeSuggestion(
            profile_id=profile_id,
            name=data.name,
            description=data.description,
            ingredients_text=data.ingredients_text,
            steps_text=data.steps_text,
            image_url=data.image_url,
            contributor_name=data.contributor_name,
        ),
    )


def list_my_suggestions(db: Session, profile_id: UUID) -> list[RecipeSuggestion]:
    return repository.list_by_profile(db, profile_id)


def admin_list(db: Session, status_filter: str | None) -> list[RecipeSuggestion]:
    return repository.list_all(db, status_filter)


def _get_or_404(db: Session, suggestion_id: UUID) -> RecipeSuggestion:
    suggestion = repository.get_by_id(db, suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return suggestion


def admin_update(db: Session, suggestion_id: UUID, data: AdminSuggestionUpdate) -> RecipeSuggestion:
    suggestion = _get_or_404(db, suggestion_id)
    suggestion.status = data.status
    suggestion.admin_note = data.admin_note
    suggestion.meal_id = data.meal_id
    suggestion.reviewed_at = None if data.status == "pending" else datetime.now(timezone.utc)
    return repository.save(db, suggestion)


def admin_delete(db: Session, suggestion_id: UUID) -> None:
    repository.delete(db, _get_or_404(db, suggestion_id))