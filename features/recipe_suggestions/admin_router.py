from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from core.dependencies import get_db
from features.recipe_suggestions import service
from features.recipe_suggestions.schemas import (
    AdminSuggestionResponse,
    AdminSuggestionUpdate,
    SuggestionStatus,
)
from shared.auth.dependencies import require_admin

router = APIRouter(
    prefix="/admin/recipe-suggestions",
    tags=["Admin: Recipe Suggestions"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=list[AdminSuggestionResponse])
def list_suggestions(
    status_filter: SuggestionStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    return service.admin_list(db, status_filter)


@router.put("/{suggestion_id}", response_model=AdminSuggestionResponse)
def update_suggestion(suggestion_id: UUID, data: AdminSuggestionUpdate, db: Session = Depends(get_db)):
    return service.admin_update(db, suggestion_id, data)


@router.delete("/{suggestion_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_suggestion(suggestion_id: UUID, db: Session = Depends(get_db)):
    service.admin_delete(db, suggestion_id)