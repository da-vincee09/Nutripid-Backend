"""
Nutrition adequacy computation (Week 8, Objective 4).

Two independent checks are combined into one verdict:

1. Caloric adequacy — the meal's calories vs. the per-meal bracket
   derived from the profile's daily requirement (PDRI x activity).
2. Food-group adequacy — the meal's Grow/Glow balance vs. the
   Pinggang Pinoy bands.

Seeded Meals are ulam-only dishes, so both checks are scaled to an
ulam rather than a full plate (see constants.py, "Ulam-only scoring").
Staple Meals (e.g. Garlic Fried Rice) are not judged as an ulam: they
report is_staple=True with no verdict, rather than a false "fail".

A plate-level calorie check is reported alongside the ulam-only one:
ulam + PLATE_STAPLE_KCAL (about 1.5 cups cooked rice) against the full
per-meal band. The food-group check stays ulam-only in both views.

A day-level check (compute_day_adequacy) judges three plates eaten on
the same day against the full daily requirement, so a heavy dish and a
light dish can balance each other out.

Two-tier unavailability design: a meal whose ingredients can't be
classified/measured at all has no proportions (None), and any None on
either side makes nutritionally_adequate None rather than False.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from features.ingredients.models.ingredient import Ingredient

from features.meals.models.meal import Meal
from features.nutrition.constants import (
    DAY_TOLERANCE,
    MEALS_PER_DAY,
    PLATE_STAPLE_KCAL,
    ULAM_FOOD_GROUP_TARGETS,
    convert_to_grams,
    get_daily_caloric_requirement,
    get_day_bracket,
    get_per_meal_bracket,
    get_plate_bracket,
    is_staple_meal,
    PORTION_SERVING_OPTIONS,
    PORTION_TOLERANCE,
    RICE_CUP_OPTIONS,
    RICE_KCAL_PER_CUP,
)
from features.nutrition.models.ingredient_food_group import IngredientFoodGroup
from features.profiles.models.profile import Profile


_food_group_map_cache: dict[str, str] | None = None


def compute_plate_kcal_range(meal: Meal, profile: Profile):
    """(plate_kcal, band_min, band_max) for the gauge, or None."""
    if meal.calories is None:
        return None

    requirement = get_daily_caloric_requirement(
        profile.date_of_birth,
        profile.sex,
        profile.physical_activity_level,
    )
    if not requirement.is_ok:
        return None

    lower, upper = get_plate_bracket(requirement.daily_kcal)
    return float(meal.calories + PLATE_STAPLE_KCAL), lower, upper


def compute_recommended_portion(
    meal: Meal,
    profile: Profile,
    tolerance: Decimal = PORTION_TOLERANCE,
) -> dict | None:
    """
    Recommended portion for one dish: how many servings of the dish and
    how many cups of cooked rice put the plate inside the per-meal
    calorie band (daily requirement / 3, +/- tolerance).

    Among portions that fit, the smallest number of servings wins, then
    the plate closest to the target. If no allowed portion fits (a very
    light dish for a high requirement), the closest one is returned with
    caloric_adequacy "below" or "above" rather than a made-up fit.
    Returns None when the profile or the meal's calories are unavailable.
    """
    if meal.calories is None:
        return None

    requirement = get_daily_caloric_requirement(
        profile.date_of_birth,
        profile.sex,
        profile.physical_activity_level,
    )
    if not requirement.is_ok:
        return None

    target = Decimal(requirement.daily_kcal) / MEALS_PER_DAY
    lower = target * (Decimal("1") - tolerance)
    upper = target * (Decimal("1") + tolerance)

    # (servings, rice cups, plate kcal) for every allowed portion
    options = [
        (
            servings,
            cups,
            Decimal(meal.calories) * servings + cups * RICE_KCAL_PER_CUP,
        )
        for servings in PORTION_SERVING_OPTIONS
        for cups in RICE_CUP_OPTIONS
    ]

    fitting = [o for o in options if lower <= o[2] <= upper]

    if fitting:
        servings, cups, plate_kcal = min(
            fitting, key=lambda o: (o[0], abs(o[2] - target))
        )
    else:
        servings, cups, plate_kcal = min(
            options, key=lambda o: (abs(o[2] - target), o[0])
        )

    if plate_kcal < lower:
        status = "below"
    elif plate_kcal > upper:
        status = "above"
    else:
        status = "within"

    return {
        "servings": servings,
        "rice_cups": float(cups),
        "plate_kcal": float(plate_kcal),
        "plate_kcal_min": float(lower),
        "plate_kcal_max": float(upper),
        "caloric_adequacy": status,
    }


def get_ingredient_food_group_map(db: Session, refresh: bool = False) -> dict[str, str]:
    """Ingredient name -> food group (lowercase), loaded once per process."""
    global _food_group_map_cache
    if _food_group_map_cache is None or refresh:
        rows = (
            db.query(Ingredient.name, IngredientFoodGroup.food_group)
            .join(IngredientFoodGroup, IngredientFoodGroup.ingredient_id == Ingredient.id)
            .all()
        )
        # Normalize the group too, so "Grow", "grow " and "GROW" all match.
        _food_group_map_cache = {
            name.strip().lower(): group.strip().lower()
            for name, group in rows
            if group
        }
    return _food_group_map_cache


def compute_caloric_adequacy(meal: Meal, profile: Profile) -> str:
    """
    Returns "within" | "below" | "above" | "unavailable".

    "unavailable" covers: physical_activity_level not set, a sex value
    with no PDRI row (e.g. "Prefer not to say"), or the meal itself
    having no calories value. (Ages below 19 are clamped to the 19-29
    bracket rather than treated as unavailable.)
    Per Week 8 Part 3 item 8, this is deliberately NOT treated as a
    false "not adequate" — callers must handle it as its own state.
    """
    if meal.calories is None:
        return "unavailable"

    requirement = get_daily_caloric_requirement(
        profile.date_of_birth,
        profile.sex,
        profile.physical_activity_level,
    )

    if not requirement.is_ok:
        return "unavailable"

    lower, upper = get_per_meal_bracket(requirement.daily_kcal)

    if meal.calories < lower:
        return "below"
    if meal.calories > upper:
        return "above"
    return "within"


def compute_plate_caloric_adequacy(meal: Meal, profile: Profile) -> str:
    """
    Same as compute_caloric_adequacy, but for a full plate: the ulam's
    calories plus PLATE_STAPLE_KCAL (about 1.5 cups cooked rice),
    compared against the full per-meal band.
    """
    if meal.calories is None:
        return "unavailable"

    requirement = get_daily_caloric_requirement(
        profile.date_of_birth,
        profile.sex,
        profile.physical_activity_level,
    )
    if not requirement.is_ok:
        return "unavailable"

    lower, upper = get_plate_bracket(requirement.daily_kcal)
    plate_kcal = meal.calories + PLATE_STAPLE_KCAL

    if plate_kcal < lower:
        return "below"
    if plate_kcal > upper:
        return "above"
    return "within"


def _ingredient_group_and_grams(
    food_group_map: dict[str, str],
    ingredient,
) -> tuple[str, Decimal] | None:
    """(food group, grams) for one meal ingredient, or None if it is
    unclassified, "other", or has no gram conversion."""
    group = food_group_map.get(ingredient.ingredient.strip().lower())

    if group not in ("go", "grow", "glow"):
        return None

    grams = convert_to_grams(
        ingredient.ingredient,
        ingredient.unit,
        ingredient.quantity,
    )

    if grams is None:
        return None

    return group, grams


def compute_food_group_grams(
    db: Session,
    meal: Meal,
    include_optional: bool = True,
) -> dict[str, Decimal]:
    """
    Grams per food group (go/grow/glow) for one meal. Ingredients that
    are unclassified, "other", or have no gram conversion are left out.
    include_optional=False gives the base view (required ingredients only).
    """
    food_group_map = get_ingredient_food_group_map(db)

    grams_by_group: dict[str, Decimal] = {
        "go": Decimal("0"),
        "grow": Decimal("0"),
        "glow": Decimal("0"),
    }

    for ingredient in meal.ingredients:
        if ingredient.is_optional and not include_optional:
            continue

        item = _ingredient_group_and_grams(food_group_map, ingredient)
        if item is None:
            continue

        group, grams = item
        grams_by_group[group] += grams

    return grams_by_group


def proportions_from_grams(
    grams_by_group: dict[str, Decimal],
) -> dict[str, float] | None:
    """{"go": %, "grow": %, "glow": %} from grams, or None if no mass."""
    total_grams = sum(grams_by_group.values())

    if total_grams == 0:
        return None

    return {
        group: round(float((grams / total_grams) * 100), 1)
        for group, grams in grams_by_group.items()
    }


def compute_food_group_proportions(
    db: Session,
    meal: Meal,
    include_optional: bool = True,
) -> dict[str, float] | None:
    """
    Returns {"go": %, "grow": %, "glow": %} by ingredient quantity
    (grams), or None if no ingredient mass could be classified.
    """
    return proportions_from_grams(
        compute_food_group_grams(db, meal, include_optional)
    )


def compute_food_group_adequate(
    proportions: dict[str, float] | None,
) -> bool | None:
    """
    Ulam-only food-group verdict.

    Go is ignored (the staple is supplied by a separate Meal). Grow and
    Glow are renormalized to shares of the Grow+Glow total, then
    checked against ULAM_FOOD_GROUP_TARGETS (inclusive of the
    boundary). The two shares sum to 100%, so their bands are mirror
    images; both are checked anyway to keep the intent explicit.

    Returns None if proportions are unavailable (meal unclassifiable)
    or the meal has no Grow/Glow content to assess at all — not a
    false "fail".

    Note: renormalizing from proportions that were already rounded to
    1 decimal can move a share by up to ~0.1 percentage point, which
    only matters for a meal sitting exactly on a band boundary.
    """
    if proportions is None:
        return None

    grow = proportions["grow"]
    glow = proportions["glow"]
    ulam_total = grow + glow

    if ulam_total == 0:
        return None

    shares = {
        "grow": (grow / ulam_total) * 100,
        "glow": (glow / ulam_total) * 100,
    }

    for group, (min_pct, max_pct) in ULAM_FOOD_GROUP_TARGETS.items():
        if not (min_pct <= shares[group] <= max_pct):
            return False

    return True


def compute_suggested_addons(
    db: Session,
    meal: Meal,
    food_group_adequate: bool | None,
) -> list[dict]:
    """
    Optional ingredients that would fix a dish failing the food-group
    check in the base view (required ingredients only).

    Returns [] when the dish already passes, can't be assessed, has no
    usable optional ingredients, or would still fail with all of them.
    Prefers a single add-on (e.g. 1 egg); if no single one is enough,
    returns all of the dish's usable add-ons together.
    """
    if food_group_adequate is not False:
        return []

    food_group_map = get_ingredient_food_group_map(db)
    base_grams = compute_food_group_grams(db, meal, include_optional=False)

    # (ingredient, food group, grams) for every optional ingredient we can measure
    candidates = []
    for ingredient in meal.ingredients:
        if not ingredient.is_optional:
            continue
        item = _ingredient_group_and_grams(food_group_map, ingredient)
        if item is not None:
            candidates.append((ingredient, *item))

    def passes(extras) -> bool:
        grams = dict(base_grams)
        for _, group, extra_grams in extras:
            grams[group] += extra_grams
        return compute_food_group_adequate(proportions_from_grams(grams)) is True

    single = next((c for c in candidates if passes([c])), None)

    if single is not None:
        picked = [single]
    elif candidates and passes(candidates):
        picked = candidates
    else:
        picked = []

    return [
        {
            "ingredient": ingredient.ingredient,
            "quantity": float(ingredient.quantity),
            "unit": ingredient.unit,
        }
        for ingredient, _, _ in picked
    ]


def compute_nutritional_adequacy(
    db: Session,
    meal: Meal,
    profile: Profile,
    include_optional: bool = True,
) -> dict:
    """
    Combines the caloric and food-group assessments
    to determine whether a meal is nutritionally adequate.

    Returns both the ulam-only verdict (nutritionally_adequate) and the
    plate-level verdict (plate_adequate). Either is None if its
    assessment cannot be completed. Staple meals are not evaluated
    using ulam criteria.
    """

    # Calculate the meal's Go, Grow, and Glow percentages
    # based on the weights of its ingredients.
    food_group_proportions = compute_food_group_proportions(
        db, meal, include_optional=include_optional
    )

    # Check if the meal is a staple food, such as garlic fried rice.
    # Staple meals are not evaluated using ulam-specific criteria.
    if is_staple_meal(meal.name):
        return {
            "caloric_adequacy": "unavailable",  # No ulam calorie assessment
            "food_group_proportions": food_group_proportions,  # Keep raw percentages
            "food_group_adequate": None,  # No ulam food-group assessment
            "nutritionally_adequate": None,  # No overall verdict
            "plate_caloric_adequacy": "unavailable",  # A staple is not an ulam plate
            "plate_adequate": None,  # No plate-level verdict
            "is_staple": True,  # Identifies the meal as a staple
        }

    # Check whether the meal's calories are within the user's
    # acceptable calorie range based on their profile.
    caloric_adequacy = compute_caloric_adequacy(meal, profile)

    # Same check for the full plate (ulam + rice).
    plate_caloric_adequacy = compute_plate_caloric_adequacy(meal, profile)

    # Check whether the meal's Grow and Glow proportions
    # meet the required ulam food-group targets.
    food_group_adequate = compute_food_group_adequate(food_group_proportions)

    # If either assessment is unavailable, the overall result
    # is None because the meal cannot be fully evaluated.
    if caloric_adequacy == "unavailable" or food_group_adequate is None:
        nutritionally_adequate = None
    else:
        # Both conditions must pass for the meal to be
        # considered nutritionally adequate.
        nutritionally_adequate = (
            caloric_adequacy == "within" and food_group_adequate
        )

    # Plate-level verdict: same food-group check, plate calories.
    if plate_caloric_adequacy == "unavailable" or food_group_adequate is None:
        plate_adequate = None
    else:
        plate_adequate = (
            plate_caloric_adequacy == "within" and food_group_adequate
        )

    # Optional ingredients that would fix a failing food-group check.
    # Only meaningful in the base view; with add-ons counted, there is
    # nothing left to suggest.
    suggested_addons = (
        []
        if include_optional
        else compute_suggested_addons(db, meal, food_group_adequate)
    )
    plate_range = compute_plate_kcal_range(meal, profile)
    plate_kcal, plate_min, plate_max = plate_range or (None, None, None)

        # Recommended portion (servings + rice cups) and its verdict.
    portion = compute_recommended_portion(meal, profile) or {}

    if not portion or food_group_adequate is None:
        portion_adequate = None
    else:
        portion_adequate = (
            portion["caloric_adequacy"] == "within" and food_group_adequate
        )

    # Return the individual assessments and the final verdicts.
    return {
        "caloric_adequacy": caloric_adequacy,
        "food_group_proportions": food_group_proportions,
        "food_group_adequate": food_group_adequate,
        "nutritionally_adequate": nutritionally_adequate,
        "plate_caloric_adequacy": plate_caloric_adequacy,
        "plate_adequate": plate_adequate,
        "plate_kcal": plate_kcal,
        "plate_kcal_min": plate_min,
        "plate_kcal_max": plate_max,
        "is_staple": False,
        "suggested_addons": suggested_addons,
        "recommended_servings": portion.get("servings"),
        "recommended_rice_cups": portion.get("rice_cups"),
        "portion_plate_kcal": portion.get("plate_kcal"),
        "portion_plate_kcal_min": portion.get("plate_kcal_min"),
        "portion_plate_kcal_max": portion.get("plate_kcal_max"),
        "portion_caloric_adequacy": portion.get("caloric_adequacy", "unavailable"),
        "portion_adequate": portion_adequate,
    }


def day_plate_kcal(ulam_kcals) -> float:
    """Energy of a day of plates: every ulam plus one rice portion each."""
    ulam_kcals = [float(k) for k in ulam_kcals]
    return sum(ulam_kcals) + PLATE_STAPLE_KCAL * len(ulam_kcals)


def classify_day_calories(
    day_kcal: float,
    daily_kcal: int,
    tolerance: Decimal = DAY_TOLERANCE,
) -> str:
    """Returns "within" | "below" | "above" for a day's plate energy."""
    lower, upper = get_day_bracket(daily_kcal, tolerance)
    if day_kcal < lower:
        return "below"
    if day_kcal > upper:
        return "above"
    return "within"


def compute_day_adequacy(
    db: Session,
    meals: list[Meal],
    profile: Profile,
    tolerance: Decimal = DAY_TOLERANCE,
) -> dict:
    """
    Day-level verdict for exactly MEALS_PER_DAY ulam meals eaten on one
    day, each with a standard rice portion (PLATE_STAPLE_KCAL).

    - Calories: sum of the ulam calories + rice, against the full daily
      requirement +/- tolerance.
    - Food groups: Grow and Glow grams are summed over the whole day,
      then judged with the same ulam bands as a single meal (Go is
      ignored because the rice is the Go food).

    Anything that can't be assessed (wrong number of meals, a staple
    meal, a missing calorie value, no usable profile data, no
    Grow/Glow mass) gives "unavailable"/None, never a false "fail".
    """
    unavailable = {
        "day_plate_kcal": None,
        "caloric_adequacy": "unavailable",
        "food_group_proportions": None,
        "food_group_adequate": None,
        "day_adequate": None,
    }

    if (
        len(meals) != MEALS_PER_DAY
        or any(m.calories is None for m in meals)
        or any(is_staple_meal(m.name) for m in meals)
    ):
        return unavailable

    requirement = get_daily_caloric_requirement(
        profile.date_of_birth,
        profile.sex,
        profile.physical_activity_level,
    )
    if not requirement.is_ok:
        return unavailable

    total_kcal = day_plate_kcal([m.calories for m in meals])
    caloric_adequacy = classify_day_calories(
        total_kcal, requirement.daily_kcal, tolerance
    )

    day_grams = {"go": Decimal("0"), "grow": Decimal("0"), "glow": Decimal("0")}
    for meal in meals:
        for group, grams in compute_food_group_grams(db, meal).items():
            day_grams[group] += grams

    proportions = proportions_from_grams(day_grams)
    food_group_adequate = compute_food_group_adequate(proportions)

    if food_group_adequate is None:
        day_adequate = None
    else:
        day_adequate = caloric_adequacy == "within" and food_group_adequate

    return {
        "day_plate_kcal": total_kcal,
        "caloric_adequacy": caloric_adequacy,
        "food_group_proportions": proportions,
        "food_group_adequate": food_group_adequate,
        "day_adequate": day_adequate,
    }