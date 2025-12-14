"""
Capture Module - Extracts structured data from raw LangChain streaming chunks.

This module is responsible for:
1. Parsing raw agent chunks
2. Extracting thinking/reasoning blocks
3. Extracting tool calls
4. Extracting text content
5. Normalizing everything into ProcessedChunk

PURE FUNCTIONS - No side effects, no database, no network.

IMPORTANT (Dec 14, 2025):
=========================
This module extracts files from TWO different sources:

1. Tool CALLS (_extract_file_creates):
   - Extracts from tool call arguments (args.files)
   - HAS ACTUAL FILE CONTENT ✅
   - Example: {"path": "App.tsx", "content": "import React..."}
   - These are the source of truth for file persistence

2. Tool RESULTS (_extract_from_tool_result):
   - Extracts from tool result text (regex parsing)
   - NO FILE CONTENT, just paths ❌
   - Example: {"path": "App.tsx", "content": None}
   - Used for logging/tracking only

WHY BOTH?
---------
- Tool calls = What was REQUESTED to be created (with content)
- Tool results = Confirmation of what was ACTUALLY created (paths only)

THE KEY INSIGHT:
---------------
Both extraction methods create FileOperation objects, but only tool call
files have content. The persistence layer (persist.py) filters out files
without content to prevent empty overwrites.

See: /apps/api/BUGFIX_FILE_PERSISTENCE.md for full bug fix documentation
"""

from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
import json
import hashlib

from .types import (
    ProcessedChunk,
    StreamEventType,
    ThinkingBlock,
    TextBlock,
    ToolCall,
    FileOperation,
    TodoItem,
    TokenUsage,
    SandboxInfo,
    ToolName,
)


def capture_chunk(event_type: str, data: Dict[str, Any], chunk_index: int) -> ProcessedChunk:
    """
    Main entry point: Convert raw agent chunk to ProcessedChunk.
    
    Args:
        event_type: The event type from agent.run_streaming()
        data: The data payload from agent.run_streaming()
        chunk_index: Sequential index of this chunk
        
    Returns:
        ProcessedChunk with all extracted data
    """
    # Map string to enum
    try:
        stream_event = StreamEventType(event_type)
    except ValueError:
        stream_event = StreamEventType.INTERACTION_LOG  # Default
    
    # Initialize result
    result = ProcessedChunk(
        event_type=stream_event,
        chunk_index=chunk_index,
        timestamp=datetime.utcnow(),
        raw_data=data,
    )
    
    # Route to appropriate handler
    if event_type == "sandbox_url":
        result.sandbox_info = _extract_sandbox_info(data)
        
    elif event_type == "interaction_log":
        _extract_from_interaction_log(data, result)
        
    elif event_type == "token_usage":
        result.token_usage = _extract_token_usage(data)
        
    elif event_type == "error":
        result.error = data.get("error", str(data))
        
    elif event_type == "complete":
        result.is_complete = True
    
    return result


def _extract_sandbox_info(data: Dict[str, Any]) -> SandboxInfo:
    """Extract sandbox information."""
    return SandboxInfo(
        url=data.get("url", ""),
        sandbox_id=data.get("sandbox_id", ""),
        is_new=data.get("is_new", False),
    )


def _extract_token_usage(data: Dict[str, Any]) -> TokenUsage:
    """Extract token usage."""
    return TokenUsage(
        input_tokens=data.get("input_tokens", 0),
        output_tokens=data.get("output_tokens", 0),
        model_id=data.get("model_id", "unknown"),
    )


def _extract_from_interaction_log(data: Dict[str, Any], result: ProcessedChunk) -> None:
    """
    Extract all content from interaction_log event.
    Modifies result in-place.
    """
    # Handle model messages
    if "model" in data:
        model_data = data["model"]
        if "messages" in model_data:
            for msg in model_data["messages"]:
                _extract_from_message(msg, result)

    
    # Handle tool results (when tools finish executing)
    if "tools" in data:
        tools_data = data["tools"]
        if "messages" in tools_data:
            for msg in tools_data["messages"]:
                _extract_from_tool_result(msg, result)


def _extract_from_message(msg: Any, result: ProcessedChunk) -> None:
    """
    Extract content from a single message in the stream.
    Handles both string content and list content (for thinking models).
    Supports both dicts and LangChain Message objects.
    """
    content = ""
    tool_calls = []
    additional_kwargs = {}
    
    if isinstance(msg, dict):
        content = msg.get("content", "")
        tool_calls = msg.get("tool_calls", [])
        additional_kwargs = msg.get("additional_kwargs", {})
    else:
        # Handle LangChain Message objects
        content = getattr(msg, "content", "")
        tool_calls = getattr(msg, "tool_calls", [])
        additional_kwargs = getattr(msg, "additional_kwargs", {})
    
    # Content can be a string or a list of blocks
    if isinstance(content, str):
        # Simple text content
        if content.strip():
            result.text_blocks.append(TextBlock(
                content=content,
                chunk_index=result.chunk_index,
            ))
    
    elif isinstance(content, list):
        # List of content blocks (thinking models)
        for block in content:
            if isinstance(block, dict):
                _extract_content_block(block, result)
    
    # Extract tool calls
    if isinstance(tool_calls, list):
        for tc in tool_calls:
            if isinstance(tc, dict):
                _extract_tool_call(tc, result)
            else:
                # best-effort: handle tool call objects
                try:
                    _extract_tool_call({
                        "id": getattr(tc, "id", ""),
                        "name": getattr(tc, "name", ""),
                        "args": getattr(tc, "args", {}),
                        "type": getattr(tc, "type", None),
                    }, result)
                except Exception:
                    pass
    
    # Legacy: function_call in additional_kwargs
    function_call = additional_kwargs.get("function_call")
    if function_call:
        _extract_legacy_function_call(function_call, result)


def _extract_from_tool_result(msg: Any, result: ProcessedChunk) -> None:
    """
    Extract file paths from tool result messages.
    Tool results may contain file paths in their content text.
    
    IMPORTANT NOTE (Dec 14, 2025):
    ===============================
    This function extracts file paths from tool RESULTS (not tool CALLS).
    Tool results contain confirmation text like "Created files: App.tsx, Button.tsx"
    but DO NOT contain the actual file content.
    
    Example tool result content:
    "Successfully created the following files:\n- App.tsx\n- Button.tsx"
    
    We extract the paths using regex, but set content=None because:
    1. Tool results don't have file content (only tool calls do)
    2. These FileOperation objects are used for tracking/logging
    3. persist.py will SKIP these when saving to DB (see persist.py for the fix)
    
    WHY THIS FUNCTION EXISTS:
    -------------------------
    - Provides confirmation of what was actually created
    - Useful for logging and debugging
    - Can catch files that might be missed in tool call parsing
    
    THE CRITICAL DETAIL:
    -------------------
    FileOperation objects created here have content=None!
    This is INTENTIONAL and expected. The persistence layer (persist.py)
    filters these out to prevent overwriting files that have actual content.
    
    See: /apps/api/BUGFIX_FILE_PERSISTENCE.md for the full story
    """
    import re
    
    try:
        if isinstance(msg, dict):
            content = msg.get("content", "")
            tool_name = msg.get("name") or msg.get("tool_name")
        else:
            content = getattr(msg, "content", "")
            tool_name = getattr(msg, "name", None) or getattr(msg, "tool_name", None)
        
        # Extract file paths from createOrUpdateFiles results
        if tool_name == ToolName.CREATE_OR_UPDATE_FILES.value and isinstance(content, str) and content:
            paths = re.findall(r"[\w\-\/\.]+\.(?:tsx|ts|js|jsx|json|md|css|html)", content)
            for p in paths:
                # ⚠️ CRITICAL: content=None here because tool results don't have file content
                # These will be SKIPPED during persistence to prevent empty overwrites
                result.file_operations.append(FileOperation(
                    path=p,
                    content=None,  # No content in results, just path (by design!)
                    action="created",
                ))
    except Exception:
        pass  # Best-effort extraction


def _extract_content_block(block: Dict[str, Any], result: ProcessedChunk) -> None:
    """
    Extract a single content block from list content.
    Handles thinking, text, and other block types.
    """
    block_type = block.get("type", "")
    
    if block_type == "thinking":
        # Thinking/reasoning block
        thinking_content = block.get("thinking", "")
        signature = block.get("signature")
        if thinking_content:
            result.thinking_blocks.append(ThinkingBlock(
                content=thinking_content,
                signature=signature,
                chunk_index=result.chunk_index,
            ))
    
    elif block_type == "text":
        # Text block
        text_content = block.get("text", "")
        extras = block.get("extras", {})
        signature = extras.get("signature") if isinstance(extras, dict) else None
        if text_content:
            result.text_blocks.append(TextBlock(
                content=text_content,
                signature=signature,
                chunk_index=result.chunk_index,
            ))
    
    elif block_type == "reasoning":
        # Alternative reasoning format (OpenAI style)
        reasoning_content = block.get("reasoning", "")
        if reasoning_content:
            result.thinking_blocks.append(ThinkingBlock(
                content=reasoning_content,
                chunk_index=result.chunk_index,
            ))


def _extract_tool_call(tc: Dict[str, Any], result: ProcessedChunk) -> None:
    """
    Extract and process a tool call.
    Also extracts file operations and todos from tool args.
    """
    tool_id = tc.get("id", "")
    tool_name = tc.get("name", "")
    args = tc.get("args", {})
    
    # Parse args if string
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (json.JSONDecodeError, TypeError):
            args = {}
    
    # Create tool call record
    tool_call = ToolCall(
        id=tool_id,
        name=tool_name,
        args=args,
        chunk_index=result.chunk_index,
    )
    result.tool_calls.append(tool_call)
    
    # Extract specific data based on tool name
    if tool_name == ToolName.CREATE_OR_UPDATE_FILES.value:
        _extract_file_creates(args, result)
    
    elif tool_name == ToolName.READ_FILES.value:
        _extract_file_reads(args, result)
    
    elif tool_name == ToolName.WRITE_TODOS.value:
        _extract_todos(args, result)


def _extract_legacy_function_call(fc: Dict[str, Any], result: ProcessedChunk) -> None:
    """Extract from legacy function_call format."""
    name = fc.get("name", "")
    args_str = fc.get("arguments", "{}")
    
    try:
        args = json.loads(args_str) if isinstance(args_str, str) else args_str
    except (json.JSONDecodeError, TypeError):
        args = {}
    
    # Create tool call record
    tool_call = ToolCall(
        id=f"legacy_{result.chunk_index}",
        name=name,
        args=args,
        chunk_index=result.chunk_index,
    )
    result.tool_calls.append(tool_call)
    
    # Extract specific data
    if name == ToolName.CREATE_OR_UPDATE_FILES.value:
        _extract_file_creates(args, result)
    elif name == ToolName.READ_FILES.value:
        _extract_file_reads(args, result)
    elif name == ToolName.WRITE_TODOS.value:
        _extract_todos(args, result)


def _extract_file_creates(args: Dict[str, Any], result: ProcessedChunk) -> None:
    """Extract file creation operations."""
    files = args.get("files", [])
    if not isinstance(files, list):
        return
    
    # IMPORTANT (Dec 14, 2025):
    # =========================
    # This is the PRIMARY source of file content for persistence!
    # 
    # Tool calls contain the actual file content in args.files:
    # {
    #     "name": "createOrUpdateFiles",
    #     "args": {
    #         "files": [
    #             {"path": "App.tsx", "content": "import React from 'react'..."}
    #         ]
    #     }
    # }
    # 
    # WHY THIS IS CRITICAL:
    # - Tool CALLS have the actual file content ✅
    # - Tool RESULTS only have file paths, no content ❌
    # - These FileOperation objects (with content) get saved to database
    # - Files from tool results (without content) get skipped by persist.py
    #
    # See: /apps/api/BUGFIX_FILE_PERSISTENCE.md
    
    for f in files:
        if isinstance(f, dict):
            path = f.get("path", "")
            content = f.get("content", "")
            if path:
                # ✅ Real file content! This gets saved to DB
                result.file_operations.append(FileOperation(
                    path=path,
                    content=content,  # Actual file content from tool args
                    action="created",
                ))


def _extract_file_reads(args: Dict[str, Any], result: ProcessedChunk) -> None:
    """Extract file read operations."""
    paths = args.get("paths", [])
    if not isinstance(paths, list):
        return
    
    for path in paths:
        if isinstance(path, str) and path:
            result.file_operations.append(FileOperation(
                path=path,
                content=None,
                action="read",
            ))


def _extract_todos(args: Dict[str, Any], result: ProcessedChunk) -> None:
    """Extract todo items."""
    todos = args.get("todos", [])
    if not isinstance(todos, list):
        return
    
    for todo in todos:
        if isinstance(todo, dict):
            task = todo.get("task", todo.get("text", todo.get("label", "")))
            status = todo.get("status", "pending")
            if task:
                result.todos.append(TodoItem(
                    task=task,
                    status=status,
                ))
        elif isinstance(todo, str):
            result.todos.append(TodoItem(task=todo))


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def compute_content_hash(content: Any) -> str:
    """Compute hash for deduplication."""
    content_str = json.dumps(content, sort_keys=True, default=str)
    return hashlib.md5(content_str.encode()).hexdigest()[:12]


def is_duplicate(content: Any, seen_hashes: set) -> Tuple[bool, str]:
    """Check if content is a duplicate."""
    content_hash = compute_content_hash(content)
    is_dup = content_hash in seen_hashes
    return is_dup, content_hash
