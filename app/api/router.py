from fastapi import APIRouter

from features.profiles.router import router as profile_router
from features.pantry.router import router as pantry_router
from features.meals.router import router as meal_router
from features.recommendations.router import router as recommendation_router
from features.meal_planner.router import router as meal_planner_router
from features.grocery_list.router import router as grocery_list_router
from features.favorites.router import router as favorites_router
from features.nutrition.router import router as nutrition_router
from features.weekly_plan.router import router as weekly_plan_router
from features.savings.router import router as savings_router
from features.admin.router import router as admin_router
from features.meals.admin_router import router as meal_admin_router
from features.ingredients.admin_router import router as ingredient_admin_router
from features.ingredients.router import router as ingredient_router
from features.recipe_suggestions.router import router as recipe_suggestion_router
from features.recipe_suggestions.admin_router import router as recipe_suggestion_admin_router

api_router = APIRouter()


api_router.include_router(
    profile_router,
)

api_router.include_router(
    pantry_router,
)

api_router.include_router(
    meal_router,
)

api_router.include_router(
    recommendation_router,
)

api_router.include_router(
    meal_planner_router,
)

api_router.include_router(
    grocery_list_router,
)

api_router.include_router(
    favorites_router,
)

api_router.include_router(
    nutrition_router,
)

api_router.include_router(
    weekly_plan_router,
)

api_router.include_router(
    savings_router,
)

api_router.include_router(
    admin_router,
)

api_router.include_router(
    meal_admin_router,
)

api_router.include_router(
    ingredient_admin_router,
)

api_router.include_router(
    ingredient_router,
)

api_router.include_router(
    recipe_suggestion_router,
)

api_router.include_router(
    recipe_suggestion_admin_router,
)