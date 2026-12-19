from sqlalchemy.orm import Session
from decimal import Decimal
from features.meals.models import Meal
from features.pantry.models import PantryItem
from features.recommendations.utils import normalize_ingredient
from features.recommendations.tfidf import MealTfidfEngine
from features.recommendations.rules import (
    adapt_meal,
    get_effective_available_ingredients,
)
from features.recommendations.scoring import (
    calculate_budget_score,
    calculate_skill_score,
    calculate_allergy_score,
    calculate_disliked_ingredient_score,
    calculate_hybrid_score,
)
from features.ingredients.repository import (
    resolve_allergy_ingredients,
    resolve_disliked_ingredients,
)
from features.profiles.models.profile import Profile
from features.nutrition.service import compute_nutritional_adequacy


def get_recommendation_data(db: Session, profile_id):
    meals = db.query(Meal).all()

    pantry_items = (
        db.query(PantryItem)
        .filter(PantryItem.profile_id == profile_id)
        .all()
    )

    return meals, pantry_items


def get_available_ingredients(
    pantry_items,
) -> dict[str, dict[str, Decimal]]:
    available: dict[str, dict[str, Decimal]] = {}

    for item in pantry_items:
        name = normalize_ingredient(item.ingredient)
        unit = item.unit.strip().lower()

        available.setdefault(name, {})
        available[name][unit] = (
            available[name].get(unit, Decimal("0")) + item.quantity
        )

    return available


def calculate_meal_coverage(
    db: Session,
    profile_id,
    sort_by: str = "score",
):
    profile = (
        db.query(Profile)
        .filter(Profile.id == profile_id)
        .first()
    )

    if profile is None:
        return []

    meals, pantry_items = get_recommendation_data(
        db,
        profile_id,
    )

    if not meals:
        return []

    available_ingredients = get_available_ingredients(
        pantry_items
    )

    # Turn the profile's allergy and dislike entries into actual
    # ingredient names ONCE, outside the loop, since they don't change
    # from meal to meal.
    allergy_ingredients = resolve_allergy_ingredients(
        db,
        [allergy.allergy for allergy in profile.food_allergies],
    )

    disliked_ingredients = resolve_disliked_ingredients(
        db,
        [disliked.ingredient for disliked in profile.disliked_ingredients],
    )

    engine = MealTfidfEngine()
    engine.fit(meals)

    recommendations = []

    for index, meal in enumerate(meals):

        meal_ingredients = [
            ingredient.ingredient
            for ingredient in meal.ingredients
        ]

        # 1. Allergen exclusion: hard rule, applied before any scoring.
        #    A meal containing an allergen is never recommended, so
        #    allergies are NOT a component of the hybrid score.
        if calculate_allergy_score(
            meal_ingredients,
            allergy_ingredients,
        ) == 0.0:
            continue

        # 2. Affordability gate: hard requirement, independent of
        #    pantry match. A meal the user can't afford is never
        #    recommended, no matter how well it adapts from pantry.
        is_affordable = float(meal.estimated_cost) <= float(profile.budget_per_meal)

        if not is_affordable:
            continue

        # 3. Determine pantry adaptation. It no longer gates inclusion,
        #    only informs tiering/display (see sort step below).
        adaptation = adapt_meal(
            db,
            meal.ingredients,
            available_ingredients,
        )

        # 4. Calculate effective ingredients after substitutions.
        effective_ingredients = (
            get_effective_available_ingredients(
                db,
                meal.ingredients,
                available_ingredients,
            )
        )

        # 5. Calculate pantry ingredient coverage.
        coverage = (
            engine.calculate_weighted_ingredient_coverage(
                index,
                effective_ingredients,
            )
        )

        # 6. Calculate individual scores.
        budget_score = calculate_budget_score(
            float(meal.estimated_cost),
            float(profile.budget_per_meal),
        )

        skill_score = calculate_skill_score(
            profile.cooking_skill_level,
            meal.difficulty,
        )

        disliked_score = (
            calculate_disliked_ingredient_score(
                meal_ingredients,
                disliked_ingredients,
            )
        )

        # 7. Calculate final hybrid score
        #    (coverage 37.5%, budget 37.5%, skill 12.5%, dislikes 12.5%).
        hybrid_score = calculate_hybrid_score(
            float(coverage),
            budget_score,
            skill_score,
            disliked_score,
        )

        # 8. Nutritional adequacy, computed against this same
        #    profile, so the recommendation card can show a
        #    "nutritionally balanced" badge without a second call.
        nutrition = compute_nutritional_adequacy(
            db, meal, profile, include_optional=False
        )

        recommendations.append(
            {
                "meal": meal,
                "coverage": coverage,
                "budget_score": budget_score,
                "skill_score": skill_score,
                "disliked_score": disliked_score,
                "hybrid_score": hybrid_score,
                "adaptation": adaptation,
                "nutrition": nutrition,
            }
        )

    if sort_by == "cost":
        recommendations.sort(
            key=lambda item: (
                item["meal"].estimated_cost,
                -item["hybrid_score"],
            )
        )
    else:
        # Default "score" sort: tier good pantry match ("adapt")
        # ahead of "fallback" (everything here is already affordable),
        # then hybrid score breaks ties within each tier.
        recommendations.sort(
            key=lambda item: (
                item["adaptation"]["decision"] != "adapt",
                -item["hybrid_score"],
            )
        )

    return recommendations