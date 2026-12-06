from uuid import UUID
from sqlalchemy.orm import Session
from features.meals.models.meal import Meal
from sqlalchemy.exc import IntegrityError
from features.meals.schemas import (
    AdminMealCreate,
    AdminMealUpdate,
    MealCreate,
    MealIngredientCreate,
    MealUpdate,
)
from features.meals import repository
from decimal import Decimal
from fastapi import HTTPException, status


def create_meal(
    db: Session,
    meal_data: MealCreate,
) -> Meal:

    return repository.create_meal(
        db,
        meal_data,
    )

def create_meal_ingredient(
    db: Session,
    meal_id: UUID,
    ingredient: str,
    quantity: Decimal,
    unit: str,
    is_optional: bool,
):
    meal = repository.get_meal_by_id(
        db,
        meal_id,
    )

    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Meal not found",
        )

    return repository.create_meal_ingredient(
        db,
        meal_id,
        ingredient,
        quantity,
        unit,
        is_optional,
    )


def create_meal_instruction(
    db: Session,
    meal_id: UUID,
    step_number: int,
    instruction: str,
):
    meal = repository.get_meal_by_id(
        db,
        meal_id,
    )

    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Meal not found",
        )

    return repository.create_meal_instruction(
        db,
        meal_id,
        step_number,
        instruction,
    )


def get_meals(
    db: Session,
) -> list[Meal]:

    return repository.get_meals(
        db,
    )


def get_ingredient_suggestions(
    db: Session,
    search: str,
) -> list[str]:
    search = search.strip()
    if len(search) < 1:
        return []

    return repository.get_ingredient_suggestions(
        db,
        search,
    )


def get_all_units(db: Session) -> list[str]:
    return repository.get_all_units(db)


def get_meal_by_id(
    db: Session,
    meal_id: UUID,
) -> Meal | None:

    return repository.get_meal_by_id(
        db,
        meal_id,
    )


def update_meal(
    db: Session,
    meal: Meal,
    meal_data: MealUpdate,
) -> Meal:

    return repository.update_meal(
        db,
        meal,
        meal_data,
    )


def delete_meal(
    db: Session,
    meal: Meal,
) -> None:

    repository.delete_meal(
        db,
        meal,
    )


def _resolve_ingredient_rows(
    db: Session,
    items: list[MealIngredientCreate],
) -> list[dict]:
    known_units = {u.lower(): u for u in repository.get_all_units(db)}

    rows: list[dict] = []
    missing_ingredients: list[str] = []
    unknown_units: list[str] = []

    for item in items:
        ingredient = repository.find_ingredient_by_name(db, item.ingredient)
        if ingredient is None:
            missing_ingredients.append(item.ingredient)
            continue

        unit = known_units.get(item.unit.strip().lower())
        if unit is None:
            unknown_units.append(item.unit)
            continue

        rows.append(
            {
                "ingredient_id": ingredient.id,
                "quantity": item.quantity,
                "unit": unit,  # canonical spelling already used by other meals
                "is_optional": item.is_optional,
            }
        )

    if missing_ingredients:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "These ingredients do not exist yet: "
                f"{', '.join(missing_ingredients)}. "
                "Add them under Ingredients first."
            ),
        )

    if unknown_units:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unknown units: {', '.join(unknown_units)}. "
                f"Use one of: {', '.join(sorted(known_units.values()))}."
            ),
        )

    return rows


def admin_create_meal(db: Session, data: AdminMealCreate) -> Meal:
    ingredient_rows = _resolve_ingredient_rows(db, data.ingredients)

    return repository.create_meal_full(db, data, ingredient_rows)


def admin_update_meal(
    db: Session,
    meal_id: UUID,
    data: AdminMealUpdate,
) -> Meal:
    meal = repository.get_meal_by_id(db, meal_id)

    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Meal not found",
        )

    ingredient_rows = None
    if data.ingredients is not None:
        ingredient_rows = _resolve_ingredient_rows(db, data.ingredients)

    return repository.update_meal_full(db, meal, data, ingredient_rows)


def admin_delete_meal(db: Session, meal_id: UUID) -> None:
    meal = repository.get_meal_by_id(db, meal_id)

    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Meal not found",
        )

    try:
        repository.delete_meal(db, meal)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This meal is in users' meal plans, so it cannot be deleted.",
        )