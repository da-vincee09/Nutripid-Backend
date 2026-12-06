from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from core.dependencies import get_db
from features.ingredients import admin_service as service
from features.ingredients.schemas import (
    AdminIngredientResponse,
    IngredientCreate,
    IngredientUpdate,
)
from shared.auth.dependencies import require_admin

router = APIRouter(
    prefix="/admin/ingredients",
    tags=["Admin: Ingredients"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=list[AdminIngredientResponse])
def list_ingredients(db: Session = Depends(get_db)):
    return service.admin_list_ingredients(db)


@router.get("/allergen-categories", response_model=list[str])
def list_allergen_categories(db: Session = Depends(get_db)):
    return service.admin_list_allergen_categories(db)


@router.post(
    "",
    response_model=AdminIngredientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ingredient(data: IngredientCreate, db: Session = Depends(get_db)):
    return service.admin_create_ingredient(db, data)


@router.put("/{ingredient_id}", response_model=AdminIngredientResponse)
def update_ingredient(
    ingredient_id: UUID,
    data: IngredientUpdate,
    db: Session = Depends(get_db),
):
    return service.admin_update_ingredient(db, ingredient_id, data)


@router.delete("/{ingredient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ingredient(ingredient_id: UUID, db: Session = Depends(get_db)):
    service.admin_delete_ingredient(db, ingredient_id)