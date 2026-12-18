from uuid import UUID
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from features.meals.pricing import cost_for_servings

MAX_SERVINGS = 20


class MealPlanMealSummary(BaseModel):
    id: UUID
    name: str
    estimated_cost: Decimal  # cost to buy, for ONE serving
    cost_of_food_used: Decimal | None = None  # food used, for ONE serving
    image_url: str | None

    model_config = ConfigDict(
        from_attributes=True,
    )


class MealPlanEntryCreate(BaseModel):
    meal_id: UUID
    planned_date: date

    meal_slot: str | None = Field(
        default=None,
        max_length=50,
    )

    servings: int = Field(
        default=1,
        ge=1,
        le=MAX_SERVINGS,
    )


class MealPlanEntryUpdate(BaseModel):
    planned_date: date | None = None

    meal_slot: str | None = Field(
        default=None,
        max_length=50,
    )

    servings: int | None = Field(
        default=None,
        ge=1,
        le=MAX_SERVINGS,
    )


class MealPlanEntryResponse(BaseModel):
    id: UUID
    meal: MealPlanMealSummary
    planned_date: date
    meal_slot: str | None
    servings: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )

    @computed_field
    @property
    def estimated_cost(self) -> Decimal:
        return cost_for_servings(
            self.meal.estimated_cost,
            self.meal.cost_of_food_used,
            self.servings,
        )


class WeeklyPlanResponse(BaseModel):
    start_date: date
    end_date: date
    entries: list[MealPlanEntryResponse]
    estimated_cost_total: Decimal