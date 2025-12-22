import logging
import json
from typing import Optional, Any, Union
from upstash_redis.asyncio import Redis
from src.config.settings import Config
from src.utils.serialization import custom_serializer

logger = logging.getLogger(__name__)

class RedisService:
    _instance = None
    _client: Optional[Redis] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RedisService, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        """Initialize the Redis client if credentials are present."""
        if Config.UPSTASH_REDIS_REST_URL and Config.UPSTASH_REDIS_REST_TOKEN:
            try:
                self._client = Redis(
                    url=Config.UPSTASH_REDIS_REST_URL,
                    token=Config.UPSTASH_REDIS_REST_TOKEN
                )
                logger.info("✅ Redis client initialized")
            except Exception as e:
                logger.error(f"❌ Failed to initialize Redis client: {e}")
                self._client = None
        else:
            logger.warning("⚠️ Redis credentials not found. Caching disabled.")
            self._client = None

    async def get(self, key: str) -> Optional[Any]:
        """Get a value from Redis. Returns None if key doesn't exist or Redis is down."""
        if not self._client:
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
        if not self._client:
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
        if not self._client:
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
        WARNING: This uses KEYS command which can be slow on large datasets.
        Use carefully.
        """
        if not self._client:
            return False
            
        try:
            keys = await self._client.keys(pattern)
            if keys:
                await self._client.delete(*keys)
            return True
        except Exception as e:
            logger.error(f"Redis DELETE PATTERN error for {pattern}: {type(e).__name__} - {e}")
            return False

# Global instance
redis_client = RedisService()
