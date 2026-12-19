"""
Objective 4c: Nutritional adequacy evaluation (Chapter 3 methodology).

Builds a (age bracket, sex, activity level) x meal test matrix (5 brackets x
2 sexes x 3 activity levels = 30 profiles, or the 6 target profiles aged
19-29 with --target), runs the real nutritional adequacy computation for
every combination, and reports the accuracy figures used in the results
chapter.

Three views are reported side by side:

ULAM-ONLY (the app's original verdict). A case is adequate when the meal
meets BOTH checks:
  - calories within the +/-20% band around the profile's per-meal target
    (PDRI energy scaled by activity level, divided by 3, x 0.67 because the
    Go-food staple covers the other 33%), and
  - Grow/Glow food-group proportions within the adapted Pinggang Pinoy bands.

PLATE-LEVEL, FIXED RICE (ulam + about 1.5 cups cooked rice,
PLATE_STAPLE_KCAL). A case is adequate when:
  - ulam calories + PLATE_STAPLE_KCAL fall within the +/-20% band around the
    FULL per-meal target (daily energy / 3, no 0.67 scaling), and
  - the same ulam Grow/Glow food-group check passes.

RECOMMENDED PORTION (1-2 servings of the dish + 1-3 cups of rice, chosen per
profile by compute_recommended_portion). A case is adequate when:
  - the recommended plate falls within +/-10% of the per-meal target
    (PORTION_TOLERANCE, primary) or +/-20% (PORTION_TOLERANCE_SENSITIVITY,
    sensitivity), and
  - the same ulam Grow/Glow food-group check passes.
  Because the plate is sized to the target, the calorie part passes largely
  by design wherever the portion caps allow it; dishes that no allowed
  portion can fix are listed at the end.

Flags:
  --base     required ingredients only, optional add-ons are left out
             (default: every ingredient counts, "as recommended" view)
  --target   only the 6 target profiles (age 19-29, 2 sexes x 3 activity
             levels) instead of all 30

Meal calories are per 1 serving. Staple meals and meals with unclassifiable
or unmeasurable ingredients are reported as not applicable and are excluded
from the accuracy denominator (not counted as pass or fail). Stored calories
do not include optional add-ons.

Run from the backend project root, inside the venv:
    python -m scripts.evaluate_nutrition_adequacy
    python -m scripts.evaluate_nutrition_adequacy --base
    python -m scripts.evaluate_nutrition_adequacy --target
    python -m scripts.evaluate_nutrition_adequacy --target --base

Writes: nutrition_evaluation_results[_target][_base].csv
"""

import csv
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.database import SessionLocal
from features.meals.models.meal import Meal

# Loads the Ingredient model (and its related models) so SQLAlchemy can link
# the tables; without it the Meal query can fail with "failed to locate a name".
from features.ingredients import repository as _load_ingredient_models  # noqa: F401
from features.nutrition.constants import PORTION_TOLERANCE_SENSITIVITY
from features.nutrition.service import (
    compute_nutritional_adequacy,
    compute_recommended_portion,
)


@dataclass
class EvalProfile:
    """
    Minimal stand-in for a Profile row. compute_caloric_adequacy only
    reads date_of_birth/sex/physical_activity_level, so a lightweight
    object is enough. There is no need to persist real Profile rows.
    """
    label: str  # human-readable, for the CSV/report
    date_of_birth: date
    sex: str
    physical_activity_level: str


# Representative age used per PDRI bracket (roughly bracket midpoint).
# The exact day-of-birth doesn't matter, only that calculate_age()
# lands back in the intended bracket.
_AGE_BRACKET_REPRESENTATIVE_AGE = {
    "19-29": 24,
    "30-49": 40,
    "50-59": 55,
    "60-69": 65,
    "70+": 75,
}

_SEXES = ["male", "female"]
_ACTIVITY_LEVELS = ["sedentary", "moderately_active", "active"]


def _years_ago(today: date, years: int) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # Feb 29 -> non-leap year
        return today.replace(year=today.year - years, day=28)


def build_test_profiles() -> list[EvalProfile]:
    today = date.today()
    profiles = []
    for bracket, age in _AGE_BRACKET_REPRESENTATIVE_AGE.items():
        dob = _years_ago(today, age)
        for sex in _SEXES:
            for activity in _ACTIVITY_LEVELS:
                profiles.append(
                    EvalProfile(
                        label=f"{sex}-{bracket}-{activity}",
                        date_of_birth=dob,
                        sex=sex,
                        physical_activity_level=activity,
                    )
                )
    return profiles


def build_target_profiles() -> list[EvalProfile]:
    """The 6 profiles of the primary target users: age 19-29
    (2 sexes x 3 activity levels), i.e. dormers and students."""
    return [p for p in build_test_profiles() if "-19-29-" in p.label]


def _pct(count: int, total: int) -> str:
    return f"{count / total:.1%}" if total else "n/a"


def run_evaluation():
    # Base view = required ingredients only (run with --base).
    include_optional = "--base" not in sys.argv
    target_only = "--target" in sys.argv
    mode_label = (
        "WITH add-ons (all ingredients count)"
        if include_optional
        else "BASE (required ingredients only)"
    )

    db = SessionLocal()
    try:
        meals = db.query(Meal).order_by(Meal.name).all()
        profiles = (
            build_target_profiles() if target_only else build_test_profiles()
        )

        print(f"Mode: {mode_label}")
        print(
            f"Profiles: {len(profiles)} "
            f"({'target users 19-29' if target_only else 'all 5 age brackets'})"
        )
        print()

        results = []
        for profile in profiles:
            for meal in meals:
                outcome = compute_nutritional_adequacy(
                    db, meal, profile, include_optional=include_optional
                )

                # Sensitivity: the same recommended-portion rule at +/-20%.
                fg = outcome["food_group_adequate"]
                if outcome["is_staple"] or fg is None:
                    portion_ok_20 = None
                else:
                    p20 = compute_recommended_portion(
                        meal, profile, PORTION_TOLERANCE_SENSITIVITY
                    )
                    portion_ok_20 = (
                        None
                        if p20 is None
                        else (p20["caloric_adequacy"] == "within" and fg)
                    )

                results.append(
                    {
                        "profile": profile.label,
                        "meal": meal.name,
                        "meal_calories": meal.calories,
                        "is_staple": outcome["is_staple"],
                        "caloric_adequacy": outcome["caloric_adequacy"],
                        "food_group_proportions": outcome[
                            "food_group_proportions"
                        ],
                        "food_group_adequate": outcome["food_group_adequate"],
                        "nutritionally_adequate": outcome[
                            "nutritionally_adequate"
                        ],
                        "plate_caloric_adequacy": outcome[
                            "plate_caloric_adequacy"
                        ],
                        "plate_adequate": outcome["plate_adequate"],
                        "recommended_servings": outcome.get(
                            "recommended_servings"
                        ),
                        "recommended_rice_cups": outcome.get(
                            "recommended_rice_cups"
                        ),
                        "portion_plate_kcal": outcome.get("portion_plate_kcal"),
                        "portion_caloric_adequacy": outcome.get(
                            "portion_caloric_adequacy"
                        ),
                        "portion_adequate": outcome.get("portion_adequate"),
                        "portion_adequate_20": portion_ok_20,
                    }
                )

        # Only test cases with a determinate answer count toward the
        # denominator. A case that is structurally "unavailable"
        # (a staple meal, or an unclassifiable meal) is not a pass or a
        # fail, it is not evaluable, so it is excluded rather than
        # silently counted against the accuracy figure either way.
        staples = [r for r in results if r["is_staple"]]
        evaluated = [
            r for r in results if r["nutritionally_adequate"] is not None
        ]
        other_unavailable = (
            len(results) - len(staples) - len(evaluated)
        )
        adequate = [
            r for r in evaluated if r["nutritionally_adequate"] is True
        ]
        accuracy = len(adequate) / len(evaluated) if evaluated else 0.0

        calorie_counts = Counter(r["caloric_adequacy"] for r in evaluated)
        food_group_pass = sum(
            1 for r in evaluated if r["food_group_adequate"] is True
        )

        print(f"Total test cases generated: {len(results)}")
        print(f"  Staple-meal cases (not applicable): {len(staples)}")
        print(f"  Other not-evaluable cases: {other_unavailable}")
        print(f"Evaluable test cases: {len(evaluated)}")
        print()
        print("── Ulam-only ──")
        print("Breakdown of evaluable cases:")
        for verdict in ("within", "below", "above"):
            count = calorie_counts.get(verdict, 0)
            print(f"  Calories {verdict}: {count} ({_pct(count, len(evaluated))})")
        print(
            f"  Food groups adequate: {food_group_pass} "
            f"({_pct(food_group_pass, len(evaluated))})"
        )
        print()
        print(f"Meeting both criteria: {len(adequate)}")
        print(f"Nutritional adequacy accuracy: {accuracy:.2%}")

        # Plate-level view (ulam + fixed rice). Same food-group check, so the
        # food-group pass count is unchanged; only calories differ.
        plate_evaluated = [
            r for r in results if r["plate_adequate"] is not None
        ]
        plate_adequate = [
            r for r in plate_evaluated if r["plate_adequate"] is True
        ]
        plate_accuracy = (
            len(plate_adequate) / len(plate_evaluated)
            if plate_evaluated
            else 0.0
        )
        plate_calorie_counts = Counter(
            r["plate_caloric_adequacy"] for r in plate_evaluated
        )

        print()
        print("── Plate-level (ulam + ~1.5 cups cooked rice, fixed) ──")
        print(f"Evaluable test cases: {len(plate_evaluated)}")
        print("Breakdown of evaluable cases:")
        for verdict in ("within", "below", "above"):
            count = plate_calorie_counts.get(verdict, 0)
            print(
                f"  Plate calories {verdict}: {count} "
                f"({_pct(count, len(plate_evaluated))})"
            )
        print()
        print(f"Meeting both criteria: {len(plate_adequate)}")
        print(f"Plate-level adequacy accuracy: {plate_accuracy:.2%}")

        # Recommended-portion view (1-2 servings + 1-3 cups rice per profile).
        portion_eval = [
            r for r in results if r["portion_adequate"] is not None
        ]
        n_p = len(portion_eval)
        ok10 = sum(1 for r in portion_eval if r["portion_adequate"] is True)
        ok20 = sum(1 for r in portion_eval if r["portion_adequate_20"] is True)
        portion_cal = Counter(
            r["portion_caloric_adequacy"] for r in portion_eval
        )
        servings_mix = Counter(r["recommended_servings"] for r in portion_eval)
        rice_mix = Counter(r["recommended_rice_cups"] for r in portion_eval)

        print()
        print("── Recommended portion (1-2 servings + 1-3 cups rice) ──")
        print(f"Evaluable test cases: {n_p}")
        for verdict in ("within", "below", "above"):
            c = portion_cal.get(verdict, 0)
            print(f"  Plate calories {verdict} (+/-10%): {c} ({_pct(c, n_p)})")
        print(f"Servings chosen: {dict(sorted(servings_mix.items()))}")
        print(f"Rice cups chosen: {dict(sorted(rice_mix.items()))}")
        print(
            f"Portion-level adequacy (+/-10%, primary): "
            f"{ok10} ({_pct(ok10, n_p)})"
        )
        print(
            f"Portion-level adequacy (+/-20%, sensitivity): "
            f"{ok20} ({_pct(ok20, n_p)})"
        )

        per_meal_portion = defaultdict(lambda: [0, 0])  # meal -> [ok, total]
        for r in portion_eval:
            per_meal_portion[r["meal"]][1] += 1
            if r["portion_adequate"] is True:
                per_meal_portion[r["meal"]][0] += 1
        never_ok = sorted(
            m for m, (ok, _) in per_meal_portion.items() if ok == 0
        )
        print(f"Dishes adequate for NO profile at +/-10%: {len(never_ok)}")
        for name in never_ok:
            print(f"  - {name}")

        # Per-meal view: how many of the evaluable profiles each meal
        # is adequate for. The food-group verdict is identical across
        # profiles, so differences between profiles come from calories.
        per_meal = defaultdict(lambda: [0, 0, 0])  # meal -> [ulam ok, plate ok, evaluable]
        for r in evaluated:
            per_meal[r["meal"]][2] += 1
            if r["nutritionally_adequate"] is True:
                per_meal[r["meal"]][0] += 1
            if r["plate_adequate"] is True:
                per_meal[r["meal"]][1] += 1
        print()
        print("Per-meal adequacy (ulam-only / plate-level, out of evaluable profiles):")
        for meal_name, (ulam_ok, plate_ok, total) in sorted(per_meal.items()):
            print(f"  {meal_name}: ulam {ulam_ok}/{total} | plate {plate_ok}/{total}")

        suffix = ("_target" if target_only else "") + (
            "" if include_optional else "_base"
        )
        output_path = Path(f"nutrition_evaluation_results{suffix}.csv")
        with output_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "profile",
                    "meal",
                    "meal_calories",
                    "is_staple",
                    "caloric_adequacy",
                    "food_group_proportions",
                    "food_group_adequate",
                    "nutritionally_adequate",
                    "plate_caloric_adequacy",
                    "plate_adequate",
                    "recommended_servings",
                    "recommended_rice_cups",
                    "portion_plate_kcal",
                    "portion_caloric_adequacy",
                    "portion_adequate",
                    "portion_adequate_20",
                ],
            )
            writer.writeheader()
            writer.writerows(results)

        print()
        print(f"Full results written to {output_path.resolve()}")

    finally:
        db.close()


if __name__ == "__main__":
    run_evaluation()