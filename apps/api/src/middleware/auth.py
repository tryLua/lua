"""
Authentication Middleware for Lua API

Provides JWT/Session validation for protected endpoints.
"""
import logging
from typing import Optional
from urllib.parse import unquote
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from src.database.client import db
from src.database.redis import redis_client

logger = logging.getLogger(__name__)

# Security scheme for Swagger docs
security = HTTPBearer(auto_error=False)


async def verify_session(session_token: str) -> Optional[dict]:
    """
    Verify a session token against the database.
    Returns user data if valid, None otherwise.
    
    Better Auth stores tokens in format: token.signature
    We need to match just the token part.
    """
    try:
        # Better Auth token format: token.signature - we need the full thing
        # But the token stored in DB is just the token part
        token_part = session_token.split(".")[0] if "." in session_token else session_token
        
        # 1. Check Session Cache (Token -> UserID)
        # We split caching into two parts:
        # - Session->UserID (Immutable, long TTL)
        # - UserID->UserData (Mutable, short TTL, invalidatable)
        session_cache_key = f"session:{token_part}"
        user_id = await redis_client.get(session_cache_key)
        
        if not user_id:
            logger.debug(f"Looking up session token: {token_part[:10]}...")
            session = await db.session.find_first(
                where={"token": token_part},
                include={"user": False} # Optimization: Don't fetch user yet
            )
            
            if not session:
                logger.debug(f"No session found for token")
                return None
            
            # Check if session is expired
            from datetime import datetime, timezone
            if session.expiresAt < datetime.now(timezone.utc):
                logger.debug(f"Session expired")
                return None
            
            user_id = session.userId
            # Cache Token -> UserID (1 hour TTL)
            await redis_client.set(session_cache_key, user_id, ex=3600)

        # 2. Check User Data Cache (UserID -> Plan/Details)
        user_cache_key = f"user:{user_id}:auth"
        cached_user_data = await redis_client.get(user_cache_key)
        
        if cached_user_data:
            return cached_user_data

        # DB Lookup for User Details
        user = await db.user.find_unique(where={"id": user_id})
        if not user:
            return None
            
        user_data = {
            "user_id": user.id,
            "email": user.email,
            "name": user.name,
            "plan": user.plan
        }
        
        # Cache User Data (5 minutes TTL)
        await redis_client.set(user_cache_key, user_data, ex=300)
        
        return user_data
    except Exception as e:
        logger.error(f"Session verification error: {e}")
        return None


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Dependency that extracts and validates the current user from the request.
    
    Supports:
    - Bearer token in Authorization header
    - Session cookie (for browser requests)
    """
    token = None
    
    # Try Authorization header first
    if credentials:
        token = credentials.credentials
        logger.debug(f"Got token from Authorization header")
    
    # Fall back to cookie
    if not token:
        # Better Auth uses this cookie name
        raw_token = request.cookies.get("better-auth.session_token")
        if raw_token:
            # URL decode the cookie value
            token = unquote(raw_token)
            logger.debug(f"Got token from cookie: {token[:20]}...")
    
    if not token:
        logger.debug(f"No token found. Cookies: {list(request.cookies.keys())}")
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )
    
    user_data = await verify_session(token)
    
    if not user_data:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session"
        )
    
    return user_data


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> Optional[dict]:
    """
    Optional user dependency - returns None if not authenticated.
    Useful for endpoints that work differently for auth/non-auth users.
    """
    try:
        return await get_current_user(request, credentials)
    except HTTPException:
        return None


def require_ownership(user_id_param: str = "user_id"):
    """
    Factory for creating ownership verification dependencies.
    
    Usage:
        @app.get("/api/user/{user_id}/billing")
        async def get_billing(
            user_id: str,
            current_user: dict = Depends(get_current_user),
            _: None = Depends(require_ownership("user_id"))
        ):
    """
    async def verify_ownership(
        request: Request,
        current_user: dict = Depends(get_current_user)
    ):
        # Get the user_id from path parameters
        path_user_id = request.path_params.get(user_id_param)
        
        if path_user_id and path_user_id != current_user["user_id"]:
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
    
    if project.userId != current_user["user_id"]:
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
    
    current_user_id = current_user["user_id"] if current_user else None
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
