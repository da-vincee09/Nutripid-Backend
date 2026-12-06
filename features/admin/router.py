from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.dependencies import get_db
from features.admin import service
from features.admin.schemas import AdminStatsResponse
from shared.auth.dependencies import require_admin

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
)


@router.get("/me")
def admin_me(user_id: UUID = Depends(require_admin)):
    return {"user_id": str(user_id), "is_admin": True}


@router.get(
    "/stats",
    response_model=AdminStatsResponse,
    dependencies=[Depends(require_admin)],
)
def admin_stats(db: Session = Depends(get_db)):
    return service.get_stats(db)