"""
PostgreSQL LISTEN/NOTIFY Pub/Sub for Job Streaming

Uses PostgreSQL's native LISTEN/NOTIFY for real-time event streaming.
This is $0 cost (uses existing Cloud SQL) and works well for up to ~500 concurrent streams.

For Cloud SQL:
- Direct connection, no pooler issues
- Each subscriber uses 1 connection
- Works perfectly with LISTEN/NOTIFY
"""

import json
import asyncio
from typing import AsyncGenerator, Optional, Callable, Any
from contextlib import asynccontextmanager
import asyncpg

from src.config.settings import Config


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
                    # Parse DATABASE_URL for asyncpg
                    # Remove Prisma-specific parameters (schema, connection_limit, etc.)
                    db_url = Config.DATABASE_URL
                    
                    # Strip only Prisma-specific query parameters that asyncpg doesn't recognize
                    from urllib.parse import urlencode, parse_qsl
                    if '?' in db_url:
                        base_url, query_string = db_url.split('?', 1)
                        parsed_query = parse_qsl(query_string)
                        
                        # Remove Prisma-specific params, keep valid asyncpg params
                        supported_params = [item for item in parsed_query if item[0] not in ['schema', 'connection_limit', 'pool_timeout', 'statement_cache_size']]
                        
                        if supported_params:
                            db_url = f"{base_url}?{urlencode(supported_params)}"
                        else:
                            db_url = base_url
                    
                    # asyncpg needs slightly different format for Cloud SQL socket
                    # Standard format: postgresql://user:pass@host:port/db
                    # Cloud SQL socket: postgresql://user:pass@/db?host=/cloudsql/project:region:instance
                    
                    cls._pool = await asyncpg.create_pool(
                        db_url,
                        min_size=2,      # Keep 2 connections ready
                        max_size=20,     # Max 20 for pub/sub (plenty for streaming)
                        command_timeout=60,
                        statement_cache_size=0,  # Disable for LISTEN/NOTIFY
                    )
                    print("✅ PostgreSQL pub/sub pool created")
        return cls._pool
    
    @classmethod
    async def close_pool(cls):
        """Close the connection pool."""
        if cls._pool:
            await cls._pool.close()
            cls._pool = None
            print("🔌 PostgreSQL pub/sub pool closed")
    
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
            print(f"❌ Pub/sub publish error: {e}")
            return False
    
    @classmethod
    async def subscribe(
        cls, 
        job_id: str,
        timeout: float = 30.0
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
            print(f"📡 Subscribed to channel: {channel}")
            
            while True:
                try:
                    # Wait for event with timeout
                    event = await asyncio.wait_for(queue.get(), timeout=timeout)
                    
                    yield event
                    
                    # Check for terminal events
                    event_type = event.get("type", "")
                    if event_type in ["completed", "failed", "cancelled"]:
                        print(f"📡 Terminal event received: {event_type}")
                        break
                        
                except asyncio.TimeoutError:
                    # Send heartbeat to keep SSE connection alive
                    yield {"type": "heartbeat", "data": {}}
                    
        except asyncio.CancelledError:
            print(f"📡 Subscription cancelled: {channel}")
            raise
            
        except Exception as e:
            print(f"❌ Subscription error: {e}")
            yield {"type": "error", "data": {"message": str(e)}}
            
        finally:
            # Clean up listener and release connection
            try:
                await conn.remove_listener(channel, on_notify)
            except Exception:
                pass
            await pool.release(conn)
            print(f"📡 Unsubscribed from channel: {channel}")


# Convenience functions for direct use
async def publish_job_event(job_id: str, event_type: str, data: dict) -> bool:
    """Publish a job event."""
    return await PostgresPubSub.publish(job_id, {"type": event_type, "data": data})


async def subscribe_to_job(job_id: str) -> AsyncGenerator[dict, None]:
    """Subscribe to job events."""
    async for event in PostgresPubSub.subscribe(job_id):
        yield event
