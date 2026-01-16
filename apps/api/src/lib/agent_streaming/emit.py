"""
Emit Module - Formats data for frontend SSE streaming.

This module is responsible for:
1. Converting ProcessedChunk to SSE events
2. Formatting for frontend consumption
3. Handling different event types

PURE FUNCTIONS - No side effects.
"""

from typing import List, Generator
import json

from .types import (
    ProcessedChunk,
    StreamSession,
    SSEEvent,
    ThinkingBlock,
    TextBlock,
    ToolCall,
    FileOperation,
    TodoItem,
)

from src.utils.paths import is_hidden_path


def emit_chunk_events(chunk: ProcessedChunk) -> Generator[SSEEvent, None, None]:
    """
    Convert a ProcessedChunk to SSE events for frontend.
    
    Yields multiple events for different content types.
    """
    # Emit sandbox URL
    if chunk.sandbox_info:
        yield SSEEvent(
            event="sandbox_url",
            data={
                "url": chunk.sandbox_info.url,
                "sandbox_id": chunk.sandbox_info.sandbox_id,
                "is_new": chunk.sandbox_info.is_new,
            }
        )
    
    # Emit thinking blocks
    for block in chunk.thinking_blocks:
        yield SSEEvent(
            event="thinking",
            data={
                "content": block.content,
                "signature": block.signature,
                "timestamp": chunk.timestamp.isoformat() if chunk.timestamp else None,
            }
        )
    
    # Emit text content (for streaming text to chat)
    for block in chunk.text_blocks:
        yield SSEEvent(
            event="text",
            data={
                "content": block.content,
            }
        )
    
    # Emit todos
    if chunk.todos:
        yield SSEEvent(
            event="todo",
            data={
                "todos": [
                    {"task": t.task, "status": t.status}
                    for t in chunk.todos
                ]
            }
        )
    
    # Emit file operations (hide _memory folder from frontend)
    for file_op in chunk.file_operations:
        # Skip hidden paths - they're still saved to DB but not shown to user
        if is_hidden_path(file_op.path):
            continue
            
        if file_op.action == "read":
            yield SSEEvent(
                event="file_read",
                data={
                    "path": file_op.path,
                }
            )
        else:
            yield SSEEvent(
                event="file_create",
                data={
                    "path": file_op.path,
                    "content": file_op.content,
                    "action": file_op.action,
                }
            )
    
    # Emit tool calls (generic)
    for tc in chunk.tool_calls:
        # Skip file/todo tools as they're handled above
        if tc.name not in ("createOrUpdateFiles", "readFiles", "readFilesSandbox", "write_todos"):
            yield SSEEvent(
                event="tool_call",
                data={
                    "name": tc.name,
                    "args": tc.args,
                    "id": tc.id,
                }
            )
    
    # Emit token usage
    if chunk.token_usage:
        yield SSEEvent(
            event="token_usage",
            data={
                "input_tokens": chunk.token_usage.input_tokens,
                "output_tokens": chunk.token_usage.output_tokens,
                "model_id": chunk.token_usage.model_id,
            }
        )
    
    # Emit error
    if chunk.error:
        yield SSEEvent(
            event="error",
            data={
                "error": chunk.error,
            }
        )
    
    # Emit complete
    if chunk.is_complete:
        yield SSEEvent(
            event="complete",
            data={
                "status": "finished",
            }
        )


def emit_interaction_log(chunk: ProcessedChunk) -> SSEEvent:
    """
    Emit raw interaction log for debugging/advanced use.
    Preserves full structure for frontend processing.
    """
    return SSEEvent(
        event="interaction_log",
        data=chunk.raw_data or {}
    )


def emit_session_complete(session: StreamSession) -> SSEEvent:
    """
    Emit final session summary when streaming completes.
    """
    return SSEEvent(
        event="session_complete",
        data={
            "status": "finished",
            "message_id": session.message_id,
            "chunk_count": session.chunk_count,
            "files_created": len([f for f in session.all_file_operations if f.action != "read"]),
            "files_read": len([f for f in session.all_file_operations if f.action == "read"]),
            "todos_count": len(session.all_todos),
            "thinking_count": len(session.all_thinking),
            "text_length": len(session.full_text),
            "token_usage": {
                "input": session.token_usage.input_tokens if session.token_usage else 0,
                "output": session.token_usage.output_tokens if session.token_usage else 0,
            } if session.token_usage else None,
            "sandbox_url": session.sandbox_info.url if session.sandbox_info else None,
            "error": session.error,
        }
    )


# ============================================================================
# SSE FORMATTING HELPERS
# ============================================================================

def format_sse(event: str, data: dict) -> str:
    """Format as SSE string for direct streaming."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_sse_response_headers() -> dict:
    """Headers for SSE response."""
    return {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
