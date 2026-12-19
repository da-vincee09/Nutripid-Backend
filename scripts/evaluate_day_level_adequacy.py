"""
Objective 4c (extension) — Day-level nutritional adequacy evaluation.

Judges a whole DAY: three plates (breakfast, lunch, dinner). Every distinct
3-meal combination of the non-staple meals is scored (order does not matter,
adequacy depends only on totals), so the run is deterministic.

TWO PORTION MODES
  default   FIXED plate: each plate = 1 serving of the ulam + PLATE_STAPLE_KCAL
            (about 1.5 cups rice). This is the original supplementary run.
  --portion RECOMMENDED portion: each plate gets the portion the app
            recommends for that profile (1-2 servings of the dish, 1-3 cups
            of rice, compute_recommended_portion). The day's energy is the
            sum of those plates; Grow/Glow grams are weighted by servings.

OTHER FLAGS
  --target  only the 6 target profiles (age 19-29, 2 sexes x 3 activity)
  --base    required ingredients only (optional add-ons left out)

CRITERIA (fixed before running; do not change after seeing results):
  - Calories: day energy within the profile's FULL daily requirement
    +/- DAY_TOLERANCE (10 %, primary). +/- 20 % (DAY_TOLERANCE_SENSITIVITY)
    is always reported alongside. In --portion mode the per-plate tolerance
    is PORTION_TOLERANCE (10 %) for the primary run and
    PORTION_TOLERANCE_SENSITIVITY (20 %) for the sensitivity run.
  - Food groups: Grow and Glow grams summed over the day, judged with the
    same ulam bands as a single meal (Go is the rice).
  - Staple meals are excluded.

Limitations to state in the thesis:
  - Every day counts equally, whereas the real generator favours
    high-scoring meals, so real plans repeat a smaller set of meals.
  - In --portion mode each plate is sized to about a third of the daily
    requirement, so the calorie check passes largely by design wherever the
    portion caps allow; the food-group balance and the dishes that cannot
    reach the band carry the evidence.
  - Stored calories do not include optional add-ons.

Run from the backend project root, inside the venv:
    python -m scripts.evaluate_day_level_adequacy
    python -m scripts.evaluate_day_level_adequacy --portion --target
    python -m scripts.evaluate_day_level_adequacy --portion --target --base

Writes: day_level_evaluation_summary[_portion][_target][_base].csv
"""

import csv
import sys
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
    PORTION_TOLERANCE,
    PORTION_TOLERANCE_SENSITIVITY,
    get_daily_caloric_requirement,
    is_staple_meal,
)
from features.nutrition.service import (
    classify_day_calories,
    compute_food_group_adequate,
    compute_food_group_grams,
    compute_recommended_portion,
    day_plate_kcal,
    proportions_from_grams,
)
from scripts.evaluate_nutrition_adequacy import (
    build_target_profiles,
    build_test_profiles,
)

_KEYS = (
    "within_10", "within_20", "both_10", "both_20",
    "below_10", "above_10", "fg_pass",
)


def _pct(count: int, total: int) -> str:
    return f"{count / total:.1%}" if total else "n/a"


# ── Fixed plate (original supplementary run) ────────────────────────────

def build_days(meal_data: list[tuple[str, float, dict]]) -> list[dict]:
    """One dict per distinct 3-meal day: plate energy + food-group verdict
    (both independent of the profile)."""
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


def evaluate_profile_fixed(days: list[dict], daily_kcal: int) -> dict:
    counts = {k: 0 for k in _KEYS}
    counts["n"] = len(days)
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


# ── Recommended portion ─────────────────────────────────────────────────

def evaluate_profile_portion(meals, grams_list, profile, daily_kcal) -> dict:
    """
    Every plate uses the portion recommended for this profile. The primary
    run uses +/-10 % per plate and per day; the sensitivity run uses +/-20 %
    for both. If a dish cannot reach the plate band, its closest portion is
    used (never a made-up fit), so the day shows it as below/above.
    """
    counts = {k: 0 for k in _KEYS}
    counts["n"] = 0

    for key, plate_tol, day_tol in (
        ("10", PORTION_TOLERANCE, DAY_TOLERANCE),
        ("20", PORTION_TOLERANCE_SENSITIVITY, DAY_TOLERANCE_SENSITIVITY),
    ):
        plates = []  # (servings, plate kcal) per meal
        for m in meals:
            p = compute_recommended_portion(m, profile, plate_tol)
            plates.append((p["servings"], p["plate_kcal"]))

        for combo in combinations(range(len(meals)), MEALS_PER_DAY):
            grams = {"go": 0.0, "grow": 0.0, "glow": 0.0}
            kcal = 0.0
            for i in combo:
                servings, plate_kcal = plates[i]
                kcal += plate_kcal
                for group, value in grams_list[i].items():
                    grams[group] += servings * value
            fg = compute_food_group_adequate(proportions_from_grams(grams))
            if fg is None:  # not evaluable (no Grow/Glow mass)
                continue

            cal = classify_day_calories(kcal, daily_kcal, day_tol)
            if key == "10":
                counts["n"] += 1
                counts["fg_pass"] += fg
                counts["within_10"] += cal == "within"
                counts["below_10"] += cal == "below"
                counts["above_10"] += cal == "above"
                counts["both_10"] += fg and cal == "within"
            else:
                counts["within_20"] += cal == "within"
                counts["both_20"] += fg and cal == "within"
    return counts


def run_evaluation():
    portion_mode = "--portion" in sys.argv
    target_only = "--target" in sys.argv
    include_optional = "--base" not in sys.argv

    db = SessionLocal()
    try:
        meals = [
            m
            for m in db.query(Meal).order_by(Meal.name).all()
            if not is_staple_meal(m.name)
        ]
        no_calories = [m.name for m in meals if m.calories is None]
        meals = [m for m in meals if m.calories is not None]

        grams_list = [
            {
                g: float(v)
                for g, v in compute_food_group_grams(
                    db, m, include_optional=include_optional
                ).items()
            }
            for m in meals
        ]

        profiles = build_target_profiles() if target_only else build_test_profiles()

        days = evaluable = None
        mean_kcal = None
        if not portion_mode:
            meal_data = [
                (m.name, float(m.calories), g) for m, g in zip(meals, grams_list)
            ]
            days = build_days(meal_data)
            evaluable = [d for d in days if d["food_group_adequate"] is not None]
            mean_kcal = sum(d["kcal"] for d in evaluable) / len(evaluable)

        rows = []
        totals = {k: 0 for k in _KEYS}
        n_profile_days = 0
        for profile in profiles:
            requirement = get_daily_caloric_requirement(
                profile.date_of_birth,
                profile.sex,
                profile.physical_activity_level,
            )
            if not requirement.is_ok:
                continue

            if portion_mode:
                counts = evaluate_profile_portion(
                    meals, grams_list, profile, requirement.daily_kcal
                )
            else:
                counts = evaluate_profile_fixed(evaluable, requirement.daily_kcal)

            n_profile_days += counts["n"]
            for key in _KEYS:
                totals[key] += counts[key]
            rows.append(
                {
                    "profile": profile.label,
                    "daily_kcal": requirement.daily_kcal,
                    "days_evaluated": counts["n"],
                    "calories_within_10": counts["within_10"],
                    "calories_within_20": counts["within_20"],
                    "food_groups_adequate": counts["fg_pass"],
                    "adequate_10": counts["both_10"],
                    "adequate_20": counts["both_20"],
                }
            )

        print(
            "Portion: "
            + (
                "RECOMMENDED per profile (1-2 servings, 1-3 cups rice)"
                if portion_mode
                else f"FIXED (1 serving + {PLATE_STAPLE_KCAL} kcal rice)"
            )
        )
        print(
            "Ingredients: "
            + (
                "all (add-ons count)"
                if include_optional
                else "BASE (required only)"
            )
        )
        print(
            f"Profiles: {len(profiles)} "
            f"({'target users 19-29' if target_only else 'all 5 age brackets'})"
        )
        print(f"Non-staple meals used: {len(meals)}")
        if no_calories:
            print(f"  Skipped (no calories value): {', '.join(no_calories)}")
        print(f"Test cases (profiles x days): {n_profile_days}")
        if mean_kcal is not None:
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
        print(f"  Meeting both criteria: {totals['both_10']}")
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

        suffix = (
            ("_portion" if portion_mode else "")
            + ("_target" if target_only else "")
            + ("" if include_optional else "_base")
        )
        output_path = Path(f"day_level_evaluation_summary{suffix}.csv")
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