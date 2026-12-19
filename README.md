# Nutripid (Backend)

REST API for **Nutripid**, a budget-friendly meal recommendation app for students. It recommends affordable meals based on a user's budget, cooking skill, allergies, disliked ingredients, and pantry. It also plans meals, builds grocery lists, tracks savings, and checks nutritional adequacy against Philippine dietary standards.

## Tech Stack

- **FastAPI** and **Pydantic v2**: API and validation
- **SQLAlchemy 2.0** and **Alembic**: ORM and migrations
- **Supabase**: PostgreSQL database, Auth (JWT), and Storage (images)
- **scikit-learn**: TF-IDF ingredient weighting
- **Render**: hosting

## Project Structure

```text
backend/
├── app/            Application entry point and API router
├── core/           Settings, database session, shared constants and utilities
├── features/       One folder per feature (router, service, schemas, models)
├── shared/         Authentication, storage, base models, shared schemas
├── migrations/     Alembic migrations
├── scripts/        Evaluation scripts
└── tests/          Database connection check
```

Each feature follows the same layers: **Router → Service → Repository → Model**. Some features are *computed*, meaning they store nothing and are calculated on request: Nutrition, Grocery List, Weekly Plan, and Savings.

## Features

| Feature | What it does |
|---|---|
| Profiles | Budget per meal, cooking skill, activity level, allergies, dislikes, photo |
| Pantry | Ingredients the user already has, by quantity and unit |
| Meals | 40 one-serving Filipino meals with ingredients, steps, cost, calories |
| Ingredients | Allergy and dislike pickers with search, backed by a shared ingredient list |
| Recommendations | Filters, adapts, and ranks meals for the user |
| Meal Planner | Schedules meals by date and slot, with a past-slot guard |
| Weekly Plan | Generates a draft week of meals, then saves it on accept |
| Grocery List | Combines planned meals, subtracts the pantry, estimates cost |
| Savings | Compares planned meal costs against the budget |
| Favorites | Bookmarks meals |
| Nutrition | Checks caloric and food-group adequacy |
| Recipe Suggestions | Users submit recipes; admins review them; the team is emailed |
| Admin | Dashboard stats and management of meals, ingredients, and suggestions |

## How Recommendations Work

1. **Affordability filter:** meals above the user's budget per meal are removed.
2. **Allergy filter:** meals with the user's allergens are removed.
3. **Ingredient adaptation:** each ingredient is retained, substituted, omitted, or marked unavailable using the pantry. Meals are tagged `adapt` or `fallback`.
4. **Hybrid score:** ingredient coverage (TF-IDF), budget fit, cooking skill, and disliked ingredients.
5. **Ranking:** by score (default) or by cost (`sort_by=cost`).

Ingredients marked optional (add-ons) are ignored for coverage and cost. The system suggests them separately.

## Nutrition Method

- **Daily energy:** PDRI 2015 (FNRI-DOST) value by sex and age, scaled by activity level using FAO/WHO/UNU (2001) ratios.
- **Food groups:** Pinggang Pinoy (Go, Grow, Glow), applied to the ulam as Grow and Glow shares.
- **Recommended portion:** 1 to 2 servings of the dish plus 1 to 3 cups of rice, chosen so the plate is within ±10% of one third of the daily need.
- **Add-ons:** when a dish is unbalanced, the app suggests one optional ingredient (for example an egg or a vegetable).
- **Not official figures:** the ulam share (0.67), the rice portion limits, and the add-on rule are the project's own reconciliations. Document them as such in the thesis.

## Authentication

Supabase issues a JWT. The API verifies it with Supabase's public keys and uses the user ID to find the profile. Every user-owned resource is scoped to that profile, so users cannot read each other's data. Admin routes require `app_metadata.is_admin` in the token.

## API Overview

All routes are under `/api/v1` and need `Authorization: Bearer <token>`. Interactive docs are at `/docs`. Admin routes also require an admin account.

| Area | Base path |
|---|---|
| Profiles | `/profiles` |
| Pantry | `/pantry` |
| Meals | `/meals` (includes `/meals/{id}/nutrition-adequacy`) |
| Ingredients | `/ingredients` (`allergen-options`, `allergy-search`, `dislike-options`, `dislike-search`) |
| Recommendations | `/recommendations` |
| Meal Planner | `/meal-planner` |
| Weekly Plan | `/weekly-plan/generate`, `/weekly-plan/accept` |
| Grocery List | `/grocery-list` |
| Savings | `/savings/summary` |
| Favorites | `/favorites` |
| Recipe Suggestions | `/recipe-suggestions` (submit, list mine, `/image` upload) |

**Admin routes**

| Area | Base path | Operations |
|---|---|---|
| Session and stats | `/admin/me`, `/admin/stats` | Check admin access, dashboard counts |
| Meals | `/admin/meals` | Create, update, delete, `/image` upload |
| Ingredients | `/admin/ingredients` | List, create, update, delete, `/allergen-categories` |
| Recipe suggestions | `/admin/recipe-suggestions` | List (filter by `status`), update, delete |

## Setup

```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Copy `.env.example` to `.env` and fill in the values. Never commit `.env`.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Supabase Auth and Storage (keep the key server-side) |
| `SMTP_USER`, `SMTP_PASSWORD` | Email alerts for new recipe suggestions (use an app password) |
| `CORS_ORIGINS` | Allowed web origins, comma-separated, no trailing slash |
| `TIMEZONE` | Use `Asia/Manila` |
| `PROJECT_NAME`, `PROJECT_VERSION`, `API_V1_PREFIX`, `DEBUG` | App settings |

On Windows, `tzdata` must be installed (it is in `requirements.txt`).

## Database Migrations

```bash
alembic upgrade head     # apply all migrations
alembic current          # show the current version
```

After changing models, run `alembic revision --autogenerate -m "message"` and review the file before applying it.

## Evaluation Scripts

Run from the project root inside the virtual environment. Each writes a CSV report.

```bash
python -m scripts.evaluate_ingredient_matching
python -m scripts.evaluate_budget_accuracy
python -m scripts.evaluate_nutrition_adequacy
python -m scripts.evaluate_day_level_adequacy
```

The nutrition scripts accept `--target` (ages 19 to 29 only) and `--base` (required ingredients only, no add-ons). The day-level script also accepts `--portion`.

## Known Limitations

- Nutrition checks assume 3 meals per day and no snacks.
- Gram weights for pieces and cups are reference estimates.
- Unit conversion is not automatic: quantities are compared only in the same unit.
- Only the evaluation scripts have been run; there are no automated unit tests yet.

## License

Developed as an undergraduate thesis project.