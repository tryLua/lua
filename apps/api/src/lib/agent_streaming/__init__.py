"""
🏗️ LUNA AGENT STREAMING LIBRARY
================================

⚠️ NOTE: This library has been migrated to use LangGraph PostgreSQL Checkpointer.
The old manual persistence system (StreamProcessor, PersistenceManager) has been removed.

## Current Exports

This module now only exports:
- `format_sse()` - SSE formatting helper for streaming events
- Type definitions for compatibility

## Migration to LangGraph

The agent now uses:
- LangGraph PostgreSQL Checkpointer for automatic state persistence
- Automatic checkpoint creation after every agent step
- Built-in time-travel capabilities

See: src/database/checkpointer.py for the new system.

"""

# Only export SSE formatter
from .emit import format_sse

__all__ = [
    # SSE formatting
    "format_sse",
]

# Note: Old exports removed after LangGraph migration:
# - StreamProcessor (replaced by LangGraph checkpointer)
# - PersistenceManager (replaced by automatic checkpointing)
# - capture_chunk (no longer needed)
# - persist_activity (handled by LangGraph)
