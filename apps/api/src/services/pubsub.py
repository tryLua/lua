"""
PostgreSQL LISTEN/NOTIFY Pub/Sub for Job Streaming

Uses PostgreSQL's native LISTEN/NOTIFY for real-time event streaming.
This is $0 cost (uses existing Cloud SQL) and works well for up to ~500 concurrent streams.

For Cloud SQL:
- Direct connection, no pooler issues
- Each subscriber uses 1 connection
- Works perfectly with LISTEN/NOTIFY

Configurable via environment variables:
- PUBSUB_POOL_MIN_SIZE: Minimum connection pool size (default: 2)
- PUBSUB_POOL_MAX_SIZE: Maximum connection pool size (default: 20)
- PUBSUB_COMMAND_TIMEOUT: Command timeout in seconds (default: 60)
- PUBSUB_HEARTBEAT_INTERVAL: Heartbeat interval in seconds (default: 30)
"""

import json
import asyncio
import os
from typing import AsyncGenerator, Optional, Callable, Any
from contextlib import asynccontextmanager
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
import asyncpg

from src.config.settings import Config
from src.utils.logging import get_logger


logger = get_logger(__name__)


def _parse_cloud_sql_url(db_url: str) -> tuple[str, Optional[str]]:
    """
    Parse database URL and extract Cloud SQL socket host if present.
    
    asyncpg doesn't properly handle the ?host=/cloudsql/... query parameter,
    so we need to extract it and pass it separately.
    
    Returns:
        (cleaned_url, socket_host) - socket_host is None if not a Cloud SQL URL
    """
    parsed = urlparse(db_url)
    query_params = parse_qs(parsed.query)
    
    # Check for Cloud SQL socket host parameter
    socket_host = None
    if 'host' in query_params:
        host_values = query_params['host']
        if host_values and host_values[0].startswith('/cloudsql/'):
            socket_host = host_values[0]
            # Remove host from query params
            del query_params['host']
    
    # Rebuild URL without the host parameter
    new_query = urlencode(query_params, doseq=True)
    cleaned_url = urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        new_query,
        parsed.fragment
    ))
    
    return cleaned_url, socket_host


# =====================================================
# ENVIRONMENT CONFIGURATION
# =====================================================

def _get_int(key: str, default: int) -> int:
    """Get int from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return int(val)
        except ValueError:
            pass
    return default


def _get_float(key: str, default: float) -> float:
    """Get float from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return float(val)
        except ValueError:
            pass
    return default


# Pool configuration
PUBSUB_POOL_MIN_SIZE = _get_int("PUBSUB_POOL_MIN_SIZE", 2)
PUBSUB_POOL_MAX_SIZE = _get_int("PUBSUB_POOL_MAX_SIZE", 20)
PUBSUB_COMMAND_TIMEOUT = _get_int("PUBSUB_COMMAND_TIMEOUT", 60)
PUBSUB_HEARTBEAT_INTERVAL = _get_float("PUBSUB_HEARTBEAT_INTERVAL", 30.0)


class PostgresPubSub:
    """PostgreSQL-based pub/sub for job event streaming."""
    
    # Connection pool for pub/sub (separate from Prisma)
    _pool: Optional[asyncpg.Pool] = None
    _pool_lock = asyncio.Lock()
    
    @classmethod
    async def get_pool(cls) -> asyncpg.Pool:
        """Get or create the connection pool."""
        if cls._pool is None:
            async with cls._pool_lock:
                if cls._pool is None:
                    # Industry standard:
                    # - Keep Prisma datasource url (DATABASE_URL) possibly containing schema/search_path params
                    # - Use a clean direct connection string (DIRECT_URL) for non-Prisma drivers
                    db_url = Config.DIRECT_URL or Config.DATABASE_URL
                    
                    # asyncpg doesn't properly handle Cloud SQL socket URL format
                    # Extract the host parameter and pass it separately
                    cleaned_url, socket_host = _parse_cloud_sql_url(db_url)
                    
                    pool_kwargs = {
                        "min_size": PUBSUB_POOL_MIN_SIZE,
                        "max_size": PUBSUB_POOL_MAX_SIZE,
                        "command_timeout": PUBSUB_COMMAND_TIMEOUT,
                        "statement_cache_size": 0,  # Disable for LISTEN/NOTIFY
                    }
                    
                    # For Cloud SQL Unix socket, pass host separately
                    if socket_host:
                        pool_kwargs["host"] = socket_host
                        logger.info("Using Cloud SQL socket", extra={"socket_host": socket_host})
                    
                    cls._pool = await asyncpg.create_pool(cleaned_url, **pool_kwargs)
                    logger.info(
                        "PostgreSQL pub/sub pool created",
                        extra={"min_size": PUBSUB_POOL_MIN_SIZE, "max_size": PUBSUB_POOL_MAX_SIZE},
                    )
        return cls._pool
    
    @classmethod
    async def close_pool(cls):
        """Close the connection pool."""
        if not cls._pool:
            return

        pool = cls._pool
        cls._pool = None

        # In dev (reload) and during Ctrl+C, long-lived subscribers may still
        # hold checked-out connections, which can cause Pool.close() to hang.
        close_timeout_s = 5.0
        try:
            await asyncio.wait_for(pool.close(), timeout=close_timeout_s)
            logger.info("PostgreSQL pub/sub pool closed")
        except asyncio.TimeoutError:
            logger.warning("PostgreSQL pub/sub pool close timed out; terminating open connections")
            pool.terminate()
        except asyncio.CancelledError:
            # Ensure we don't leak sockets on forced shutdown.
            pool.terminate()
            raise
    
    @staticmethod
    def get_channel(job_id: str) -> str:
        """Get channel name for a job (must be valid SQL identifier)."""
        # PostgreSQL channel names are case-insensitive and limited
        # Use a simple format: job_<id>
        # Replace any non-alphanumeric chars
        safe_id = ''.join(c if c.isalnum() else '_' for c in job_id)
        return f"job_{safe_id}"
    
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
            pool = await cls.get_pool()
            channel = cls.get_channel(job_id)
            payload = json.dumps(event, default=str)
            
            # PostgreSQL NOTIFY has 8000 byte limit
            if len(payload) > 7500:
                # For large payloads, truncate data and add flag
                # The full data is already stored in JobEvent table
                truncated_event = {
                    "type": event.get("type", "unknown"),
                    "data": {"_truncated": True, "message": "Event too large, fetch from DB"},
                    "fetch_from_db": True
                }
                payload = json.dumps(truncated_event)
            
            async with pool.acquire() as conn:
                # Use pg_notify function which supports parameters properly
                await conn.execute("SELECT pg_notify($1, $2)", channel, payload)
            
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
            timeout: Seconds to wait before sending heartbeat (default from PUBSUB_HEARTBEAT_INTERVAL)
            
        Yields:
            Event dicts with 'type' and 'data' keys
        """
        pool = await cls.get_pool()
        channel = cls.get_channel(job_id)
        queue: asyncio.Queue = asyncio.Queue()
        
        def on_notify(conn, pid, channel_name, payload):
            """Callback for NOTIFY events."""
            try:
                event = json.loads(payload)
                asyncio.create_task(queue.put(event))
            except json.JSONDecodeError:
                asyncio.create_task(queue.put({
                    "type": "error",
                    "data": {"message": "Invalid event payload"}
                }))
        
        # Acquire dedicated connection for listening
        conn = await pool.acquire()
        
        try:
            # Add listener
            await conn.add_listener(channel, on_notify)
            logger.info("Subscribed to channel", extra={"job_id": job_id, "channel": channel})
            
            while True:
                try:
                    # Wait for event with timeout
                    event = await asyncio.wait_for(queue.get(), timeout=timeout)
                    
                    yield event
                    
                    # Check for terminal events
                    # Note: "complete" is the agent's internal signal, "completed" is the final job status
                    event_type = event.get("type", "")
                    if event_type in ["complete", "completed", "failed", "cancelled"]:
                        logger.info(
                            "Terminal event received",
                            extra={"job_id": job_id, "channel": channel, "event_type": event_type},
                        )
                        break
                        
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
            # Clean up listener and release connection
            try:
                await conn.remove_listener(channel, on_notify)
            except Exception:
                pass
            await pool.release(conn)
            logger.info("Unsubscribed from channel", extra={"job_id": job_id, "channel": channel})


# Convenience functions for direct use
async def publish_job_event(job_id: str, event_type: str, data: dict) -> bool:
    """Publish a job event."""
    return await PostgresPubSub.publish(job_id, {"type": event_type, "data": data})


async def subscribe_to_job(job_id: str) -> AsyncGenerator[dict, None]:
    """Subscribe to job events."""
    async for event in PostgresPubSub.subscribe(job_id):
        yield event
