from uuid import UUID
from fastapi import APIRouter, Depends
from shared.auth.dependencies import require_admin

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
)


@router.get("/me")
def admin_me(user_id: UUID = Depends(require_admin)):
    return {"user_id": str(user_id), "is_admin": True}