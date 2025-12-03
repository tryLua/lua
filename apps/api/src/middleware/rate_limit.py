"""
Rate Limiting Middleware for Lua API

Simple in-memory rate limiter for development.
For production, use Redis-based rate limiting.
"""
import time
import logging
from collections import defaultdict
from typing import Dict, Tuple, Optional
from fastapi import Request, HTTPException

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Simple in-memory rate limiter.
    
    For production, replace with Redis-based implementation:
    - pip install redis aioredis
    - Use sliding window or token bucket algorithm
    """
    
    def __init__(self):
        # Store: {key: [(timestamp, count), ...]}
        self._requests: Dict[str, list] = defaultdict(list)
    
    def _cleanup_old_requests(self, key: str, window_seconds: int):
        """Remove requests older than the window."""
        now = time.time()
        cutoff = now - window_seconds
        self._requests[key] = [
            (ts, count) for ts, count in self._requests[key]
            if ts > cutoff
        ]
    
    def is_rate_limited(
        self, 
        key: str, 
        max_requests: int,
        window_seconds: int
    ) -> Tuple[bool, int, int]:
        """
        Check if the key is rate limited.
        
        Returns:
            (is_limited, remaining_requests, reset_time_seconds)
        """
        self._cleanup_old_requests(key, window_seconds)
        
        now = time.time()
        total_requests = sum(count for _, count in self._requests[key])
        
        if total_requests >= max_requests:
            # Calculate when the oldest request expires
            if self._requests[key]:
                oldest_ts = min(ts for ts, _ in self._requests[key])
                reset_time = int(oldest_ts + window_seconds - now)
            else:
                reset_time = window_seconds
            return True, 0, reset_time
        
        # Add this request
        self._requests[key].append((now, 1))
        remaining = max_requests - total_requests - 1
        
        return False, remaining, window_seconds


# Global rate limiter instance
rate_limiter = RateLimiter()


# Rate limit configurations
RATE_LIMITS = {
    "default": (100, 60),       # 100 requests per minute
    "generate": (10, 60),       # 10 AI generations per minute
    "checkout": (5, 60),        # 5 checkout attempts per minute
    "webhook": (100, 60),       # 100 webhooks per minute (from payment provider)
    "auth": (20, 60),           # 20 auth attempts per minute
}


def get_client_ip(request: Request) -> str:
    """Extract client IP from request, handling proxies."""
    # Check for forwarded IP (behind proxy/load balancer)
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    # Fall back to direct connection
    if request.client:
        return request.client.host
    
    return "unknown"


async def rate_limit_middleware(
    request: Request,
    limit_type: str = "default",
    key_suffix: Optional[str] = None
):
    """
    Rate limiting dependency for FastAPI routes.
    
    Usage:
        @app.post("/api/generate")
        async def generate(
            _: None = Depends(lambda r: rate_limit_middleware(r, "generate"))
        ):
    """
    max_requests, window_seconds = RATE_LIMITS.get(limit_type, RATE_LIMITS["default"])
    
    # Build rate limit key
    client_ip = get_client_ip(request)
    key = f"{limit_type}:{client_ip}"
    if key_suffix:
        key = f"{key}:{key_suffix}"
    
    is_limited, remaining, reset_time = rate_limiter.is_rate_limited(
        key, max_requests, window_seconds
    )
    
    if is_limited:
        logger.warning(f"Rate limit exceeded for {key}")
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "message": f"Too many requests. Please try again in {reset_time} seconds.",
                "retry_after": reset_time
            },
            headers={
                "Retry-After": str(reset_time),
                "X-RateLimit-Limit": str(max_requests),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset_time)
            }
        )
    
    return None


def rate_limit(limit_type: str = "default"):
    """
    Decorator factory for rate limiting.
    
    Usage:
        @app.post("/api/generate")
        @rate_limit("generate")
        async def generate(...):
    """
    async def dependency(request: Request):
        return await rate_limit_middleware(request, limit_type)
    
    return dependency
