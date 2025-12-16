"""
LangGraph PostgreSQL checkpointer singleton.

Provides automatic state persistence for agent execution with:
- Automatic checkpoint creation after every agent step
- Built-in time-travel (restore to any checkpoint)
- Thread-based versioning
"""
import os
from typing import Optional
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

_checkpointer: Optional[AsyncPostgresSaver] = None
_checkpointer_cm = None


async def get_checkpointer() -> AsyncPostgresSaver:
    """
    Get or create checkpointer singleton.
    
    Returns:
        AsyncPostgresSaver: LangGraph PostgreSQL checkpointer instance
    """
    global _checkpointer, _checkpointer_cm
    
    if _checkpointer is None:
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise ValueError("DATABASE_URL environment variable not set")
        
        # Remove unsupported query parameters (psycopg doesn't support 'schema' in URL)
        if "?" in database_url:
            database_url = database_url.split("?")[0]
        
        # Create context manager and enter it
        _checkpointer_cm = AsyncPostgresSaver.from_conn_string(database_url)
        _checkpointer = await _checkpointer_cm.__aenter__()
        
        # Ensure tables exist
        await _checkpointer.setup()
        
        print("✅ LangGraph checkpointer initialized")
    
    return _checkpointer


async def close_checkpointer():
    """Close checkpointer connection."""
    global _checkpointer, _checkpointer_cm
    
    if _checkpointer_cm:
        try:
            await _checkpointer_cm.__aexit__(None, None, None)
        except Exception as e:
            print(f"⚠️  Error closing checkpointer: {e}")
        finally:
            _checkpointer = None
            _checkpointer_cm = None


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
