"""
Redis Pub/Sub for Job Streaming

Uses GCP Memorystore Redis for real-time event streaming.
This is the industry-standard approach for scalable pub/sub.

Benefits over PostgreSQL LISTEN/NOTIFY:
- Designed for pub/sub workloads
- No connection pooling issues
- Scales independently from database
- Works with any pooler (PgBouncer, etc.)

Environment variables:
- REDIS_URL: Redis connection URL (required)
- PUBSUB_HEARTBEAT_INTERVAL: Heartbeat interval in seconds (default: 30)
"""

import json
import asyncio
import os
from typing import AsyncGenerator, Optional
import redis.asyncio as redis

from src.config.settings import Config
from src.database.redis import _parse_redis_url
from src.utils.logging import get_logger


logger = get_logger(__name__)


_ENV_PREFIX = (os.environ.get("ENVIRONMENT") or "development").strip().lower()


def _get_float(key: str, default: float) -> float:
    """Get float from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return float(val)
        except ValueError:
            pass
    return default


PUBSUB_HEARTBEAT_INTERVAL = _get_float("PUBSUB_HEARTBEAT_INTERVAL", 30.0)


class RedisPubSub:
    """Redis-based pub/sub for job event streaming."""
    
    _client: Optional[redis.Redis] = None
    _client_lock = asyncio.Lock()
    
    @classmethod
    async def get_client(cls) -> redis.Redis:
        """Get or create the Redis client."""
        if cls._client is None:
            async with cls._client_lock:
                if cls._client is None:
                    if not Config.REDIS_URL:
                        raise RuntimeError("REDIS_URL not configured. Pub/sub requires Redis.")
                    
                    conn_params = _parse_redis_url(Config.REDIS_URL)
                    
                    if "url" in conn_params:
                        cls._client = redis.from_url(
                            conn_params["url"],
                            decode_responses=True,
                            socket_connect_timeout=5,
                            socket_timeout=5,
                        )
                    else:
                        cls._client = redis.Redis(
                            host=conn_params.get("host", "localhost"),
                            port=conn_params.get("port", 6379),
                            decode_responses=True,
                            socket_connect_timeout=5,
                            socket_timeout=5,
                        )
                    
                    # Test connection
                    await cls._client.ping()
                    logger.info("Redis pub/sub client connected")
        
        return cls._client
    
    @classmethod
    async def close(cls):
        """Close the Redis client."""
        if cls._client:
            await cls._client.aclose()
            cls._client = None
            logger.info("Redis pub/sub client closed")
    
    @staticmethod
    def get_channel(job_id: str) -> str:
        """Get channel name for a job."""
        # Use a simple prefix for job channels
        safe_id = ''.join(c if c.isalnum() else '_' for c in job_id)
        # NOTE: Redis Pub/Sub channels are global (not isolated per Redis DB index),
        # so prefix with environment to avoid dev/prod crosstalk when sharing one Redis.
        return f"{_ENV_PREFIX}:job:{safe_id}"
    
    @classmethod
    async def publish(cls, job_id: str, event: dict) -> bool:
        """
        Publish an event for a job.
        
        Args:
            job_id: The job ID
            event: Event dict with 'type' and 'data' keys
            
        Returns:
            True if published successfully
        """
        try:
            client = await cls.get_client()
            channel = cls.get_channel(job_id)
            payload = json.dumps(event, default=str)
            
            await client.publish(channel, payload)
            return True
            
        except Exception as e:
            logger.error(
                "Pub/sub publish error",
                exc_info=True,
                extra={"job_id": job_id, "error": str(e)},
            )
            return False
    
    @classmethod
    async def subscribe(
        cls, 
        job_id: str,
        timeout: float = PUBSUB_HEARTBEAT_INTERVAL
    ) -> AsyncGenerator[dict, None]:
        """
        Subscribe to job events.
        
        Yields events as they arrive. Automatically closes when:
        - Terminal event received (completed, failed, cancelled)
        - Timeout with no events (sends heartbeat)
        - Connection error
        
        Args:
            job_id: The job ID to subscribe to
            timeout: Seconds to wait before sending heartbeat
            
        Yields:
            Event dicts with 'type' and 'data' keys
        """
        client = await cls.get_client()
        channel = cls.get_channel(job_id)
        pubsub = client.pubsub()
        
        try:
            await pubsub.subscribe(channel)
            logger.info("Subscribed to channel", extra={"job_id": job_id, "channel": channel})
            
            while True:
                try:
                    # Wait for message with timeout
                    message = await asyncio.wait_for(
                        pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0),
                        timeout=timeout
                    )
                    
                    if message is None:
                        # No message within 1s poll, continue waiting
                        continue
                    
                    if message["type"] == "message":
                        try:
                            event = json.loads(message["data"])
                            yield event
                            
                            # Check for terminal events
                            event_type = event.get("type", "")
                            if event_type in ["complete", "completed", "failed", "cancelled"]:
                                logger.info(
                                    "Terminal event received",
                                    extra={"job_id": job_id, "channel": channel, "event_type": event_type},
                                )
                                break
                                
                        except json.JSONDecodeError:
                            yield {"type": "error", "data": {"message": "Invalid event payload"}}
                        
                except asyncio.TimeoutError:
                    # Send heartbeat to keep SSE connection alive
                    yield {"type": "heartbeat", "data": {}}
                    
        except asyncio.CancelledError:
            logger.info("Subscription cancelled", extra={"job_id": job_id, "channel": channel})
            raise
            
        except Exception as e:
            logger.error(
                "Subscription error",
                exc_info=True,
                extra={"job_id": job_id, "channel": channel, "error": str(e)},
            )
            yield {"type": "error", "data": {"message": str(e)}}
            
        finally:
            # Clean up subscription
            try:
                await pubsub.unsubscribe(channel)
                await pubsub.aclose()
            except Exception:
                pass
            logger.info("Unsubscribed from channel", extra={"job_id": job_id, "channel": channel})


# Convenience functions for direct use
async def publish_job_event(job_id: str, event_type: str, data: dict) -> bool:
    """Publish a job event."""
    return await RedisPubSub.publish(job_id, {"type": event_type, "data": data})


async def subscribe_to_job(job_id: str) -> AsyncGenerator[dict, None]:
    """Subscribe to job events."""
    async for event in RedisPubSub.subscribe(job_id):
        yield event

