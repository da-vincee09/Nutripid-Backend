from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from shared.auth.jwt import verify_supabase_token


security = HTTPBearer()


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _get_verified_payload(credentials: HTTPAuthorizationCredentials) -> dict:
    payload = verify_supabase_token(credentials.credentials)

    if payload is None:
        raise _unauthorized("Invalid or expired authentication token")

    return payload


def _get_user_id(payload: dict) -> UUID:
    user_id = payload.get("sub")

    if not user_id:
        raise _unauthorized("Invalid authentication token")

    try:
        return UUID(user_id)
    except ValueError:
        raise _unauthorized("Invalid user ID in authentication token")


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UUID:
    return _get_user_id(_get_verified_payload(credentials))


def require_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UUID:
    payload = _get_verified_payload(credentials)
    user_id = _get_user_id(payload)

    # app_metadata can only be changed server-side (dashboard / service
    # role), never by the user, so it is safe to trust for authorization.
    app_metadata = payload.get("app_metadata") or {}

    if app_metadata.get("is_admin") is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )

    return user_id