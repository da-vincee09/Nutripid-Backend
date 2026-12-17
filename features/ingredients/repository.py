import re
from decimal import Decimal

from sqlalchemy.orm import Session

from features.ingredients.constants import STANDARD_ALLERGENS, STANDARD_DISLIKES
from features.ingredients.models.allergen_category import AllergenCategory
from features.ingredients.models.ingredient import Ingredient
from features.ingredients.models.unit_conversion import UnitConversion
from features.meals.models.meal_ingredient import MealIngredient


def get_or_create_ingredient(db: Session, name: str) -> Ingredient:
    """
    Looks up an Ingredient by name (case/whitespace-insensitive) and
    returns it, creating a new row if none exists. Used wherever a
    user-facing feature accepts free-text ingredient names that aren't
    guaranteed to already exist in the seeded meal vocabulary.
    """
    normalized = name.strip()

    existing = (
        db.query(Ingredient)
        .filter(Ingredient.name.ilike(normalized))
        .first()
    )
    if existing is not None:
        return existing

    ingredient = Ingredient(name=normalized)
    db.add(ingredient)
    db.flush()  # populate ingredient.id without committing the outer transaction
    return ingredient


def expand_allergen_categories(db: Session, categories: list[str]) -> set[str]:
    """
    Expands a list of allergy category names (e.g. "Shellfish", "Eggs")
    into the actual set of ingredient names that fall under them, via
    the allergen_categories mapping table. A category with no mapped
    ingredients simply contributes nothing.
    """
    if not categories:
        return set()

    rows = (
        db.query(Ingredient.name)
        .join(AllergenCategory, AllergenCategory.ingredient_id == Ingredient.id)
        .filter(AllergenCategory.category.in_(categories))
        .all()
    )

    return {name for (name,) in rows}


def convert_quantity(
    db: Session,
    quantity: Decimal,
    from_unit: str,
    to_unit: str,
) -> Decimal | None:
    """
    Converts `quantity` from from_unit to to_unit, or returns None if
    no conversion path exists (e.g. count-based units like pcs/cloves,
    or an unrecognized unit). Same-unit is a trivial no-op conversion.
    """
    from_unit = from_unit.strip().lower()
    to_unit = to_unit.strip().lower()

    if from_unit == to_unit:
        return quantity

    conversion = (
        db.query(UnitConversion)
        .filter(
            UnitConversion.from_unit == from_unit,
            UnitConversion.to_unit == to_unit,
        )
        .first()
    )

    if conversion is None:
        return None

    return quantity * conversion.factor


# ---------------------------------------------------------------------
# Text matching for allergies and dislikes
# ---------------------------------------------------------------------
_WORD = re.compile(r"[^\W_]+")


def _singular(token: str) -> str:
    if len(token) > 4 and token.endswith("oes"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokens(text: str) -> list[str]:
    return [_singular(word) for word in _WORD.findall(text.lower())]


def _key(text: str) -> str:
    return " ".join(_tokens(text))


def _plain(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def _category_keys(category: str) -> set[str]:
    # "Milk/Dairy" -> {"milk dairy", "milk", "dairy"}
    # "Tree Nut (Coconut)" -> {"tree nut coconut", "tree nut", "coconut"}
    keys = {_key(category)}
    keys.update(_key(part) for part in re.split(r"[/()]", category))
    keys.discard("")
    return keys


def resolve_allergy_ingredients(db: Session, allergies: list[str]) -> set[str]:
    """
    Turns a profile's saved allergy entries into the set of ingredient names
    to exclude. Each entry can be:
      - an allergen category (case, plurals and "A/B" or "A (B)" forms ignored)
      - an ingredient name, or any word of one ("peanut" also catches
        peanut_butter)
    Entries that match nothing are ignored, and start working as soon as a
    matching ingredient or category is added.
    """
    wanted = {_key(entry) for entry in allergies if entry and entry.strip()}
    wanted.discard("")

    if not wanted:
        return set()

    resolved: set[str] = set()

    rows = (
        db.query(AllergenCategory.category, Ingredient.name)
        .join(Ingredient, AllergenCategory.ingredient_id == Ingredient.id)
        .all()
    )
    for category, ingredient_name in rows:
        if _category_keys(category) & wanted:
            resolved.add(ingredient_name)

    wanted_words = [set(key.split()) for key in wanted]
    for (ingredient_name,) in db.query(Ingredient.name).all():
        words = set(_tokens(ingredient_name))
        if any(entry_words <= words for entry_words in wanted_words):
            resolved.add(ingredient_name)

    return resolved


def resolve_disliked_ingredients(db: Session, dislikes: list[str]) -> set[str]:
    """
    Ingredient names matching any dislike. "Bitter Melon (Ampalaya)"
    matches either name.
    """
    wanted = [
        set(key.split())
        for entry in dislikes
        for key in _category_keys(entry)
    ]

    if not wanted:
        return set()

    return {
        name
        for (name,) in db.query(Ingredient.name).all()
        if any(words <= set(_tokens(name)) for words in wanted)
    }


# ---------------------------------------------------------------------
# Suggestions for the "add another" text fields
# ---------------------------------------------------------------------
def _search_terms(
    db: Session,
    search: str,
    standard: list[str],
    resolve,
    limit: int = 8,
) -> dict:
    """Suggestions for a free-text field, plus how many ingredients used
    in meals the typed text matches right now."""
    needle = _plain(search)

    if not needle:
        return {"suggestions": [], "matched_ingredients": 0}

    meal_names = {
        name
        for (name,) in db.query(Ingredient.name)
        .join(MealIngredient, MealIngredient.ingredient_id == Ingredient.id)
        .distinct()
        .all()
    }

    candidates = list(standard) + [_plain(name).title() for name in meal_names]

    seen: set[str] = set()
    matches: list[str] = []
    for label in candidates:
        key = _key(label)
        if key in seen or needle not in _plain(label):
            continue
        seen.add(key)
        matches.append(label)

    matches.sort(key=lambda label: (not _plain(label).startswith(needle), len(label), label))

    return {
        "suggestions": matches[:limit],
        "matched_ingredients": len(resolve(db, [search]) & meal_names),
    }


def search_allergy_terms(db: Session, search: str) -> dict:
    return _search_terms(db, search, STANDARD_ALLERGENS, resolve_allergy_ingredients)


def search_dislike_terms(db: Session, search: str) -> dict:
    return _search_terms(db, search, STANDARD_DISLIKES, resolve_disliked_ingredients)