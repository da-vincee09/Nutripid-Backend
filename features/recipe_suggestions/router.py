from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from core.dependencies import get_db
from features.profiles import service as profile_service
from features.recipe_suggestions import service
from features.recipe_suggestions.notifications import send_new_suggestion_email
from features.recipe_suggestions.schemas import SuggestionCreate, SuggestionResponse
from shared.auth.dependencies import get_current_user
from shared.storage.supabase_storage import (
    MAX_SIZE_BYTES,
    StorageUploadError,
    upload_meal_image,
)

router = APIRouter(prefix="/recipe-suggestions", tags=["Recipe Suggestions"])


def _get_profile_or_404(db: Session, current_user: UUID):
    profile = profile_service.get_profile_by_auth_id(db, current_user)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.post("", response_model=SuggestionResponse, status_code=status.HTTP_201_CREATED)
def create_suggestion(
    data: SuggestionCreate,
    background_tasks: BackgroundTasks,
    current_user: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(db, current_user)
    suggestion = service.create_suggestion(db, profile.id, data)

    background_tasks.add_task(
        send_new_suggestion_email,
        name=suggestion.name,
        contributor_name=suggestion.contributor_name,
        description=suggestion.description,
        ingredients_text=suggestion.ingredients_text,
        steps_text=suggestion.steps_text,
        image_url=suggestion.image_url,
    )
    return suggestion


@router.get("", response_model=list[SuggestionResponse])
def get_my_suggestions(
    current_user: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_profile_or_404(db, current_user)
    return service.list_my_suggestions(db, profile.id)


@router.post("/image")
def upload_suggestion_image(
    file: UploadFile = File(...),
    current_user: UUID = Depends(get_current_user),
):
    content = file.file.read(MAX_SIZE_BYTES + 1)
    try:
        url = upload_meal_image(content, file.content_type or "")
    except StorageUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return {"url": url}