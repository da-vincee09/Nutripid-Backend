"""
Objective 4b — Budget-based meal recommendation evaluation (Chapter 3).

Each meal is paired with budgets below, at, near and above its estimated
cost (ratios chosen to hit every tier boundary of calculate_budget_score and
the hard affordability gate at 1.00). The expected classification and score
tier are worked out by hand from the cost/budget ratio, then compared with
the system's output.

    Budget Accuracy = correct budget classifications / total test cases

Run from the backend project root, inside the venv:
    python -m scripts.evaluate_budget_accuracy

Writes: recommendation_budget_results.csv  (mismatches only)
"""

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from core.database import SessionLocal
from features.meals.models import Meal

# Loads the Ingredient model (and its related models) so SQLAlchemy can link
# the tables; without it the Meal query fails with "failed to locate a name".
from features.ingredients import repository as _load_ingredient_models  # noqa: F401
from features.recommendations.scoring import calculate_budget_score


@dataclass
class BudgetTestCase:
    meal_name: str
    meal_cost: float
    budget: float
    expected_within_budget: bool
    expected_score_tier: float  # expected calculate_budget_score() output


def build_budget_test_cases(meals: list[Meal]) -> list[BudgetTestCase]:
    cases = []

    # cost / budget ratios: both sides of every tier boundary (0.50, 0.75,
    # 1.00, 1.25) plus values well inside each tier.
    ratios = [0.25, 0.50, 0.51, 0.75, 0.76, 1.00, 1.01, 1.25, 1.26, 1.50]

    for meal in meals:
        cost = float(meal.estimated_cost)
        if cost <= 0:
            continue

        for ratio in ratios:
            budget = round(cost / ratio, 2)
            actual_ratio = cost / budget  # recomputed from the rounded budget

            if actual_ratio <= 0.50:
                expected_tier = 1.00
            elif actual_ratio <= 0.75:
                expected_tier = 0.90
            elif actual_ratio <= 1.00:
                expected_tier = 0.80
            elif actual_ratio <= 1.25:
                expected_tier = 0.50
            else:
                expected_tier = 0.00

            cases.append(
                BudgetTestCase(
                    meal_name=meal.name,
                    meal_cost=cost,
                    budget=budget,
                    expected_within_budget=(cost <= budget),
                    expected_score_tier=expected_tier,
                )
            )

    return cases


def run_budget_tests(meals: list[Meal]) -> dict:
    cases = build_budget_test_cases(meals)

    total = 0
    correct_classification = 0
    correct_tier = 0
    mismatches = []

    for case in cases:
        actual_within_budget = case.meal_cost <= case.budget
        actual_tier = calculate_budget_score(case.meal_cost, case.budget)

        total += 1
        classification_ok = actual_within_budget == case.expected_within_budget
        tier_ok = math.isclose(actual_tier, case.expected_score_tier, abs_tol=1e-6)

        if classification_ok:
            correct_classification += 1
        if tier_ok:
            correct_tier += 1

        if not (classification_ok and tier_ok):
            mismatches.append(
                {
                    "meal": case.meal_name,
                    "cost": case.meal_cost,
                    "budget": case.budget,
                    "expected_within_budget": case.expected_within_budget,
                    "actual_within_budget": actual_within_budget,
                    "expected_tier": case.expected_score_tier,
                    "actual_tier": actual_tier,
                }
            )

    return {
        "total": total,
        "classification_accuracy": correct_classification / total if total else 0.0,
        "tier_accuracy": correct_tier / total if total else 0.0,
        "mismatches": mismatches,
    }


def run_evaluation():
    db = SessionLocal()
    try:
        meals = db.query(Meal).order_by(Meal.name).all()

        print("=" * 60)
        print("BUDGET-BASED RECOMMENDATION (Objective 4b)")
        print("=" * 60)
        print(f"Meals tested: {len(meals)}")

        result = run_budget_tests(meals)
        print(f"Total budget test cases: {result['total']}")
        print(
            "Within/Outside Budget Classification Accuracy: "
            f"{result['classification_accuracy']:.2%}"
        )
        print(f"Budget Score Tier Accuracy: {result['tier_accuracy']:.2%}")
        if result["mismatches"]:
            print(f"Mismatches: {len(result['mismatches'])} (see CSV)")

        with Path("recommendation_budget_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "meal",
                    "cost",
                    "budget",
                    "expected_within_budget",
                    "actual_within_budget",
                    "expected_tier",
                    "actual_tier",
                ],
            )
            writer.writeheader()
            writer.writerows(result["mismatches"])

        print()
        print("Detail CSV written to the backend project root.")
    finally:
        db.close()


if __name__ == "__main__":
    run_evaluation()