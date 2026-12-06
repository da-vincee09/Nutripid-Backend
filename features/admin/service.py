from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from features.favorites.models.favorite import Favorite
from features.meal_planner.models.meal_plan_entry import MealPlanEntry
from features.meals.models.meal import Meal
from features.pantry.models.pantry_item import PantryItem
from features.profiles.models.profile import Profile

WEEKS = 8
TOP_N = 5


def _count(db: Session, model) -> int:
    return db.execute(select(func.count()).select_from(model)).scalar_one()


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _weekly_series(db: Session, column, weeks: int = WEEKS) -> list[dict]:
    """Rows per week (Monday start) for the last `weeks` weeks, zeros included.
    Bucketed in Python so the result doesn't depend on the database timezone."""
    first_monday = _monday(datetime.now(timezone.utc).date()) - timedelta(
        weeks=weeks - 1
    )
    since = datetime.combine(first_monday, time.min, tzinfo=timezone.utc)

    counts: dict[date, int] = {}
    for (created,) in db.execute(select(column).where(column >= since)):
        week = _monday(created.astimezone(timezone.utc).date())
        counts[week] = counts.get(week, 0) + 1

    return [
        {
            "week_start": first_monday + timedelta(weeks=i),
            "count": counts.get(first_monday + timedelta(weeks=i), 0),
        }
        for i in range(weeks)
    ]


def _top_meals(db: Session, entry_model, limit: int = TOP_N) -> list[dict]:
    total = func.count(entry_model.id)
    rows = db.execute(
        select(Meal.id, Meal.name, total.label("total"))
        .join(entry_model, entry_model.meal_id == Meal.id)
        .group_by(Meal.id)
        .order_by(total.desc(), Meal.name)
        .limit(limit)
    ).all()

    return [{"meal_id": r.id, "name": r.name, "count": r.total} for r in rows]


def get_stats(db: Session) -> dict:
    return {
        "users": _count(db, Profile),
        "users_with_plans": db.execute(
            select(func.count(func.distinct(MealPlanEntry.profile_id)))
        ).scalar_one(),
        "pantry_items": _count(db, PantryItem),
        "planned_meals": _count(db, MealPlanEntry),
        "favorites": _count(db, Favorite),
        "top_favorited": _top_meals(db, Favorite),
        "top_planned": _top_meals(db, MealPlanEntry),
        "new_users_weekly": _weekly_series(db, Profile.created_at),
        "planned_meals_weekly": _weekly_series(db, MealPlanEntry.created_at),
    }