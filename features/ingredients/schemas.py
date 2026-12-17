from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

FoodGroup = Literal["go", "grow", "glow", "other"]

Category = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
]


class IngredientPriceInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    unit: str = Field(min_length=1, max_length=50)
    price_per_unit: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class IngredientCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    food_group: FoodGroup  # required: no food group = skipped in nutrition
    prices: list[IngredientPriceInput] = Field(default_factory=list)
    allergen_categories: list[Category] = Field(default_factory=list)


class IngredientUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    food_group: FoodGroup | None = None
    # If sent, replaces the whole list. If omitted, left alone.
    prices: list[IngredientPriceInput] | None = None
    allergen_categories: list[Category] | None = None


class IngredientPriceResponse(BaseModel):
    unit: str
    price_per_unit: Decimal


class AdminIngredientResponse(BaseModel):
    id: UUID
    name: str
    food_group: str | None  # None = legacy row with no food group yet
    prices: list[IngredientPriceResponse]
    allergen_categories: list[str]


class AllergySearchResponse(BaseModel):
    suggestions: list[str]
    matched_ingredients: int