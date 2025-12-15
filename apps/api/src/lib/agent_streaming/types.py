"""
Type definitions for agent streaming.

These are the CONTRACTS between modules.
DO NOT MODIFY without updating all dependent modules.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum


# ============================================================================
# ENUMS
# ============================================================================

class StreamEventType(str, Enum):
    """Types of events that can come from the agent stream."""
    SANDBOX_URL = "sandbox_url"
    INTERACTION_LOG = "interaction_log"
    TOKEN_USAGE = "token_usage"
    ERROR = "error"
    COMPLETE = "complete"


class ActivityType(str, Enum):
    """Types of activities to persist."""
    THINKING = "thinking"
    TODO = "todo"
    TOOL_CALL = "tool_call"
    FILE_CREATE = "file_create"
    FILE_READ = "file_read"
    TEXT = "text"
    ERROR = "error"


class ToolName(str, Enum):
    """Known tool names from the agent."""
    CREATE_OR_UPDATE_FILES = "createOrUpdateFiles"
    READ_FILES = "readFiles"
    WRITE_TODOS = "write_todos"
    EXECUTE_COMMAND = "execute_command"
    GET_USER_LIBRARY = "getUserLibrary"


# ============================================================================
# DATA CLASSES - Captured from stream
# ============================================================================

@dataclass(frozen=True)
class ThinkingBlock:
    """Model's thinking/reasoning content."""
    content: str
    signature: Optional[str] = None
    chunk_index: int = 0


@dataclass(frozen=True)
class TextBlock:
    """Model's text response content."""
    content: str
    signature: Optional[str] = None
    chunk_index: int = 0


@dataclass(frozen=True)
class ToolCall:
    """A tool call from the model."""
    id: str
    name: str
    args: Dict[str, Any]
    chunk_index: int = 0


@dataclass(frozen=True)
class FileOperation:
    """A file operation (create/update/read)."""
    path: str
    content: Optional[str] = None  # None for reads
    action: Literal["created", "updated", "read"] = "created"


@dataclass(frozen=True)
class TodoItem:
    """A todo item from write_todos."""
    task: str
    status: Literal["pending", "in_progress", "done"] = "pending"


@dataclass(frozen=True)
class TokenUsage:
    """Token usage tracking."""
    input_tokens: int
    output_tokens: int
    model_id: str


@dataclass(frozen=True)
class SandboxInfo:
    """Sandbox information."""
    url: str
    sandbox_id: str
    is_new: bool


# ============================================================================
# AGGREGATED CHUNK DATA
# ============================================================================

@dataclass
class ProcessedChunk:
    """
    Result of processing a single streaming chunk.
    Contains all extracted data ready for persistence and emission.
    """
    event_type: StreamEventType
    chunk_index: int
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    # Content extracted from this chunk
    thinking_blocks: List[ThinkingBlock] = field(default_factory=list)
    text_blocks: List[TextBlock] = field(default_factory=list)
    tool_calls: List[ToolCall] = field(default_factory=list)
    file_operations: List[FileOperation] = field(default_factory=list)
    todos: List[TodoItem] = field(default_factory=list)
    
    # Special events
    sandbox_info: Optional[SandboxInfo] = None
    token_usage: Optional[TokenUsage] = None
    error: Optional[str] = None
    is_complete: bool = False
    
    # Raw data for debugging
    raw_data: Optional[Dict[str, Any]] = None


# ============================================================================
# SSE EVENT FOR FRONTEND
# ============================================================================

@dataclass(frozen=True)
class SSEEvent:
    """
    Server-Sent Event to emit to frontend.
    This is the FINAL format that goes over the wire.
    """
    event: str  # Event type name
    data: Dict[str, Any]  # JSON-serializable data
    
    def to_sse_string(self) -> str:
        """Convert to SSE format string."""
        import json
        return f"event: {self.event}\ndata: {json.dumps(self.data)}\n\n"


# ============================================================================
# SESSION STATE
# ============================================================================

@dataclass
class StreamSession:
    """
    Tracks state across an entire streaming session.
    This accumulates data from multiple chunks.
    """
    project_id: str
    message_id: str
    user_id: Optional[str] = None
    conversation_id: Optional[str] = None
    
    # Accumulated content
    full_text: str = ""
    all_thinking: List[ThinkingBlock] = field(default_factory=list)
    all_tool_calls: List[ToolCall] = field(default_factory=list)
    all_file_operations: List[FileOperation] = field(default_factory=list)
    all_todos: List[TodoItem] = field(default_factory=list)
    
    # Session state
    sandbox_info: Optional[SandboxInfo] = None
    token_usage: Optional[TokenUsage] = None
    chunk_count: int = 0
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    
    # Hash tracking for deduplication
    seen_activity_hashes: set = field(default_factory=set)
    
    def add_chunk(self, chunk: ProcessedChunk) -> None:
        """Add a processed chunk to the session state."""
        self.chunk_count += 1
        
        # Accumulate content
        for tb in chunk.text_blocks:
            self.full_text += tb.content
        
        self.all_thinking.extend(chunk.thinking_blocks)
        self.all_tool_calls.extend(chunk.tool_calls)
        self.all_file_operations.extend(chunk.file_operations)
        self.all_todos.extend(chunk.todos)
        
        # Update special events
        if chunk.sandbox_info:
            self.sandbox_info = chunk.sandbox_info
        if chunk.token_usage:
            self.token_usage = chunk.token_usage
        if chunk.error:
            self.error = chunk.error
        if chunk.is_complete:
            self.completed_at = datetime.utcnow()
