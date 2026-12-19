"""
Objective 4a: Ingredient-matching evaluation (Chapter 3 methodology).

Two checks, both computed against expectations that are fixed BEFORE the
algorithm runs:

  A. Ingredient-Matching Accuracy: for every meal and every pantry scenario
     (complete-match, partial-match, limited-ingredient, no-match), compare
     adapt_meal()'s per-ingredient label with the label the tester knows is
     correct by construction.
         accuracy = correct classifications / total classifications

  B. TF-IDF check: the Methodology states the TF-IDF weights were "checked
     against manual calculations". The weighted ingredient coverage of every
     case is recomputed here from scratch (TF = count / total ingredients,
     IDF = log(total recipes / recipes containing the ingredient),
     coverage = matched weight / total weight) and compared with
     MealTfidfEngine.

Rules this script follows:
  - A recipe's ingredient list for TF-IDF consists of its REQUIRED
    ingredients. Optional ingredients (add-ons) are excluded, both from the
    term weights and from the recipe counts. This is the same rule
    MealTfidfEngine uses.
  - The scenarios are deterministic: ingredients are put in a fixed order
    (required first, then alphabetical), so "the first half" and "the first
    ingredient" are the same on every run.

Run from the backend project root, inside the venv:
    python -m scripts.evaluate_ingredient_matching

Writes: recommendation_ingredient_matching_results.csv  (mismatches only)
        recommendation_tfidf_check_results.csv          (mismatches only)
"""

import csv
import math
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from core.database import SessionLocal
from features.meals.models import Meal
from features.recommendations.rules import adapt_meal
from features.recommendations.tfidf import MealTfidfEngine
from features.recommendations.utils import normalize_ingredient


# ═══════════════════════════════════════════════════════════════════
# A. Ingredient-matching accuracy
# ═══════════════════════════════════════════════════════════════════

@dataclass
class IngredientMatchCase:
    meal_name: str
    scenario: str  # complete-match | partial-match | limited-ingredient | no-match
    available_ingredients: dict[str, dict[str, Decimal]]
    expected_labels: dict[str, str]  # ingredient name -> expected action


def _expected_label_for_missing(ingredient) -> str:
    """
    Expected label for a required ingredient NOT placed in the synthetic
    pantry and with no substitute placed in the pantry either. Optional
    ingredients are expected to be omitted; required ingredients are
    expected to be unavailable.

    Assumption: the synthetic pantries never coincidentally contain another
    of the SAME meal's ingredients that is a registered substitute for this
    one. Flag any mismatch in the results CSV for manual review.
    """
    return "omit" if ingredient.is_optional else "unavailable"


def build_ingredient_matching_cases(meals: list[Meal]) -> list[IngredientMatchCase]:
    cases = []

    for meal in meals:
        # Fixed order: required ingredients first, then alphabetical. The
        # database does not guarantee an order, so without this the
        # partial and limited scenarios could change between runs.
        ingredients = sorted(
            meal.ingredients, key=lambda i: (i.is_optional, i.ingredient)
        )
        n = len(ingredients)
        if n == 0:
            continue

        half = max(1, n // 2)

        scenarios = {
            "complete-match": ingredients,          # every ingredient in pantry
            "partial-match": ingredients[:half],    # first half in pantry
            "limited-ingredient": ingredients[:1],  # only the first ingredient
            "no-match": [],                         # nothing in pantry
        }

        for scenario_name, included in scenarios.items():
            pantry: dict[str, dict[str, Decimal]] = {}
            expected: dict[str, str] = {}

            included_ids = {id(i) for i in included}

            for ingredient in ingredients:
                name = normalize_ingredient(ingredient.ingredient)
                unit = ingredient.unit.strip().lower()

                if id(ingredient) in included_ids:
                    # Placed at exactly the required quantity: expected "retain".
                    pantry.setdefault(name, {})
                    pantry[name][unit] = ingredient.quantity
                    expected[ingredient.ingredient] = "retain"
                else:
                    expected[ingredient.ingredient] = _expected_label_for_missing(
                        ingredient
                    )

            cases.append(
                IngredientMatchCase(
                    meal_name=meal.name,
                    scenario=scenario_name,
                    available_ingredients=pantry,
                    expected_labels=expected,
                )
            )

    return cases


def run_ingredient_matching_tests(
    db: Session, meals: list[Meal], cases: list[IngredientMatchCase]
) -> dict:
    meals_by_name = {m.name: m for m in meals}

    total = 0
    correct = 0
    mismatches = []

    for case in cases:
        meal = meals_by_name[case.meal_name]
        result = adapt_meal(db, meal.ingredients, case.available_ingredients)

        actual_by_name = {
            item["ingredient"]: item["action"] for item in result["ingredients"]
        }

        for ingredient_name, expected_action in case.expected_labels.items():
            actual_action = actual_by_name.get(ingredient_name)
            total += 1
            if actual_action == expected_action:
                correct += 1
            else:
                mismatches.append(
                    {
                        "meal": case.meal_name,
                        "scenario": case.scenario,
                        "ingredient": ingredient_name,
                        "expected": expected_action,
                        "actual": actual_action,
                    }
                )

    return {
        "total": total,
        "correct": correct,
        "accuracy": correct / total if total else 0.0,
        "mismatches": mismatches,
    }


# ═══════════════════════════════════════════════════════════════════
# B. TF-IDF weighted coverage vs. a from-scratch manual calculation
# ═══════════════════════════════════════════════════════════════════

def _norm(value: str) -> str:
    # Re-implemented on purpose (same rule as normalize_ingredient):
    # lowercase, collapse spaces, join words with "_".
    return "_".join(value.strip().lower().split())


def manual_weighted_coverage(
    all_recipes: list[list[str]], recipe_index: int, available: set[str]
) -> float:
    """
    Chapter 3 formulas, written out directly:
        TF  = occurrences of the ingredient in the recipe / ingredients in recipe
        IDF = log(total recipes / recipes containing the ingredient)
        coverage = sum(TF-IDF of available ingredients) / sum(TF-IDF of all)

    all_recipes holds each recipe's REQUIRED ingredients only.
    """
    n_recipes = len(all_recipes)
    recipe = all_recipes[recipe_index]
    if not recipe:
        return 0.0

    recipes_containing = {}
    for tokens in all_recipes:
        for token in set(tokens):
            recipes_containing[token] = recipes_containing.get(token, 0) + 1

    total_weight = 0.0
    matched_weight = 0.0
    for token in set(recipe):
        tf = recipe.count(token) / len(recipe)
        idf = math.log(n_recipes / recipes_containing[token])
        weight = tf * idf
        total_weight += weight
        if token in available:
            matched_weight += weight

    return matched_weight / total_weight if total_weight else 0.0


def run_tfidf_checks(meals: list[Meal], cases: list[IngredientMatchCase]) -> dict:
    engine = MealTfidfEngine()
    engine.fit(meals)

    # Required ingredients only, the same rule the engine uses.
    all_recipes = [
        [_norm(i.ingredient) for i in meal.ingredients if not i.is_optional]
        for meal in meals
    ]
    index_by_name = {meal.name: idx for idx, meal in enumerate(meals)}

    total = 0
    correct = 0
    mismatches = []

    for case in cases:
        idx = index_by_name[case.meal_name]
        # Ingredients placed in the synthetic pantry for this scenario.
        available = set(case.available_ingredients)

        expected = manual_weighted_coverage(all_recipes, idx, available)
        actual = engine.calculate_weighted_ingredient_coverage(idx, available)

        total += 1
        if math.isclose(expected, actual, abs_tol=1e-9):
            correct += 1
        else:
            mismatches.append(
                {
                    "meal": case.meal_name,
                    "scenario": case.scenario,
                    "manual_coverage": expected,
                    "engine_coverage": actual,
                }
            )

    return {
        "total": total,
        "correct": correct,
        "accuracy": correct / total if total else 0.0,
        "mismatches": mismatches,
    }


# ═══════════════════════════════════════════════════════════════════
# Runner
# ═══════════════════════════════════════════════════════════════════

def run_evaluation():
    db = SessionLocal()
    try:
        meals = db.query(Meal).order_by(Meal.name).all()
        cases = build_ingredient_matching_cases(meals)

        print("=" * 60)
        print("INGREDIENT MATCHING (Objective 4a)")
        print("=" * 60)
        print(f"Meals tested: {len(meals)}")
        print(f"Scenarios tested: {len(cases)}")

        matching = run_ingredient_matching_tests(db, meals, cases)
        print()
        print(f"Total ingredient classifications tested: {matching['total']}")
        print(f"Correct: {matching['correct']}")
        print(f"Ingredient-Matching Accuracy: {matching['accuracy']:.2%}")
        if matching["mismatches"]:
            print(f"Mismatches: {len(matching['mismatches'])} (see CSV)")

        tfidf = run_tfidf_checks(meals, cases)
        print()
        print(f"TF-IDF coverage cases checked against manual calculation: {tfidf['total']}")
        print(f"Matching manual calculation: {tfidf['correct']}")
        print(f"TF-IDF Check Accuracy: {tfidf['accuracy']:.2%}")
        if tfidf["mismatches"]:
            print(f"Mismatches: {len(tfidf['mismatches'])} (see CSV)")

        output_dir = Path(".")

        with (output_dir / "recommendation_ingredient_matching_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as f:
            writer = csv.DictWriter(
                f, fieldnames=["meal", "scenario", "ingredient", "expected", "actual"]
            )
            writer.writeheader()
            writer.writerows(matching["mismatches"])

        with (output_dir / "recommendation_tfidf_check_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["meal", "scenario", "manual_coverage", "engine_coverage"],
            )
            writer.writeheader()
            writer.writerows(tfidf["mismatches"])

        print()
        print("Detail CSVs written to the backend project root.")
    finally:
        db.close()


if __name__ == "__main__":
    run_evaluation()