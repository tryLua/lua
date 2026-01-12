"""
GCP Memorystore Redis Client

Uses the standard redis-py library for TCP connections to GCP Memorystore.
Supports both caching (get/set/delete) and pub/sub operations.

Environment variables:
- REDIS_URL: Redis connection URL (e.g., redis://10.0.0.1:6379 or just 10.0.0.1:6379)
"""

import logging
import json
from typing import Optional, Any
import redis.asyncio as redis
from src.config.settings import Config
from src.utils.serialization import custom_serializer

logger = logging.getLogger(__name__)


def _parse_redis_url(url: str) -> dict:
    """
    Parse Redis URL into connection parameters.
    
    Supports formats:
    - redis://host:port
    - redis://host:port/db
    - host:port
    - host (defaults to port 6379)
    """
    if not url:
        return {}
    
    # If it's a full redis:// URL, use it directly
    if url.startswith("redis://") or url.startswith("rediss://"):
        return {"url": url}
    
    # Otherwise, parse host:port format
    if ":" in url:
        host, port = url.rsplit(":", 1)
        return {"host": host, "port": int(port)}
    
    # Just host, default port
    return {"host": url, "port": 6379}


class RedisService:
    """
    Redis service for GCP Memorystore.
    
    Provides:
    - Caching: get, set, delete, delete_pattern
    - Connection pool management
    - Graceful degradation when Redis is unavailable
    """
    
    _instance = None
    _client: Optional[redis.Redis] = None
    _initialized: bool = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RedisService, cls).__new__(cls)
        return cls._instance

    async def _ensure_initialized(self) -> bool:
        """Lazily initialize the Redis client on first use."""
        if self._initialized:
            return self._client is not None
        
        self._initialized = True
        
        if not Config.REDIS_URL:
            logger.warning("⚠️ REDIS_URL not configured. Caching disabled.")
            return False
        
        try:
            conn_params = _parse_redis_url(Config.REDIS_URL)
            
            if "url" in conn_params:
                self._client = redis.from_url(
                    conn_params["url"],
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                )
            else:
                self._client = redis.Redis(
                    host=conn_params.get("host", "localhost"),
                    port=conn_params.get("port", 6379),
                    decode_responses=True,
                    socket_connect_timeout=5,
                    socket_timeout=5,
                )
            
            # Test connection
            await self._client.ping()
            logger.info("✅ Redis client initialized (GCP Memorystore)")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize Redis client: {e}")
            self._client = None
            return False

    async def get(self, key: str) -> Optional[Any]:
        """Get a value from Redis. Returns None if key doesn't exist or Redis is down."""
        if not await self._ensure_initialized():
            return None
        
        try:
            value = await self._client.get(key)
            if value:
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    return value
            return None
        except Exception as e:
            logger.error(f"Redis GET error for key {key}: {type(e).__name__} - {e}")
            return None

    async def set(self, key: str, value: Any, ex: int = Config.REDIS_DEFAULT_TTL_SECONDS) -> bool:
        """Set a value in Redis with expiration (default via REDIS_DEFAULT_TTL_SECONDS)."""
        if not await self._ensure_initialized():
            return False
        
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value, default=custom_serializer)
            
            await self._client.set(key, value, ex=ex)
            return True
        except Exception as e:
            logger.error(f"Redis SET error for key {key}: {type(e).__name__} - {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete a key from Redis."""
        if not await self._ensure_initialized():
            return False
        
        try:
            await self._client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Redis DELETE error for key {key}: {type(e).__name__} - {e}")
            return False

    async def delete_pattern(self, pattern: str) -> bool:
        """
        Delete keys matching a pattern.
        Uses SCAN for production safety (non-blocking).
        """
        if not await self._ensure_initialized():
            return False
            
        try:
            cursor = 0
            while True:
                cursor, keys = await self._client.scan(cursor=cursor, match=pattern, count=100)
                if keys:
                    # Prefer UNLINK (non-blocking) over DELETE when available.
                    try:
                        unlink = getattr(self._client, "unlink", None)
                        if callable(unlink):
                            await unlink(*keys)
                        else:
                            await self._client.delete(*keys)
                    except Exception:
                        await self._client.delete(*keys)
                if cursor == 0:
                    break
            return True
        except Exception as e:
            logger.error(f"Redis DELETE PATTERN error for {pattern}: {type(e).__name__} - {e}")
            return False

    async def close(self):
        """Close the Redis connection."""
        if self._client:
            await self._client.aclose()
            self._client = None
            self._initialized = False
            logger.info("Redis client closed")

    def get_client(self) -> Optional[redis.Redis]:
        """
        Get the underlying Redis client for advanced operations (e.g., pub/sub).
        Returns None if not initialized.
        """
        return self._client


# Global instance
redis_client = RedisService()

