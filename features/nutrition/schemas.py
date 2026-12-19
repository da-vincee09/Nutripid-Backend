from typing import Literal

from pydantic import BaseModel, Field


class SuggestedAddonResponse(BaseModel):
    ingredient: str
    quantity: float
    unit: str


class NutritionAdequacyResponse(BaseModel):
    caloric_adequacy: Literal["within", "below", "above", "unavailable"]
    food_group_proportions: dict[str, float] | None
    food_group_adequate: bool | None
    nutritionally_adequate: bool | None
    plate_caloric_adequacy: Literal["within", "below", "above", "unavailable"] = "unavailable"
    plate_adequate: bool | None = None
    plate_kcal: float | None = None      # dish + rice
    plate_kcal_min: float | None = None  # per-meal target band
    plate_kcal_max: float | None = None
    # True for staple meals (e.g. Garlic Fried Rice), which are not
    # judged as an ulam. Their verdicts are None and caloric_adequacy
    # is "unavailable". Defaults to False so older callers keep working.
    is_staple: bool = False
    # Optional ingredients that would balance a dish that fails the
    # food-group check without them, e.g. [{"ingredient": "Egg", ...}].
    suggested_addons: list[SuggestedAddonResponse] = Field(default_factory=list)
    # Recommended portion: servings of the dish + cups of cooked rice that
    # put the plate inside the per-meal calorie band.
    recommended_servings: int | None = None
    recommended_rice_cups: float | None = None
    portion_plate_kcal: float | None = None
    portion_plate_kcal_min: float | None = None
    portion_plate_kcal_max: float | None = None
    portion_caloric_adequacy: Literal["within", "below", "above", "unavailable"] = "unavailable"
    portion_adequate: bool | None = None