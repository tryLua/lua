"""
🏗️ LUNA AGENT STREAMING LIBRARY
================================

A modular, isolated library for capturing and processing AI agent streams.
This module is designed to be INDEPENDENT and UNTOUCHABLE.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        AGENT STREAMING LIBRARY                       │
├─────────────────────────────────────────────────────────────────────┤
│                                                                       │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐              │
│  │  CAPTURE    │───▶│  TRANSFORM  │───▶│  PERSIST    │              │
│  │  (Raw Data) │    │  (Normalize)│    │  (Database) │              │
│  └─────────────┘    └─────────────┘    └─────────────┘              │
│         │                  │                  │                      │
│         ▼                  ▼                  ▼                      │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐              │
│  │   EMIT      │    │   EMIT      │    │   EMIT      │              │
│  │  (Frontend) │    │  (Frontend) │    │  (Frontend) │              │
│  └─────────────┘    └─────────────┘    └─────────────┘              │
│                                                                       │
└─────────────────────────────────────────────────────────────────────┘
```

## Quick Start

```python
from src.lib.agent_streaming import StreamProcessor

# Create processor
processor = StreamProcessor(db=db, project_id="xxx", message_id="yyy")

# Process each chunk
async for event_type, data in agent.run_streaming(messages):
    sse_events = await processor.process(event_type, data)
    for event in sse_events:
        yield event.to_sse_string()

# Finalize
final = await processor.finalize()
yield final.to_sse_string()
```

## Modules

1. **types.py** - Type definitions and data classes (CONTRACTS)
2. **capture.py** - Captures raw streaming chunks from LangChain agent
3. **persist.py** - Saves to database (independent of capture)
4. **emit.py** - Formats data for frontend SSE streaming
5. **processor.py** - Main orchestrator (ties everything together)

## Design Principles

1. **Isolation** - Each module works independently
2. **Immutability** - Data structures are frozen after creation
3. **Testability** - Each module can be tested in isolation
4. **No Side Effects** - Pure functions where possible
5. **Clear Contracts** - Well-defined input/output types
"""

# Main processor - this is all you need
from .processor import StreamProcessor, process_agent_stream

# Types - for type hints
from .types import (
    StreamEventType,
    ActivityType,
    ToolName,
    ProcessedChunk,
    StreamSession,
    SSEEvent,
    ThinkingBlock,
    TextBlock,
    ToolCall,
    FileOperation,
    TodoItem,
    TokenUsage,
    SandboxInfo,
)

# Individual modules - for advanced use
from .capture import capture_chunk, compute_content_hash
from .persist import PersistenceManager, persist_project_files, persist_activity
from .emit import emit_chunk_events, emit_session_complete, format_sse

__all__ = [
    # Main exports
    "StreamProcessor",
    "process_agent_stream",
    
    # Types
    "StreamEventType",
    "ActivityType",
    "ToolName",
    "ProcessedChunk",
    "StreamSession",
    "SSEEvent",
    "ThinkingBlock",
    "TextBlock",
    "ToolCall",
    "FileOperation",
    "TodoItem",
    "TokenUsage",
    "SandboxInfo",
    
    # Capture
    "capture_chunk",
    "compute_content_hash",
    
    # Persist
    "PersistenceManager",
    "persist_project_files",
    "persist_activity",
    
    # Emit
    "emit_chunk_events",
    "emit_session_complete",
    "format_sse",
]
