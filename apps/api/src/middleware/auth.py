"""
Authentication Middleware for Lua API

Provides JWT/Session validation for protected endpoints.
"""
import os
import logging
from typing import Optional
from urllib.parse import unquote
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from src.database.client import db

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
        
        logger.debug(f"Looking up session token: {token_part[:10]}...")
        
        session = await db.session.find_first(
            where={
                "token": token_part,
            },
            include={"user": True}
        )
        
        if not session:
            logger.debug(f"No session found for token")
            return None
        
        # Check if session is expired
        from datetime import datetime, timezone
        if session.expiresAt < datetime.now(timezone.utc):
            logger.debug(f"Session expired")
            return None
        
        return {
            "user_id": session.userId,
            "email": session.user.email if session.user else None,
            "name": session.user.name if session.user else None,
            "plan": session.user.plan if session.user else "FREE"
        }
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
