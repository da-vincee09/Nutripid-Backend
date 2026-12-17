from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from core.dependencies import get_db
from features.ingredients import repository
from features.ingredients.constants import STANDARD_ALLERGENS, STANDARD_DISLIKES
from features.ingredients.schemas import AllergySearchResponse
from shared.auth.dependencies import get_current_user

router = APIRouter(
    prefix="/ingredients",
    tags=["Ingredients"],
)


@router.get("/allergen-options", response_model=list[str])
def get_allergen_options(
    _: UUID = Depends(get_current_user),
):
    return STANDARD_ALLERGENS


@router.get("/allergy-search", response_model=AllergySearchResponse)
def search_allergies(
    search: str = Query(..., min_length=1, max_length=60),
    db: Session = Depends(get_db),
    _: UUID = Depends(get_current_user),
):
    return repository.search_allergy_terms(db, search)


@router.get("/dislike-options", response_model=list[str])
def get_dislike_options(_: UUID = Depends(get_current_user)):
    return STANDARD_DISLIKES


@router.get("/dislike-search", response_model=AllergySearchResponse)
def search_dislikes(
    search: str = Query(..., min_length=1, max_length=60),
    db: Session = Depends(get_db),
    _: UUID = Depends(get_current_user),
):
    return repository.search_dislike_terms(db, search)