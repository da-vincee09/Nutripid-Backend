from collections import defaultdict
from contextlib import contextmanager
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from features.ingredients.models.allergen_category import AllergenCategory
from features.ingredients.models.ingredient import Ingredient
from features.ingredients.models.ingredient_price import IngredientPrice
from features.ingredients.schemas import (
    IngredientCreate,
    IngredientPriceInput,
    IngredientUpdate,
)
from features.nutrition.models.ingredient_food_group import IngredientFoodGroup
from shared.database.base import Base

# Rows that belong to the ingredient itself; they are removed with it.
_OWNED_TABLES = {"ingredient_prices", "allergen_categories", "ingredient_food_groups"}


@contextmanager
def _conflict_guard(db: Session):
    try:
        yield
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not save: that name or price unit already exists.",
        )


def _get_or_404(db: Session, ingredient_id: UUID) -> Ingredient:
    ingredient = db.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingredient not found",
        )
    return ingredient


def _ensure_name_free(db: Session, name: str, exclude_id: UUID | None = None) -> None:
    query = db.query(Ingredient.id).filter(func.lower(Ingredient.name) == name.lower())
    if exclude_id is not None:
        query = query.filter(Ingredient.id != exclude_id)
    if query.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'An ingredient named "{name}" already exists.',
        )


def _check_unique_units(prices: list[IngredientPriceInput]) -> None:
    units = [p.unit for p in prices]
    if len(set(units)) != len(units):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Each unit can only have one price.",
        )


def _canonical_categories(db: Session, requested: list[str]) -> list[str]:
    """Reuse the spelling already stored, so 'eggs' doesn't become a second
    category next to 'Eggs' (allergy matching is case-sensitive)."""
    existing = {
        c.lower(): c for (c,) in db.query(AllergenCategory.category).distinct()
    }
    result: dict[str, str] = {}
    for raw in requested:
        key = raw.lower()
        result.setdefault(key, existing.get(key, raw))
    return list(result.values())


def _set_food_group(db: Session, ingredient: Ingredient, food_group: str) -> None:
    entry = ingredient.food_group_entry
    if entry is None:
        db.add(IngredientFoodGroup(ingredient_id=ingredient.id, food_group=food_group))
    else:
        entry.food_group = food_group


def _sync_prices(
    db: Session, ingredient: Ingredient, prices: list[IngredientPriceInput]
) -> None:
    current = {
        p.unit: p
        for p in db.query(IngredientPrice).filter(
            IngredientPrice.ingredient_id == ingredient.id
        )
    }
    wanted = {p.unit: p.price_per_unit for p in prices}

    for unit, row in current.items():
        if unit in wanted:
            row.price_per_unit = wanted[unit]
        else:
            db.delete(row)

    for unit, price in wanted.items():
        if unit not in current:
            db.add(
                IngredientPrice(
                    ingredient_id=ingredient.id, unit=unit, price_per_unit=price
                )
            )


def _sync_allergens(
    db: Session, ingredient: Ingredient, requested: list[str]
) -> None:
    wanted = _canonical_categories(db, requested)
    current = {
        a.category: a
        for a in db.query(AllergenCategory).filter(
            AllergenCategory.ingredient_id == ingredient.id
        )
    }

    for category, row in current.items():
        if category not in wanted:
            db.delete(row)

    for category in wanted:
        if category not in current:
            db.add(AllergenCategory(category=category, ingredient_id=ingredient.id))


def _build_responses(db: Session, ingredients: list[Ingredient]) -> list[dict]:
    ids = [i.id for i in ingredients]
    prices_by: dict = defaultdict(list)
    allergens_by: dict = defaultdict(list)

    if ids:
        price_rows = (
            db.query(IngredientPrice)
            .filter(IngredientPrice.ingredient_id.in_(ids))
            .order_by(IngredientPrice.unit)
        )
        for p in price_rows:
            prices_by[p.ingredient_id].append(
                {"unit": p.unit, "price_per_unit": p.price_per_unit}
            )

        allergen_rows = (
            db.query(AllergenCategory)
            .filter(AllergenCategory.ingredient_id.in_(ids))
            .order_by(AllergenCategory.category)
        )
        for a in allergen_rows:
            allergens_by[a.ingredient_id].append(a.category)

    return [
        {
            "id": i.id,
            "name": i.name,
            "food_group": i.food_group_entry.food_group if i.food_group_entry else None,
            "prices": prices_by[i.id],
            "allergen_categories": allergens_by[i.id],
        }
        for i in ingredients
    ]


def _usage(db: Session, ingredient_id: UUID) -> dict[str, int]:
    """Counts rows in every other table that point at this ingredient, by
    reading the foreign keys from the models. No table names hardcoded."""
    usage: dict[str, int] = defaultdict(int)

    for table in Base.metadata.sorted_tables:
        if table.name in _OWNED_TABLES or table is Ingredient.__table__:
            continue
        for fk in table.foreign_keys:
            if fk.column.table is not Ingredient.__table__:
                continue
            count = db.execute(
                select(func.count()).select_from(table).where(fk.parent == ingredient_id)
            ).scalar_one()
            usage[table.name] += count

    return {name: n for name, n in usage.items() if n}


def admin_list_ingredients(db: Session) -> list[dict]:
    ingredients = (
        db.query(Ingredient)
        .options(selectinload(Ingredient.food_group_entry))
        .order_by(func.lower(Ingredient.name))
        .all()
    )
    return _build_responses(db, ingredients)


def admin_list_allergen_categories(db: Session) -> list[str]:
    rows = db.query(AllergenCategory.category).distinct().all()
    return sorted((c for (c,) in rows), key=str.lower)


def admin_create_ingredient(db: Session, data: IngredientCreate) -> dict:
    _ensure_name_free(db, data.name)
    _check_unique_units(data.prices)

    ingredient = Ingredient(name=data.name)

    with _conflict_guard(db):
        db.add(ingredient)
        db.flush()  # assigns ingredient.id
        db.add(
            IngredientFoodGroup(ingredient_id=ingredient.id, food_group=data.food_group)
        )
        _sync_prices(db, ingredient, data.prices)
        _sync_allergens(db, ingredient, data.allergen_categories)

    db.refresh(ingredient)
    return _build_responses(db, [ingredient])[0]


def admin_update_ingredient(
    db: Session, ingredient_id: UUID, data: IngredientUpdate
) -> dict:
    ingredient = _get_or_404(db, ingredient_id)

    if data.prices is not None:
        _check_unique_units(data.prices)

    if data.name is not None and data.name != ingredient.name:
        _ensure_name_free(db, data.name, exclude_id=ingredient.id)

    with _conflict_guard(db):
        if data.name is not None:
            ingredient.name = data.name
        if data.food_group is not None:
            _set_food_group(db, ingredient, data.food_group)
        if data.prices is not None:
            _sync_prices(db, ingredient, data.prices)
        if data.allergen_categories is not None:
            _sync_allergens(db, ingredient, data.allergen_categories)

    db.refresh(ingredient)
    return _build_responses(db, [ingredient])[0]


def admin_delete_ingredient(db: Session, ingredient_id: UUID) -> None:
    ingredient = _get_or_404(db, ingredient_id)

    usage = _usage(db, ingredient.id)
    if usage:
        used_by = ", ".join(
            f"{name.replace('_', ' ')} ({count})" for name, count in sorted(usage.items())
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This ingredient is still used by: {used_by}. Remove those first.",
        )

    try:
        db.query(IngredientPrice).filter(
            IngredientPrice.ingredient_id == ingredient.id
        ).delete(synchronize_session=False)
        db.query(AllergenCategory).filter(
            AllergenCategory.ingredient_id == ingredient.id
        ).delete(synchronize_session=False)
        db.delete(ingredient)  # food group row goes via ON DELETE CASCADE
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This ingredient is still in use, so it cannot be deleted.",
        )