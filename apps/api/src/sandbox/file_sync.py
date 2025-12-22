"""
Sandbox File Sync

Syncs files from E2B sandbox to database after generation completes.
This is the CORRECT approach to file persistence:

1. During generation: Agent writes files to sandbox
2. After generation: Read files FROM sandbox → Save to database
3. When loading project: Read from database → Write to sandbox

This avoids the timing issues in the old persist.py approach where
tool results would overwrite tool calls.

The sandbox is the source of truth during generation.
The database is the source of truth for persistence.
"""

import logging
from typing import Optional, List, Dict
from datetime import datetime, timezone
from e2b_code_interpreter import Sandbox

from src.database.client import db
from src.database.redis import redis_client
from src.sandbox.manager import SandboxManager

logger = logging.getLogger(__name__)


async def sync_sandbox_files_to_db(
    sandbox: Sandbox,
    project_id: str,
    base_path: str = "/home/user"
) -> List[Dict[str, str]]:
    """
    Sync all project files from sandbox to database.
    
    This should be called AFTER generation completes.
    Reads files from sandbox and upserts them to project_file table.
    
    Args:
        sandbox: The E2B sandbox instance
        project_id: The project ID
        base_path: Base path in sandbox (default: /home/user)
        
    Returns:
        List of synced files with path and status
    """
    synced_files = []
    
    try:
        # Get list of project files
        file_paths = SandboxManager.list_project_files(sandbox, base_path)
        
        if not file_paths:
            logger.info(f"No files found in sandbox for project {project_id}")
            return synced_files
        
        logger.info(f"📂 Found {len(file_paths)} files to sync from sandbox")
        
        for relative_path in file_paths:
            try:
                # Read file content from sandbox
                full_path = f"{base_path}/{relative_path}"
                content = SandboxManager.read_file(sandbox, full_path)
                
                if content is None:
                    logger.warning(f"  ⚠️ Could not read: {relative_path}")
                    continue
                
                # Upsert to database
                await db.projectfile.upsert(
                    where={
                        'projectId_path': {
                            'projectId': project_id,
                            'path': relative_path
                        }
                    },
                    data={
                        'create': {
                            'projectId': project_id,
                            'path': relative_path,
                            'content': content
                        },
                        'update': {
                            'content': content,
                            'updatedAt': datetime.now(timezone.utc)
                        }
                    }
                )
                
                synced_files.append({
                    'path': relative_path,
                    'status': 'synced',
                    'size': len(content)
                })
                logger.debug(f"  ✅ Synced: {relative_path} ({len(content)} chars)")
                
            except Exception as e:
                logger.warning(f"  ❌ Failed to sync {relative_path}: {e}")
                synced_files.append({
                    'path': relative_path,
                    'status': 'failed',
                    'error': str(e)
                })
        
        logger.info(f"✅ Synced {len([f for f in synced_files if f['status'] == 'synced'])} files to database")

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
        
    except Exception as e:
        logger.error(f"Failed to sync sandbox files: {e}")
    
    return synced_files


async def get_sandbox_for_project(project_id: str) -> Optional[Sandbox]:
    """
    Get the sandbox for a project (reconnect if exists).
    
    Returns:
        Sandbox instance or None
    """
    try:
        project = await db.project.find_unique(where={'id': project_id})
        
        if project and project.sandboxId:
            sandbox = SandboxManager.reconnect(project.sandboxId)
            return sandbox
    except Exception as e:
        logger.warning(f"Failed to get sandbox for project {project_id}: {e}")
    
    return None
