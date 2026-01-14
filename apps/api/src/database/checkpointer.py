"""
LangGraph PostgreSQL checkpointer singleton.

Provides automatic state persistence for agent execution with:
- Automatic checkpoint creation after every agent step
- Built-in time-travel (restore to any checkpoint)
- Thread-based versioning
"""
import asyncio
import logging
import os
from typing import Optional
from urllib.parse import parse_qsl, urlencode

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from src.config.settings import Config

logger = logging.getLogger(__name__)


def _get_int(key: str, default: int) -> int:
    """Get int from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return int(val)
        except ValueError:
            pass
    return default


# Pool configuration - keep LOW for Cloud SQL shared connection limits
# Cloud SQL small tier: ~100 max connections total across ALL instances
# With 5 Cloud Run instances, each should use at most ~15-20 connections
CHECKPOINTER_POOL_MIN_SIZE = _get_int("CHECKPOINTER_POOL_MIN_SIZE", 1)
CHECKPOINTER_POOL_MAX_SIZE = _get_int("CHECKPOINTER_POOL_MAX_SIZE", 3)

_lock = asyncio.Lock()

_pool: Optional[AsyncConnectionPool] = None
_checkpointer: Optional[AsyncPostgresSaver] = None


def _sanitize_database_url(database_url: str) -> str:
    """Return a psycopg-friendly DATABASE_URL.

    Prisma-style DATABASE_URLs sometimes include query params like `schema=...`.
    Psycopg doesn't understand `schema` as a DSN keyword, so we drop it but keep
    other query params (e.g., sslmode).
    """
    try:
        raw = (database_url or "").strip()
        # Some dotenv loaders keep surrounding quotes; strip them.
        if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
            raw = raw[1:-1]

        if "?" not in raw:
            return raw

        base_url, query_string = raw.split("?", 1)

        # Psycopg/libpq accepts only a limited set of URI query parameters.
        # Many managed providers (Prisma/Supabase/etc.) append extra params
        # (e.g. statement_cache_size, connection_limit) which psycopg rejects.
        #
        # To keep this robust as providers change, we keep only a conservative
        # allowlist of commonly-supported libpq/psycopg parameters.
        allow = {
            # SSL
            "sslmode",
            "sslrootcert",
            "sslcert",
            "sslkey",
            "sslcrl",
            "sslcompression",
            "sslsni",
            # Connection/session
            "host",  # Required for Cloud SQL Unix socket (e.g., host=/cloudsql/project:region:instance)
            "connect_timeout",
            "application_name",
            "target_session_attrs",
            "options",
            # Auth
            "passfile",
            "channel_binding",
            "gssencmode",
            "krbsrvname",
            "gsslib",
            "service",
        }

        parsed = parse_qsl(query_string, keep_blank_values=True)
        filtered: list[tuple[str, str]] = []
        kept_keys: set[str] = set()
        dropped_keys: set[str] = set()

        for k, v in parsed:
            kl = k.lower()
            if kl in allow:
                filtered.append((k, v))
                kept_keys.add(kl)
            else:
                dropped_keys.add(kl)

        # Safe debug: only log param names, never credentials.
        if dropped_keys:
            logger.info(
                "Sanitized DATABASE_URL for LangGraph checkpointer (kept=%s, dropped=%s)",
                sorted(kept_keys),
                sorted(dropped_keys),
            )

        new_query = urlencode(filtered, doseq=True)
        if new_query:
            return f"{base_url}?{new_query}"
        return base_url
    except Exception as e:
        logger.warning("Failed to sanitize database URL, falling back to original: %s", e)
        # Best effort: fall back to the original string.
        return database_url


async def _reset_unlocked(reason: str, exc: Exception | None = None) -> None:
    global _pool, _checkpointer

    if exc is not None:
        logger.warning("Resetting LangGraph checkpointer (%s): %s", reason, exc)
    else:
        logger.info("Resetting LangGraph checkpointer (%s)", reason)

    _checkpointer = None
    if _pool is not None:
        try:
            await _pool.close()
        except Exception as e:
            logger.warning("Error closing checkpointer pool: %s", e)
        finally:
            _pool = None


async def _ensure_pool_unlocked(database_url: str) -> AsyncConnectionPool:
    global _pool

    if _pool is not None:
        # Pools can't be re-opened once closed.
        if getattr(_pool, "closed", False):
            await _reset_unlocked("pool-closed")
        else:
            return _pool

    # NOTE: open=False to avoid the deprecation warning; open explicitly.
    pool = AsyncConnectionPool(
        database_url,
        open=False,
        min_size=CHECKPOINTER_POOL_MIN_SIZE,
        max_size=CHECKPOINTER_POOL_MAX_SIZE,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
    )
    await pool.open()
    _pool = pool
    return pool


async def get_checkpointer() -> AsyncPostgresSaver:
    """
    Get or create checkpointer singleton.
    
    Returns:
        AsyncPostgresSaver: LangGraph PostgreSQL checkpointer instance
    """
    global _checkpointer

    async with _lock:
        if _checkpointer is not None:
            # Fast path: if pool is alive, keep using the existing saver.
            if _pool is not None and not getattr(_pool, "closed", False):
                return _checkpointer
            await _reset_unlocked("pool-missing-or-closed")

        # Prefer DIRECT_URL for non-Prisma drivers (clean DSN, no prisma/provider params).
        database_url = Config.DIRECT_URL or Config.DATABASE_URL
        if not database_url:
            raise ValueError("DATABASE_URL is not configured")

        # Fallback: if DATABASE_URL contains provider/prisma query params, sanitize them.
        database_url = _sanitize_database_url(database_url)
        
        # Windows + Playwright requires ProactorEventLoop.
        # psycopg (async) requires SelectorEventLoop.
        # They are incompatible. Use MemorySaver on Windows for local dev.
        import sys
        if sys.platform == "win32":
            from langgraph.checkpoint.memory import MemorySaver
            logger.warning("⚠️ Windows detected: Using MemorySaver (in-memory) instead of Postgres to avoid ProactorEventLoop conflict with Playwright.")
            _checkpointer = MemorySaver()
            return _checkpointer

        pool = await _ensure_pool_unlocked(database_url)
        _checkpointer = AsyncPostgresSaver(conn=pool)

        # Ensure tables exist (idempotent)
        await _checkpointer.setup()

        logger.info("✅ LangGraph checkpointer initialized")
        return _checkpointer


async def close_checkpointer():
    """Close checkpointer connection."""
    async with _lock:
        await _reset_unlocked("explicit-close")


def get_thread_id(project_id: str, conversation_id: str, message_id: str) -> str:
    """
    Generate thread ID for checkpoint versioning.
    
    Format: project:conversation:message
    This allows tracking checkpoints per conversation thread.
    
    Args:
        project_id: Project ID
        conversation_id: Conversation ID
        message_id: Message ID
        
    Returns:
        Thread ID string
    """
    return f"{project_id}:{conversation_id}:{message_id}"
