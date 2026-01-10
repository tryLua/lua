"""
Authentication Middleware for Lua API

Provides JWT/Session validation for protected endpoints.
"""
import logging
from typing import Optional
from urllib.parse import unquote
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import time

from src.database.client import db
from src.database.redis import redis_client
from src.config.settings import Config
from src.utils.logging import bind_log_context

logger = logging.getLogger(__name__)

# Security scheme for Swagger docs
security = HTTPBearer(auto_error=False)


async def verify_session(session_token: str, request_id: Optional[str] = None) -> Optional[dict]:
    """
    Verify a session token against the database.
    Returns user data if valid, None otherwise.
    
    Better Auth stores tokens in format: token.signature
    We need to match just the token part.
    """
    try:
        start_total = time.perf_counter()
        # Better Auth token format: token.signature - we need the full thing
        # But the token stored in DB is just the token part
        token_part = session_token.split(".")[0] if "." in session_token else session_token
        
        # 1. Check Session Cache (Token -> UserID)
        # We split caching into two parts:
        # - Session->UserID (Immutable, long TTL)
        # - UserID->UserData (Mutable, short TTL, invalidatable)
        session_cache_key = f"session:{token_part}"
        t0 = time.perf_counter()
        cached_session_value = await redis_client.get(session_cache_key)
        redis_session_get_ms = (time.perf_counter() - t0) * 1000.0

        # If we already cached the full user payload under the session key,
        # we can skip the second Redis lookup entirely.
        if isinstance(cached_session_value, dict) and cached_session_value.get("user_id"):
            total_ms = (time.perf_counter() - start_total) * 1000.0
            if total_ms >= 250:
                rid = request_id or "-"
                logger.info(
                    "⏱️  [%s] auth.verify_session(cache_hit_fast): redis_session_get=%.1fms total=%.1fms",
                    rid,
                    redis_session_get_ms,
                    total_ms,
                    extra={"user_id": cached_session_value.get("user_id")},
                )
            return cached_session_value

        user_id = cached_session_value

        if not user_id:
            logger.debug("Looking up session token")
            t1 = time.perf_counter()
            session = await db.session.find_first(
                where={"token": token_part},
                include={"user": False} # Optimization: Don't fetch user yet
            )
            db_session_ms = (time.perf_counter() - t1) * 1000.0
            
            if not session:
                logger.debug(f"No session found for token")
                return None
            
            # Check if session is expired
            from datetime import datetime, timezone
            if session.expiresAt < datetime.now(timezone.utc):
                logger.debug(f"Session expired")
                return None
            
            user_id = session.userId
            # Cache Token -> UserID (long TTL; configurable)
            t2 = time.perf_counter()
            await redis_client.set(session_cache_key, user_id, ex=Config.REDIS_SESSION_TTL_SECONDS)
            redis_session_set_ms = (time.perf_counter() - t2) * 1000.0
        else:
            db_session_ms = 0.0
            redis_session_set_ms = 0.0

        # 2. Check User Data Cache (UserID -> Plan/Details)
        user_cache_key = f"user:{user_id}:auth"
        t3 = time.perf_counter()
        cached_user_data = await redis_client.get(user_cache_key)
        redis_user_get_ms = (time.perf_counter() - t3) * 1000.0

        if cached_user_data:
            total_ms = (time.perf_counter() - start_total) * 1000.0
            if total_ms >= 250:
                rid = request_id or "-"
                logger.info(
                    "⏱️  [%s] auth.verify_session(cache_hit): redis_session_get=%.1fms redis_user_get=%.1fms total=%.1fms",
                    rid,
                    redis_session_get_ms,
                    redis_user_get_ms,
                    total_ms,
                    extra={"user_id": user_id},
                )
            return cached_user_data

        # DB Lookup for User Details
        t4 = time.perf_counter()
        user = await db.user.find_unique(where={"id": user_id})
        db_user_ms = (time.perf_counter() - t4) * 1000.0
        if not user:
            return None
            
        user_data = {
            "user_id": user.id,
            "email": user.email,
            "name": user.name,
            "plan": user.plan
        }

        # Optional optimization: also cache the full user payload under the session key.
        # This avoids a second Redis GET on future requests.
        try:
            await redis_client.set(
                session_cache_key,
                user_data,
                ex=Config.REDIS_USER_AUTH_TTL_SECONDS,
            )
        except Exception as exc:
            # Redis failure here should not break authentication.
            logger.exception(
                "Failed to cache session user_data in Redis under key %s: %s",
                session_cache_key,
                exc,
            )
        
        # Cache User Data (shorter TTL; configurable)
        t5 = time.perf_counter()
        await redis_client.set(user_cache_key, user_data, ex=Config.REDIS_USER_AUTH_TTL_SECONDS)
        redis_user_set_ms = (time.perf_counter() - t5) * 1000.0

        total_ms = (time.perf_counter() - start_total) * 1000.0
        if total_ms >= 250:
            rid = request_id or "-"
            logger.info(
                "⏱️  [%s] auth.verify_session(cache_miss): redis_session_get=%.1fms db_session=%.1fms redis_session_set=%.1fms redis_user_get=%.1fms db_user=%.1fms redis_user_set=%.1fms total=%.1fms",
                rid,
                redis_session_get_ms,
                db_session_ms,
                redis_session_set_ms,
                redis_user_get_ms,
                db_user_ms,
                redis_user_set_ms,
                total_ms,
                extra={"user_id": user_data.get("user_id")},
            )
        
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
        # Better Auth uses "__Secure-" prefix in production (secure cookies)
        # Check both variants for compatibility
        raw_token = (
            request.cookies.get("__Secure-better-auth.session_token")
            or request.cookies.get("better-auth.session_token")
        )
        if raw_token:
            # URL decode the cookie value
            token = unquote(raw_token)
    
    if not token:
        logger.debug("No token found", extra={"cookie_keys": list(request.cookies.keys())})
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )
    
    request_id = getattr(getattr(request, "state", None), "request_id", None)
    start = time.perf_counter()
    user_data = await verify_session(token, request_id=request_id)
    total_ms = (time.perf_counter() - start) * 1000.0
    
    if not user_data:
        if total_ms >= 250:
            rid = request_id or "-"
            logger.info("⏱️  [%s] auth.get_current_user: total=%.1fms", rid, total_ms)
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session"
        )

    # Persist user_id on request.state so it is available across task boundaries
    # (BaseHTTPMiddleware/call_next may execute downstream in a different task).
    try:
        request.state.user_id = user_data.get("user_id")
    except Exception:
        logger.warning("Failed to persist user_id on request.state", exc_info=True)

    # Bind user_id to log context so request logs automatically include it.
    try:
        log_tokens = getattr(getattr(request, "state", None), "log_tokens", None)
        new_tokens = bind_log_context(user_id=user_data.get("user_id"))
        if isinstance(log_tokens, dict):
            log_tokens.update(new_tokens)
        else:
            request.state.log_tokens = new_tokens
    except Exception:
        logger.warning("Failed to bind user_id to log context", exc_info=True)

    # Log after binding so the line includes user_id.
    if total_ms >= 250:
        rid = request_id or "-"
        logger.info("⏱️  [%s] auth.get_current_user: total=%.1fms", rid, total_ms)
    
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


async def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """Admin-only dependency based on an email allowlist."""
    admin_emails = {e.lower() for e in (Config.ADMIN_EMAILS or [])}
    if not admin_emails:
        raise HTTPException(status_code=403, detail="Admin access is not configured")

    email = (current_user.get("email") or "").lower()
    if email not in admin_emails:
        raise HTTPException(status_code=403, detail="Admin access required")

    return current_user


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
    request: Request,
    project_id: str,
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    Verify that the current user owns the project.
    Returns project data if valid.
    
    Note: This is for WRITE operations (edit, generate).
    For READ-ONLY operations on public projects, use verify_project_access instead.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", None)

    # Redis cache: avoid repeated DB lookups across parallel refresh calls.
    # Cache stores the project dict including userId; we enforce ownership on read.
    cache_key = f"proj:{project_id}:project"
    try:
        t0 = time.perf_counter()
        cached_project = await redis_client.get(cache_key)
        cache_get_ms = (time.perf_counter() - t0) * 1000.0
    except Exception as e:
        logger.warning("Failed to get project from cache for project %s: %s", project_id, e)
        cached_project = None
        cache_get_ms = 0.0

    if cached_project is not None:
        owner_id = cached_project.get("userId") if isinstance(cached_project, dict) else None
        if owner_id != current_user.get("user_id"):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to access this project",
            )
        # Only log slow cache hits
        if cache_get_ms >= 250:
            rid = request_id or "-"
            logger.info("⏱️  [%s] auth.verify_project_ownership(cache_hit): redis_get=%.1fms", rid, cache_get_ms)
        return cached_project

    start = time.perf_counter()
    project = await db.project.find_unique(where={"id": project_id})
    db_ms = (time.perf_counter() - start) * 1000.0
    if db_ms >= 250:
        rid = request_id or "-"
        logger.info("⏱️  [%s] auth.verify_project_ownership: db=%.1fms", rid, db_ms)

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.userId != current_user["user_id"]:
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to access this project",
        )

    project_dict = project.model_dump()
    try:
        # Short TTL (configurable) + invalidated explicitly on project updates.
        await redis_client.set(cache_key, project_dict, ex=Config.REDIS_SHORT_TTL_SECONDS)
    except Exception as e:
        logger.warning("Failed to set project cache for project %s: %s", project_id, e)

    return project_dict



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
