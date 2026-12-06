from datetime import date
from uuid import UUID

from pydantic import BaseModel


class WeeklyPoint(BaseModel):
    week_start: date
    count: int


class TopMeal(BaseModel):
    meal_id: UUID
    name: str
    count: int


class AdminStatsResponse(BaseModel):
    users: int
    users_with_plans: int
    pantry_items: int
    planned_meals: int
    favorites: int
    top_favorited: list[TopMeal]
    top_planned: list[TopMeal]
    new_users_weekly: list[WeeklyPoint]
    planned_meals_weekly: list[WeeklyPoint]