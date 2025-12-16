"""
Authentication Middleware for Lua API

Provides JWT validation for protected endpoints (frontend-issued JWT).
"""
import logging
from typing import Optional
from urllib.parse import unquote
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from src.database.client import db
from src.utils.auth import decode_token_from_string

logger = logging.getLogger(__name__)

# Security scheme for Swagger docs
security = HTTPBearer(auto_error=False)


async def verify_session(session_token: str) -> Optional[dict]:
    """
    Deprecated: Session-based verification removed in favor of JWT auth.
    Kept for backward compatibility; always returns None.
    """
    logger.debug("verify_session called (deprecated) - returning None")
    return None


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """
    Dependency that extracts and validates the current user from the request.
    
    Requires Authorization Bearer JWT, validates via JWKS,
    and returns a legacy-shaped dict with 'user_id', 'email', 'name'.
    """
    # Header-only auth
    if not (credentials and credentials.scheme and credentials.scheme.lower() == "bearer" and credentials.credentials):
        raise HTTPException(status_code=401, detail="Not authenticated")

    payload = decode_token_from_string(credentials.credentials)

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing user ID")

    # Map to legacy shape expected by routers; include both keys for compatibility
    user_dict = {
        "user_id": str(user_id),
        "id": str(user_id),
        "email": payload.get("email"),
        "name": payload.get("name"),
    }

    # Bubble up plan/tier if present so downstream checks don't KeyError
    if "plan" in payload:
        user_dict["plan"] = payload.get("plan")

    return user_dict


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> Optional[dict]:
    """
    Optional user dependency - returns None if not authenticated.
    Useful for endpoints that work differently for auth/non-auth users.
    """
    try:
        # Check if we have credentials
        if not credentials:
            return None
            
        return await get_current_user(request, credentials)
    except HTTPException:
        return None


def require_ownership(user_id_param: str = "user_id"):
    """
    Factory for creating ownership verification dependencies.
    Ensures the path user_id matches the authenticated user's id.
    """
    async def verify_ownership(
        request: Request,
        current_user: dict = Depends(get_current_user)
    ) -> None:
        path_user_id = request.path_params.get(user_id_param)
        if path_user_id and path_user_id != current_user.get("user_id"):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to access this resource"
            )
        return None

    return verify_ownership


async def verify_project_ownership(
    project_id: str,
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    Verify that the current user owns the project.
    Returns project data if valid.
    
    Note: This is for WRITE operations (edit, generate).
    For READ-ONLY operations on public projects, use verify_project_access instead.
    """
    project = await db.project.find_unique(
        where={"id": project_id}
    )
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Check against current_user["user_id"]
    if project.userId != current_user.get("user_id"):
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to access this project"
        )
    
    return project.model_dump()


async def verify_project_access(
    project_id: str,
    current_user: Optional[dict] = Depends(get_optional_user),
    write_required: bool = False
) -> dict:
    """
    Verify access to a project (works for both public and private).
    
    Rules:
    - Owner: Full access (read + write)
    - Public project (not paid): Read-only access for everyone
    - Paid/Private: Only owner can access
    
    Args:
        write_required: If True, requires write access (owner only)
        current_user: Optional - None if not authenticated
    
    Returns:
        Project data with accessLevel field: "owner" | "read_only" | None
    """
    project = await db.project.find_unique(
        where={"id": project_id},
        include={"user": True}
    )
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Check against current_user["user_id"]
    current_user_id = current_user.get("user_id") if current_user else None
    is_owner = current_user_id == project.userId
    
    # Owner always has access
    if is_owner:
        result = project.model_dump()
        result["accessLevel"] = "owner"
        return result
    
    # Check if project is public and not paid
    if project.visibility == "PUBLIC" and not project.isPaid:
        if write_required:
            raise HTTPException(
                status_code=403,
                detail="Cannot edit public projects (read-only access)"
            )
        result = project.model_dump()
        result["accessLevel"] = "read_only"
        return result
    
    # Private/paid project - only owner can access
    raise HTTPException(
        status_code=403,
        detail="This project is private. You don't have permission to access it."
    )
