"""
Checkpoint Reader - Extract interactions from LangGraph checkpoints.

INDUSTRY STANDARD APPROACH:
- LangGraph checkpoints = Single source of truth for generation history
- All interactions captured: files, tool calls, thinking, messages
- No streaming detection needed (eliminates timing bugs)
- Read from checkpoints when needed (for activity display or file sync)

This module provides a modular, plug-and-play system for:
1. Extracting complete interaction history
2. Syncing files from checkpoints to database
3. Providing activity logs for frontend display
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timezone
import logging

from src.database.checkpointer import get_checkpointer, get_thread_id
from src.database.client import db
from src.database.redis import redis_client

logger = logging.getLogger(__name__)


class InteractionType(str, Enum):
    """Types of interactions that can occur during generation."""
    USER_MESSAGE = "user_message"
    AI_RESPONSE = "ai_response"
    THINKING = "thinking"
    FILE_CREATE = "file_create"
    FILE_READ = "file_read"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    ERROR = "error"


@dataclass
class FileInteraction:
    """Represents a file creation or update."""
    path: str
    content: str
    content_length: int


@dataclass
class Interaction:
    """Represents a single interaction during generation."""
    type: InteractionType
    content: Optional[str] = None
    tool_name: Optional[str] = None
    tool_args: Optional[Dict[str, Any]] = None
    files: List[FileInteraction] = field(default_factory=list)
    paths: List[str] = field(default_factory=list)


@dataclass
class CheckpointData:
    """Complete data extracted from a checkpoint."""
    thread_id: str
    checkpoint_id: Optional[str] = None
    timestamp: Optional[str] = None
    interactions: List[Interaction] = field(default_factory=list)
    files_created: List[FileInteraction] = field(default_factory=list)
    files_read: List[str] = field(default_factory=list)
    thinking_blocks: List[str] = field(default_factory=list)


async def get_checkpoint_interactions(
    project_id: str,
    conversation_id: str,
    message_id: str,
) -> Optional[CheckpointData]:
    """
    Read checkpoint and extract all interactions for a specific message.
    
    Args:
        project_id: The project ID
        conversation_id: The conversation ID  
        message_id: The message ID (user message that triggered generation)
    
    Returns:
        CheckpointData with all extracted interactions, or None if not found
    """
    checkpointer = await get_checkpointer()
    thread_id = get_thread_id(project_id, conversation_id, message_id)
    
    config = {'configurable': {'thread_id': thread_id}}
    checkpoint_tuple = await checkpointer.aget_tuple(config)
    
    if not checkpoint_tuple:
        return None
    
    checkpoint = checkpoint_tuple.checkpoint
    channel_values = checkpoint.get('channel_values', {})
    messages = channel_values.get('messages', [])
    
    result = CheckpointData(
        thread_id=thread_id,
        checkpoint_id=checkpoint.get('id'),
        timestamp=checkpoint.get('ts'),
    )
    
    for msg in messages:
        msg_type = type(msg).__name__
        
        if msg_type == 'HumanMessage':
            content = msg.content if hasattr(msg, 'content') else str(msg)
            result.interactions.append(Interaction(
                type=InteractionType.USER_MESSAGE,
                content=content[:1000] if isinstance(content, str) else str(content)[:1000]
            ))
            
        elif msg_type == 'AIMessage':
            # Extract thinking and text from content
            content = getattr(msg, 'content', '')
            
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        if block.get('type') == 'thinking':
                            thinking = block.get('thinking', '')
                            result.thinking_blocks.append(thinking)
                            result.interactions.append(Interaction(
                                type=InteractionType.THINKING,
                                content=thinking
                            ))
                        elif block.get('type') == 'text':
                            text = block.get('text', '')
                            if text:
                                result.interactions.append(Interaction(
                                    type=InteractionType.AI_RESPONSE,
                                    content=text
                                ))
            elif isinstance(content, str) and content:
                result.interactions.append(Interaction(
                    type=InteractionType.AI_RESPONSE,
                    content=content
                ))
            
            # Extract tool calls
            tool_calls = getattr(msg, 'tool_calls', None) or []
            for tc in tool_calls:
                # Handle both dict and object formats
                if isinstance(tc, dict):
                    name = tc.get('name', 'unknown')
                    args = tc.get('args', {})
                else:
                    name = getattr(tc, 'name', 'unknown')
                    args = getattr(tc, 'args', {})
                
                if name == 'createOrUpdateFiles':
                    files = args.get('files', []) if isinstance(args, dict) else []
                    file_interactions = []
                    
                    for f in files:
                        if isinstance(f, dict):
                            path = f.get('path', 'unknown')
                            file_content = f.get('content', '')
                            
                            fi = FileInteraction(
                                path=path,
                                content=file_content,
                                content_length=len(str(file_content))
                            )
                            file_interactions.append(fi)
                            result.files_created.append(fi)
                    
                    result.interactions.append(Interaction(
                        type=InteractionType.FILE_CREATE,
                        tool_name=name,
                        tool_args=args,
                        files=file_interactions
                    ))
                    
                elif name == 'readFiles':
                    paths = args.get('paths', []) if isinstance(args, dict) else []
                    result.files_read.extend(paths)
                    result.interactions.append(Interaction(
                        type=InteractionType.FILE_READ,
                        tool_name=name,
                        tool_args=args,
                        paths=paths
                    ))
                    
                else:
                    result.interactions.append(Interaction(
                        type=InteractionType.TOOL_CALL,
                        tool_name=name,
                        tool_args=args
                    ))
                    
        elif msg_type == 'ToolMessage':
            content = getattr(msg, 'content', '')
            result.interactions.append(Interaction(
                type=InteractionType.TOOL_RESULT,
                content=content[:500] if isinstance(content, str) else str(content)[:500]
            ))
    
    return result


async def get_files_from_checkpoint(
    project_id: str,
    conversation_id: str,
    message_id: str,
) -> List[Dict[str, Any]]:
    """
    Get just the files created/updated from a checkpoint.
    
    Returns a list of dicts with 'path' and 'content' keys.
    This is useful for persisting files to the database.
    """
    data = await get_checkpoint_interactions(project_id, conversation_id, message_id)
    
    if not data:
        return []
    
    files = []
    for fi in data.files_created:
        files.append({
            'path': fi.path,
            'content': fi.content,
        })
    
    return files


async def sync_files_from_checkpoint_to_db(
    project_id: str,
    conversation_id: str,
    message_id: str,
) -> Dict[str, Any]:
    """
    MODULAR FILE SYNC: Extract files from checkpoint and persist to database.
    
    This is the INDUSTRY STANDARD approach:
    1. LangGraph saves complete state to checkpoints (automatic)
    2. After generation, read files from checkpoint
    3. Upsert to project_file table for fast access
    
    Benefits:
    - No timing bugs (checkpoint is complete)
    - Single source of truth (checkpoint)
    - Reliable file persistence
    
    Returns:
        Dict with sync results: {
            'synced': int,
            'failed': int,
            'files': List[Dict]
        }
    """
    logger.info(f"Syncing files from checkpoint: {project_id}/{conversation_id}/{message_id}")
    
    try:
        # Extract files from checkpoint
        files = await get_files_from_checkpoint(project_id, conversation_id, message_id)
        
        if not files:
            logger.info("No files found in checkpoint")
            return {'synced': 0, 'failed': 0, 'files': []}
        
        synced_files = []
        failed_files = []
        
        for file_data in files:
            path = file_data['path']
            content = file_data['content']
            
            try:
                # Upsert to database
                await db.projectfile.upsert(
                    where={
                        'projectId_path': {
                            'projectId': project_id,
                            'path': path
                        }
                    },
                    data={
                        'create': {
                            'projectId': project_id,
                            'path': path,
                            'content': content
                        },
                        'update': {
                            'content': content,
                            'updatedAt': datetime.now(timezone.utc)
                        }
                    }
                )
                
                synced_files.append({
                    'path': path,
                    'status': 'synced',
                    'size': len(content)
                })
                logger.debug(f"✅ Synced: {path} ({len(content)} chars)")
                
            except Exception as e:
                logger.error(f"❌ Failed to sync {path}: {e}")
                failed_files.append({
                    'path': path,
                    'status': 'failed',
                    'error': str(e)
                })
                    
            # Invalidate cached file lists/content for this project.
            try:
                await redis_client.delete(f"proj:{project_id}:files:0")
                await redis_client.delete(f"proj:{project_id}:files:1")
            except Exception as e:
                logger.warning(
                    "Failed to invalidate project file cache for project %s: %s",
                    project_id,
                    e,
                )
        
        result = {
            'synced': len(synced_files),
            'failed': len(failed_files),
            'files': synced_files + failed_files
        }
        
        logger.info(f"✅ Checkpoint sync complete: {result['synced']} synced, {result['failed']} failed")
        return result
        
    except Exception as e:
        logger.error(f"❌ Checkpoint sync failed: {e}")
        return {'synced': 0, 'failed': 0, 'files': [], 'error': str(e)}


async def get_activity_from_checkpoint(
    project_id: str,
    conversation_id: str,
    message_id: str,
) -> List[Dict[str, Any]]:
    """
    Get activity log suitable for frontend display.
    
    Returns a list of activity items in a format the frontend expects.
    """
    data = await get_checkpoint_interactions(project_id, conversation_id, message_id)
    
    if not data:
        return []
    
    activities = []
    for interaction in data.interactions:
        activity = {
            'type': interaction.type.value,
        }
        
        if interaction.type == InteractionType.THINKING:
            activity['thinking'] = interaction.content
            
        elif interaction.type == InteractionType.FILE_CREATE:
            activity['files'] = [
                {'path': f.path, 'contentLength': f.content_length}
                for f in interaction.files
            ]
            
        elif interaction.type == InteractionType.FILE_READ:
            activity['paths'] = interaction.paths
            
        elif interaction.type == InteractionType.TOOL_CALL:
            activity['tool'] = interaction.tool_name
            
        elif interaction.type in (InteractionType.USER_MESSAGE, 
                                  InteractionType.AI_RESPONSE,
                                  InteractionType.TOOL_RESULT):
            activity['content'] = interaction.content
        
        activities.append(activity)
    
    return activities


async def list_checkpoints_for_project(project_id: str) -> List[Dict[str, Any]]:
    """
    List all checkpoints for a project.
    
    Returns basic info about each checkpoint (thread_id, timestamp, etc.)
    """
    from prisma import Prisma
    
    db = Prisma()
    await db.connect()
    
    try:
        # Query checkpoints table for this project
        # Thread IDs are in format: project_id:conversation_id:message_id
        results = await db.query_raw(
            """
            SELECT thread_id, checkpoint_id, 
                   (checkpoint->>'ts')::text as timestamp
            FROM checkpoints 
            WHERE thread_id LIKE $1
            ORDER BY (checkpoint->>'ts')::timestamptz DESC
            LIMIT 100
            """,
            f"{project_id}:%"
        )
        
        return [dict(r) for r in results]
    except Exception:
        return []
    finally:
        await db.disconnect()
