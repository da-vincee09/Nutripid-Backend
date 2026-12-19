"""
Objective 4c (extension) — Day-level nutritional adequacy evaluation.

The meal-level evaluation judges every dish on its own. This script
judges a whole DAY: three plates (breakfast, lunch, dinner), each one
ulam plus a standard rice portion (PLATE_STAPLE_KCAL), so that a heavy
dish and a light dish can balance each other out.

Why every possible day instead of generated plans: the weekly-plan
generator ranks meals by pantry coverage, budget fit, cooking skill and
dislikes. It never looks at nutrition, and the 30 evaluation profiles
have no pantry or budget. So the script scores ALL distinct 3-meal
combinations of the non-staple meals (order does not matter, because
adequacy only depends on totals). It is deterministic: no seed needed.

CRITERIA (fixed before running; do not change them after seeing results):
  - Calories: the day's ulam calories + 3 x PLATE_STAPLE_KCAL must fall
    within the profile's FULL daily requirement +/- DAY_TOLERANCE (10 %).
    The same figure at +/- 20 % (DAY_TOLERANCE_SENSITIVITY, the per-meal
    tolerance) is always reported alongside as a sensitivity check.
  - Food groups: Grow and Glow grams are summed over the day and judged
    with the same ulam bands as a single meal (Go is the rice).
  - Staple meals are excluded (the planner never schedules them).

Limitation to state in the thesis: every day counts equally, whereas the
real generator favours high-scoring meals, so real plans would repeat a
smaller set of meals.

Run from the backend project root, inside the venv:
    python -m scripts.evaluate_day_level_adequacy

Writes: day_level_evaluation_summary.csv (one row per profile)
"""

import csv
from itertools import combinations
from pathlib import Path

from core.database import SessionLocal
from features.meals.models.meal import Meal

# Loads the Ingredient model (and its related models) so SQLAlchemy can link
# the tables; without it the Meal query can fail with "failed to locate a name".
from features.ingredients import repository as _load_ingredient_models  # noqa: F401
from features.nutrition.constants import (
    DAY_TOLERANCE,
    DAY_TOLERANCE_SENSITIVITY,
    MEALS_PER_DAY,
    PLATE_STAPLE_KCAL,
    get_daily_caloric_requirement,
    is_staple_meal,
)
from features.nutrition.service import (
    classify_day_calories,
    compute_food_group_adequate,
    compute_food_group_grams,
    day_plate_kcal,
    proportions_from_grams,
)
from scripts.evaluate_nutrition_adequacy import build_test_profiles


def _pct(count: int, total: int) -> str:
    return f"{count / total:.1%}" if total else "n/a"


def build_days(meal_data: list[tuple[str, float, dict]]) -> list[dict]:
    """
    meal_data: (name, ulam_kcal, grams_by_group) per meal.
    Returns one dict per distinct 3-meal day with the profile-independent
    parts already computed: plate energy and the food-group verdict.
    """
    days = []
    for combo in combinations(range(len(meal_data)), MEALS_PER_DAY):
        picked = [meal_data[i] for i in combo]
        total_grams = {"go": 0, "grow": 0, "glow": 0}
        for _, _, grams in picked:
            for group, value in grams.items():
                total_grams[group] += value
        fg = compute_food_group_adequate(proportions_from_grams(total_grams))
        days.append(
            {
                "meals": tuple(name for name, _, _ in picked),
                "kcal": day_plate_kcal([kcal for _, kcal, _ in picked]),
                "food_group_adequate": fg,
            }
        )
    return days


def evaluate_profile(days: list[dict], daily_kcal: int) -> dict:
    counts = {
        "within_10": 0, "within_20": 0,
        "both_10": 0, "both_20": 0,
        "below_10": 0, "above_10": 0,
        "fg_pass": 0,
    }
    for day in days:
        cal10 = classify_day_calories(day["kcal"], daily_kcal, DAY_TOLERANCE)
        cal20 = classify_day_calories(
            day["kcal"], daily_kcal, DAY_TOLERANCE_SENSITIVITY
        )
        fg = day["food_group_adequate"] is True

        counts["fg_pass"] += fg
        counts["within_10"] += cal10 == "within"
        counts["within_20"] += cal20 == "within"
        counts["below_10"] += cal10 == "below"
        counts["above_10"] += cal10 == "above"
        counts["both_10"] += fg and cal10 == "within"
        counts["both_20"] += fg and cal20 == "within"
    return counts


def run_evaluation():
    db = SessionLocal()
    try:
        meals = [
            m
            for m in db.query(Meal).order_by(Meal.name).all()
            if not is_staple_meal(m.name)
        ]
        no_calories = [m.name for m in meals if m.calories is None]
        meals = [m for m in meals if m.calories is not None]

        meal_data = [
            (m.name, float(m.calories), compute_food_group_grams(db, m))
            for m in meals
        ]
        days = build_days(meal_data)
        evaluable = [d for d in days if d["food_group_adequate"] is not None]
        not_evaluable = len(days) - len(evaluable)

        profiles = build_test_profiles()

        rows = []
        totals = {
            "within_10": 0, "within_20": 0,
            "both_10": 0, "both_20": 0,
            "below_10": 0, "above_10": 0,
            "fg_pass": 0,
        }
        n_profile_days = 0
        for profile in profiles:
            requirement = get_daily_caloric_requirement(
                profile.date_of_birth,
                profile.sex,
                profile.physical_activity_level,
            )
            if not requirement.is_ok:
                continue
            counts = evaluate_profile(evaluable, requirement.daily_kcal)
            n = len(evaluable)
            n_profile_days += n
            for key in totals:
                totals[key] += counts[key]
            rows.append(
                {
                    "profile": profile.label,
                    "daily_kcal": requirement.daily_kcal,
                    "days_evaluated": n,
                    "calories_within_10": counts["within_10"],
                    "calories_within_20": counts["within_20"],
                    "food_groups_adequate": counts["fg_pass"],
                    "adequate_10": counts["both_10"],
                    "adequate_20": counts["both_20"],
                }
            )

        mean_kcal = sum(d["kcal"] for d in evaluable) / len(evaluable)

        print(f"Non-staple meals used: {len(meals)}")
        if no_calories:
            print(f"  Skipped (no calories value): {', '.join(no_calories)}")
        print(
            f"Distinct {MEALS_PER_DAY}-meal days: {len(days)} "
            f"(evaluable: {len(evaluable)}, not evaluable: {not_evaluable})"
        )
        print(
            f"Test cases (profiles x days): {n_profile_days}"
        )
        print(
            f"Average day energy (ulam + {MEALS_PER_DAY} x "
            f"{PLATE_STAPLE_KCAL} kcal rice): {mean_kcal:.0f} kcal"
        )
        print()
        print(
            f"── Primary: calories within daily requirement "
            f"+/-{DAY_TOLERANCE:.0%} ──"
        )
        print(
            f"  Calories within: {totals['within_10']} "
            f"({_pct(totals['within_10'], n_profile_days)})"
        )
        print(
            f"  Calories below:  {totals['below_10']} "
            f"({_pct(totals['below_10'], n_profile_days)})"
        )
        print(
            f"  Calories above:  {totals['above_10']} "
            f"({_pct(totals['above_10'], n_profile_days)})"
        )
        print(
            f"  Food groups adequate: {totals['fg_pass']} "
            f"({_pct(totals['fg_pass'], n_profile_days)})"
        )
        print(
            f"  Meeting both criteria: {totals['both_10']}"
        )
        print(
            f"Day-level adequacy accuracy: "
            f"{_pct(totals['both_10'], n_profile_days)}"
        )
        print()
        print(
            f"── Sensitivity: calories +/-{DAY_TOLERANCE_SENSITIVITY:.0%} ──"
        )
        print(
            f"  Calories within: {totals['within_20']} "
            f"({_pct(totals['within_20'], n_profile_days)})"
        )
        print(
            f"Day-level adequacy accuracy: "
            f"{_pct(totals['both_20'], n_profile_days)}"
        )
        print()
        print("Per profile (adequate days at +/-10% | at +/-20%):")
        for r in rows:
            n = r["days_evaluated"]
            print(
                f"  {r['profile']} ({r['daily_kcal']} kcal): "
                f"{_pct(r['adequate_10'], n)} | {_pct(r['adequate_20'], n)}"
            )

        output_path = Path("day_level_evaluation_summary.csv")
        with output_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

        print()
        print(f"Summary written to {output_path.resolve()}")

    finally:
        db.close()


if __name__ == "__main__":
    run_evaluation()