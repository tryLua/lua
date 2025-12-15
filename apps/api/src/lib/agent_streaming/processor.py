"""
Stream Processor - Main orchestrator for the streaming library.

This is the ONLY class you need to use from this library.
It coordinates capture, persistence, and emission.

Usage:
    processor = StreamProcessor(db=db, project_id="xxx", message_id="yyy")
    
    async for event_type, data in agent.run_streaming(messages):
        sse_events = await processor.process(event_type, data)
        for event in sse_events:
            yield event.to_sse_string()
    
    # After streaming completes
    await processor.finalize()
"""

from typing import List, Optional, AsyncGenerator
from datetime import datetime

from .types import (
    ProcessedChunk,
    StreamSession,
    SSEEvent,
    StreamEventType,
)
from .capture import capture_chunk
from .persist import PersistenceManager
from .emit import emit_chunk_events, emit_session_complete, emit_interaction_log


class StreamProcessor:
    """
    Main processor that orchestrates the streaming pipeline.
    
    Flow:
        Raw Chunk → Capture → Persist → Emit
    """
    
    def __init__(
        self,
        db,
        project_id: str,
        message_id: str,
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        emit_raw_logs: bool = True,
    ):
        """
        Initialize the stream processor.
        
        Args:
            db: Prisma client
            project_id: Project ID for file storage
            message_id: Assistant message ID for activities
            user_id: Optional user ID
            conversation_id: Optional conversation ID
            emit_raw_logs: Whether to emit raw interaction_log events
        """
        self.db = db
        self.project_id = project_id
        self.message_id = message_id
        self.emit_raw_logs = emit_raw_logs
        
        # Initialize session state
        self.session = StreamSession(
            project_id=project_id,
            message_id=message_id,
            user_id=user_id,
            conversation_id=conversation_id,
        )
        
        # Initialize persistence manager
        self.persistence = PersistenceManager(
            db=db,
            project_id=project_id,
            message_id=message_id,
        )
        
        self._chunk_index = 0
    
    async def process(self, event_type: str, data: dict) -> List[SSEEvent]:
        """
        Process a single streaming chunk.
        
        Args:
            event_type: Event type from agent.run_streaming()
            data: Data payload
            
        Returns:
            List of SSE events to emit to frontend
        """
        # 1. Capture: Parse raw chunk
        chunk = capture_chunk(event_type, data, self._chunk_index)
        self._chunk_index += 1
        
        # 2. Update session state
        self.session.add_chunk(chunk)
        
        # 3. Persist: Save to database (async, don't block)
        try:
            await self.persistence.persist_chunk(chunk)
        except Exception:
            pass  # Non-fatal - don't crash streaming
        
        # 4. Emit: Generate SSE events
        events = list(emit_chunk_events(chunk))
        
        # Optionally emit raw interaction log
        if self.emit_raw_logs and event_type == "interaction_log":
            events.append(emit_interaction_log(chunk))
        
        return events
    
    async def finalize(self) -> SSEEvent:
        """
        Finalize the streaming session.
        Call this after the agent stream completes.
        
        Returns:
            Final session summary event
        """
        # Mark session as complete
        self.session.completed_at = datetime.utcnow()
        
        # Persist final session data
        await self.persistence.persist_session_final(self.session)
        
        # Return summary event
        return emit_session_complete(self.session)
    
    @property
    def full_text(self) -> str:
        """Get accumulated text content."""
        return self.session.full_text
    
    @property
    def sandbox_url(self) -> Optional[str]:
        """Get sandbox URL if available."""
        return self.session.sandbox_info.url if self.session.sandbox_info else None
    
    @property
    def sandbox_id(self) -> Optional[str]:
        """Get sandbox ID if available."""
        return self.session.sandbox_info.sandbox_id if self.session.sandbox_info else None
    
    @property
    def has_error(self) -> bool:
        """Check if session has error."""
        return self.session.error is not None
    
    @property
    def error(self) -> Optional[str]:
        """Get error message if any."""
        return self.session.error


async def process_agent_stream(
    agent,
    messages,
    db,
    project_id: str,
    message_id: str,
    sandbox=None,
    sandbox_url=None,
    user_id=None,
) -> AsyncGenerator[str, None]:
    """
    High-level helper to process an entire agent stream.
    
    This is a convenience function that wraps StreamProcessor
    for simple use cases.
    
    Args:
        agent: DeepAgent instance
        messages: Messages to send to agent
        db: Prisma client
        project_id: Project ID
        message_id: Assistant message ID
        sandbox: Optional existing sandbox
        sandbox_url: Optional sandbox URL
        user_id: Optional user ID
        
    Yields:
        SSE-formatted strings ready for streaming
    """
    processor = StreamProcessor(
        db=db,
        project_id=project_id,
        message_id=message_id,
        user_id=user_id,
    )
    
    try:
        async for event_type, data in agent.run_streaming(
            messages,
            sandbox=sandbox,
            sandbox_url=sandbox_url,
            user_id=user_id,
        ):
            events = await processor.process(event_type, data)
            for event in events:
                yield event.to_sse_string()
        
        # Finalize and emit summary
        final_event = await processor.finalize()
        yield final_event.to_sse_string()
        
    except GeneratorExit:
        # Clean shutdown
        pass
    except Exception as e:
        # Emit error event
        yield SSEEvent(
            event="error",
            data={"error": str(e)}
        ).to_sse_string()
