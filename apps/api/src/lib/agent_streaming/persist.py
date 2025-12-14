"""
Persistence Module - Saves extracted data to database.

This module is responsible for:
1. Saving activities (thinking, todos, tool calls, file ops)
2. Saving project files
3. Updating messages
4. Handling deduplication

ISOLATED - Only depends on types and Prisma client.

CRITICAL BUG FIX (Dec 14, 2025):
=================================
This module contains THE FIX for the file persistence bug where files were
not being stored in the database despite being extracted correctly.

THE PROBLEM:
-----------
Files were being extracted from TWO sources:
1. Tool CALLS (with actual file content) - e.g., createOrUpdateFiles args
2. Tool RESULTS (just file paths, NO content) - e.g., "Created files: App.tsx"

The tool result files (without content) were OVERWRITING the tool call files
(with content), resulting in empty files or no files being saved.

THE SOLUTION:
------------
In _persist_files_created(), we now skip files that don't have content:
    if not file_op.content:
        continue  # Skip empty files from tool results

This prevents overwrites and ensures only files with actual content are saved.

ADDITIONAL FIXES:
----------------
1. Added timestamps to thinking blocks for UI timeline display
2. Fixed Activity messageId validation
3. Proper JSON serialization with Prisma Json type

See: /apps/api/BUGFIX_FILE_PERSISTENCE.md for detailed analysis
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
import hashlib
import json

from .types import (
    ProcessedChunk,
    StreamSession,
    ThinkingBlock,
    TextBlock,
    ToolCall,
    FileOperation,
    TodoItem,
    ActivityType,
)


def compute_hash(content: Any) -> str:
    """Compute a short hash for deduplication."""
    content_str = json.dumps(content, sort_keys=True, default=str)
    return hashlib.md5(content_str.encode()).hexdigest()[:12]


class PersistenceManager:
    """
    Manages database persistence for streaming data.
    
    Uses upsert patterns to handle duplicates gracefully.
    Each method is independent and can be called separately.
    """
    
    def __init__(self, db, project_id: str, message_id: str):
        """
        Args:
            db: Prisma client instance
            project_id: Project ID for file storage
            message_id: Message ID for activity storage
        """
        self.db = db
        self.project_id = project_id
        self.message_id = message_id
        self._seen_hashes: set = set()
        
        # Validate that we have required IDs for persistence
        self._can_persist_activities = bool(message_id and message_id.strip())
        self._can_persist_files = bool(project_id and project_id.strip())
        

    
    async def persist_chunk(self, chunk: ProcessedChunk) -> Dict[str, int]:
        """
        Persist all data from a processed chunk.
        REAL-TIME INCREMENTAL PERSISTENCE - saves immediately as events arrive.
        
        Returns:
            Dict with counts of items persisted
        """
        counts = {
            "thinking": 0,
            "todos": 0,
            "tool_calls": 0,
            "files_created": 0,
            "files_read": 0,
            "text_updated": 0,
        }
        
        # Persist text content incrementally (update message content in real-time)
        if chunk.text:
            try:
                # Get current message to append text
                existing = await self.db.message.find_unique(where={"id": self.message_id})
                if existing:
                    new_content = (existing.content or "") + chunk.text
                    await self.db.message.update(
                        where={"id": self.message_id},
                        data={"content": new_content}
                    )
                    counts["text_updated"] = 1
            except Exception:
                pass  # Non-fatal
        
        # Persist thinking blocks (include chunk timestamp for display)
        for block in chunk.thinking_blocks:
            if await self._persist_thinking(block, chunk.timestamp):
                counts["thinking"] += 1
        
        # Persist todos (upsert as single latest record)
        if chunk.todos:
            if await self._persist_todos(chunk.todos):
                counts["todos"] = len(chunk.todos)
        
        # Persist tool calls
        for tc in chunk.tool_calls:
            if await self._persist_tool_call(tc):
                counts["tool_calls"] += 1
        
        # Persist file operations
        created_files = [f for f in chunk.file_operations if f.action != "read"]
        read_files = [f for f in chunk.file_operations if f.action == "read"]
        
        if created_files:
            counts["files_created"] = await self._persist_files_created(created_files)
        
        if read_files:
            if await self._persist_files_read(read_files):
                counts["files_read"] = len(read_files)
        
        return counts
    
    async def persist_session_final(self, session: StreamSession) -> bool:
        """
        Persist final session data after streaming completes.
        Updates message content, token usage, etc.
        """
        try:
            # Update message with final content
            await self.db.message.update(
                where={"id": self.message_id},
                data={"content": session.full_text or "[AI completed task]"}
            )
            
            # Persist token usage as activity if present
            if session.token_usage:
                await self._persist_activity(
                    activity_type=ActivityType.TEXT.value,
                    key="token_usage",
                    content={
                        "input_tokens": session.token_usage.input_tokens,
                        "output_tokens": session.token_usage.output_tokens,
                        "model_id": session.token_usage.model_id,
                    }
                )
            
            return True
        except Exception as e:
            print(f"⚠️ Error persisting session final: {e}")
            return False
    
    # ========================================================================
    # PRIVATE PERSISTENCE METHODS
    # ========================================================================
    
    async def _persist_thinking(self, block: ThinkingBlock, timestamp) -> bool:
        """
        Persist a thinking block as activity. Includes timestamp for frontend display.
        
        FIXED (Dec 14, 2025):
        ====================
        Added timestamp to thinking block content for UI display.
        
        THE PROBLEM:
        -----------
        Thinking blocks were being saved without timestamps, making it impossible
        to show when the AI was thinking in the UI timeline.
        
        THE FIX:
        --------
        Include the chunk timestamp in the content JSON so the UI can display
        when each thinking block occurred during the streaming session.
        
        RESULT:
        -------
        Before: {"thinking": "Analyzing...", "signature": "...", "chunk_index": 0}
        After:  {"thinking": "...", "signature": "...", "chunk_index": 0, "timestamp": "2025-12-14T10:30:45.123Z"}
        
        UI can now show: "10:30 AM - AI is thinking: Analyzing the requirements..."
        
        See: /apps/api/BUGFIX_FILE_PERSISTENCE.md for full context
        """
        content = {
            "thinking": block.content,
            "signature": block.signature,
            "chunk_index": block.chunk_index,
            "timestamp": timestamp.isoformat() if timestamp is not None else None,  # ✅ Added for UI timeline
        }
        
        # Use hash for deduplication
        content_hash = compute_hash(content)
        if content_hash in self._seen_hashes:
            return False

        return await self._persist_activity(
            activity_type=ActivityType.THINKING.value,
            key=f"thinking_{content_hash}",
            content=content,
        )
    
    async def _persist_todos(self, todos: List[TodoItem]) -> bool:
        """
        Persist todos as a SINGLE activity (latest state).
        This replaces any previous todos for this message.
        """
        # Convert to list of dicts
        todos_data = [
            {"task": t.task, "status": t.status}
            for t in todos
        ]
        
        content = {"todos": todos_data}
        
        # Always use same key - upsert will replace
        return await self._persist_activity(
            activity_type=ActivityType.TODO.value,
            key="latest",
            content=content,
        )
    
    async def _persist_tool_call(self, tc: ToolCall) -> bool:
        """Persist a tool call as activity."""
        content = {
            "tool": tc.name,
            "args": tc.args,
            "tool_call_id": tc.id,
        }
        
        # Use hash for deduplication
        content_hash = compute_hash(content)
        if content_hash in self._seen_hashes:
            return False
        
        return await self._persist_activity(
            activity_type=ActivityType.TOOL_CALL.value,
            key=f"tc_{content_hash}",
            content=content,
        )
    
    async def _persist_files_created(self, files: List[FileOperation]) -> int:
        """
        Persist created/updated files to ProjectFile table.
        Also creates activity record.
        
        CRITICAL FIX (Dec 14, 2025):
        =============================
        This function had a bug where files were being overwritten with empty content.
        
        THE PROBLEM:
        -----------
        Files are extracted from TWO sources:
        1. Tool CALLS (args.files) - Have actual file content ✅
        2. Tool RESULTS (response text) - Only have file paths, NO content ❌
        
        Example sequence:
        Event 1: Tool Call → Extract FileOperation(path="App.tsx", content="import React...")
                 → Persist to DB ✅ (839 chars saved)
        
        Event 2: Tool Result → Extract FileOperation(path="App.tsx", content=None)
                 → OLD: Persist to DB with NULL content ❌ (OVERWRITES!)
                 → NEW: SKIP this operation ✅ (preserve existing content)
        
        THE FIX:
        --------
        Skip files without content - they came from tool result parsing and would
        overwrite existing files with empty content. Only persist files that have
        actual content (from tool calls).
        
        WHY IT WORKS:
        ------------
        - Tool calls always execute BEFORE tool results in the stream
        - Files with content get saved first (from tool calls)
        - Files without content get skipped (from tool results)
        - Database upsert never overwrites with empty content
        
        TESTING:
        --------
        Before fix: 6 file_create events → 0 files in DB
        After fix:  6 file_create events → 2 files in DB (with content)
        
        See: /apps/api/BUGFIX_FILE_PERSISTENCE.md for detailed analysis
        """
        # Skip if no valid project_id
        if not self._can_persist_files:
            return 0
            
        count = 0
        
        for file_op in files:
            # ✅ THE CRITICAL FIX: Skip files without content
            # These files came from tool RESULT parsing (just file paths, no content)
            # If we persist them, they would overwrite files from tool CALLS (with content)
            if not file_op.content:
                continue  # Preserve existing file content, don't overwrite with NULL
                
            try:
                await self.db.projectfile.upsert(
                    where={
                        "projectId_path": {
                            "projectId": self.project_id,
                            "path": file_op.path,
                        }
                    },
                    data={
                        "create": {
                            "projectId": self.project_id,
                            "path": file_op.path,
                            "content": file_op.content,
                        },
                        "update": {
                            "content": file_op.content,
                        }
                    }
                )
                count += 1
            except Exception as e:
                pass  # Non-fatal - don't crash streaming

        # Create activity for file operations (only for files with content)
        files_with_content = [f for f in files if f.content]
        if count > 0 and files_with_content:
            file_list = [{"path": f.path, "action": f.action} for f in files_with_content]
            await self._persist_activity(
                activity_type=ActivityType.FILE_CREATE.value,
                key=f"files_{compute_hash(file_list)}",
                content={"tool": "createOrUpdateFiles", "files": file_list}
            )
        
        return count
    
    async def _persist_files_read(self, files: List[FileOperation]) -> bool:
        """Persist file read activity."""
        paths = [f.path for f in files]
        
        content = {
            "tool": "readFiles",
            "files": paths,
        }
        
        content_hash = compute_hash(content)
        if content_hash in self._seen_hashes:
            return False
        
        return await self._persist_activity(
            activity_type=ActivityType.FILE_READ.value,
            key=f"read_{content_hash}",
            content=content,
        )
    
    async def _persist_activity(
        self,
        activity_type: str,
        key: str,
        content: Dict[str, Any],
    ) -> bool:
        """
        Core method to persist an activity with deduplication.
        """
        if not self._can_persist_activities:
            return False
            
        try:
            # The `key` combined with `messageId` and `type` should be unique (@@unique([messageId, type, key]))
            # Using upsert handles creation and updates atomically, preventing race conditions
            await self.db.activity.upsert(
                where={
                    "messageId_type_key": {
                        "messageId": self.message_id,
                        "type": activity_type,
                        "key": key,
                    }
                },
                create={
                    "messageId": self.message_id,
                    "key": key,
                    "type": activity_type,
                    "content": json.dumps(content),
                },
                update={
                    "content": json.dumps(content),
                },
            )
            return True
            
        except Exception as e:
            print(f"⚠️ Could not upsert activity for key '{key}': {e}")
            return False


# ============================================================================
# STANDALONE HELPER FUNCTIONS
# ============================================================================

async def persist_project_files(db, project_id: str, files: List[Dict[str, str]]) -> int:
    """Persist project files directly. Returns count of files persisted."""
    count = 0
    for file_data in files:
        path = file_data.get("path", "")
        content = file_data.get("content", "")
        if not path:
            continue
        try:
            await db.projectfile.upsert(
                where={"projectId_path": {"projectId": project_id, "path": path}},
                create={"projectId": project_id, "path": path, "content": content},
                update={"content": content, "updatedAt": datetime.utcnow()},
            )
            count += 1
        except Exception:
            pass
    return count


async def persist_activity(db, message_id: str, activity_type: str, content: Dict[str, Any]) -> bool:
    """Persist a single activity directly. Returns True if successful."""
    try:
        await db.activity.create(
            data={"messageId": message_id, "type": activity_type, "content": json.dumps(content)}
        )
        return True
    except Exception:
        return False
