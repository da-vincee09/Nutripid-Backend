from uuid import UUID
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from core.dependencies import get_db
from features.meals import service
from features.meals.schemas import (
    AdminMealCreate,
    AdminMealUpdate,
    MealResponse,
)
from shared.auth.dependencies import require_admin
from shared.storage.supabase_storage import (
    MAX_SIZE_BYTES,
    StorageUploadError,
    upload_meal_image,
)

# The dependency on the router guards every route in this file.
router = APIRouter(
    prefix="/admin/meals",
    tags=["Admin: Meals"],
    dependencies=[Depends(require_admin)],
)


@router.post(
    "",
    response_model=MealResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_meal(
    data: AdminMealCreate,
    db: Session = Depends(get_db),
):
    return service.admin_create_meal(db, data)


@router.put(
    "/{meal_id}",
    response_model=MealResponse,
)
def update_meal(
    meal_id: UUID,
    data: AdminMealUpdate,
    db: Session = Depends(get_db),
):
    return service.admin_update_meal(db, meal_id, data)


@router.delete(
    "/{meal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_meal(
    meal_id: UUID,
    db: Session = Depends(get_db),
):
    service.admin_delete_meal(db, meal_id)


@router.post("/image")
def upload_image(file: UploadFile = File(...)):
    # Read one byte past the limit so oversized files are rejected
    # without loading the whole upload into memory.
    content = file.file.read(MAX_SIZE_BYTES + 1)

    try:
        url = upload_meal_image(content, file.content_type or "")
    except StorageUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    return {"url": url}