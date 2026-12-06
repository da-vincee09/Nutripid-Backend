from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from core.dependencies import get_db
from features.meals import service
from features.meals.schemas import (
    IngredientSuggestionResponse,
    MealListResponse,
    MealResponse,
)

router = APIRouter(
    prefix="/meals",
    tags=["Meals"],
)


@router.get(
    "",
    response_model=MealListResponse,
)
def get_meals(
    db: Session = Depends(get_db),
):
    meals = service.get_meals(db)

    return {
        "meals": meals,
    }


@router.get(
    "/ingredients/suggestions",
    response_model=list[IngredientSuggestionResponse],
)
def get_ingredient_suggestions(
    search: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    return service.get_ingredient_suggestions(db, search)


@router.get(
    "/units",
    response_model=list[str],
)
def get_all_units(
    db: Session = Depends(get_db),
):
    return service.get_all_units(db)


@router.get(
    "/{meal_id}",
    response_model=MealResponse,
)
def get_meal(
    meal_id: UUID,
    db: Session = Depends(get_db),
):
    meal = service.get_meal_by_id(db, meal_id)

    if meal is None:
        raise HTTPException(
            status_code=404,
            detail="Meal not found",
        )

    return meal