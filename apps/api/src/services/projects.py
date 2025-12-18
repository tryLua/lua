from typing import List, Optional, Dict, Any
from src.database.client import db
from src.database.redis import redis_client
from src.sandbox.manager import SandboxManager
from e2b_code_interpreter import Sandbox
import logging

logger = logging.getLogger(__name__)

class ProjectService:
    @staticmethod
    async def get_user_projects(user_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all projects for a given user.
        """
        # 1. Check Cache
        cache_key = f"user:{user_id}:projects"
        cached_projects = await redis_client.get(cache_key)
        if cached_projects:
            return cached_projects

        projects = await db.project.find_many(
            where={'userId': user_id},
            order={'createdAt': 'desc'}
        )
        result = [p.model_dump() for p in projects]
        
        # 2. Set Cache (1 hour TTL)
        await redis_client.set(cache_key, result, ex=3600)
        
        return result

    @staticmethod
    async def create_project(user_id: str, name: str, description: Optional[str] = None) -> Dict[str, Any]:
        """
        Create a new project for a user.
        """
        from src.config import Plan

        user = await db.user.find_unique(where={"id": user_id})
        if not user:
            logger.error(f"User not found during project creation: {user_id}")
            raise ValueError("User not found")

        # Determine visibility and paid status based on user plan
        visibility = "PRIVATE" if user.plan == Plan.PRO else "PUBLIC"
        is_paid = user.plan == Plan.PRO

        logger.info(f"📝 Creating project for {user.plan} user: visibility={visibility}, isPaid={is_paid}")

        project = await db.project.create(
            data={
                'userId': user_id,
                'name': name,
                'description': description or "",
                'visibility': visibility,
                'isPaid': is_paid
            }
        )
        
        # Invalidate cache
        await redis_client.delete(f"user:{user_id}:projects")
        
        return project.model_dump()

    @staticmethod
    async def get_project_files(project_id: str, include_content: bool = True) -> List[Dict[str, Any]]:
        """
        Fetch all files for a given project.
        If include_content is False, the content field will be None.
        """
        files = await db.projectfile.find_many(
            where={'projectId': project_id}
        )
        
        result = []
        for f in files:
            file_data = f.model_dump()
            if not include_content:
                file_data['content'] = None
            result.append(file_data)
            
        return result

    @staticmethod
    async def start_project_preview(project_id: str, project: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """
        Start a sandbox for a project, write files, and return the URL.
        Reuses existing sandbox if available, otherwise creates a new one.
        """
        logger.info(f"🎬 Starting preview for project: {project_id}")
        
        # 1. Check if project has an existing sandbox
        if not project:
            project_model = await db.project.find_unique(where={'id': project_id})
            if not project_model:
                logger.error(f"❌ Project not found: {project_id}")
                raise ValueError(f"Project not found: {project_id}")
            project = project_model.model_dump()
            
        # 2. Fetch files
        files = await ProjectService.get_project_files(project_id, include_content=True)
        if not files:
            logger.warning(f"⚠️ No files found for project: {project_id}")
        
        logger.info(f"📁 Found {len(files)} files to write")
        
        # 3. Try to reuse existing sandbox or create new
        sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
            sandbox_id=project.get('sandboxId'),
            sandbox_expires_at=project.get('sandboxExpiresAt')
        )
        
        # 4. Write files to sandbox
        for file in files:
            path = file.get('path')
            content = file.get('content')
            if path and content:
                full_path = f"/home/user/{path}"
                sandbox.files.write(full_path, content)
        
        # 5. Get URL
        url = SandboxManager.get_url(sandbox)
        logger.info(f"✅ Preview URL: {url}")
        
        # 6. Update project with sandbox info if new
        if is_new:
            await db.project.update(
                where={'id': project_id},
                data={
                    'sandboxId': sandbox.sandbox_id,
                    'sandboxUrl': url,
                    'sandboxExpiresAt': expires_at
                }
            )
            # Invalidate project list cache
            if project.get('userId'):
                await redis_client.delete(f"user:{project['userId']}:projects")
        
        return url

    @staticmethod
    async def get_project_messages(project_id: str, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Fetch all messages for a given project, across all conversations.
        Ordered by creation time.
        """
        # 1. Check Cache
        cache_key = f"proj:{project_id}:msgs:{limit}:{offset}"
        cached_msgs = await redis_client.get(cache_key)
        if cached_msgs:
            return cached_msgs

        logger.info(f"🔍 Fetching messages for project: {project_id}")
        # Fetch messages where the associated conversation belongs to the project
        # Include conversation to get conversationId for checkpoint lookup
        messages = await db.message.find_many(
            where={
                'conversation': {
                    'projectId': project_id
                }
            },
            order=[{'createdAt': 'asc'}, {'role': 'desc'}],
            take=limit,
            skip=offset,
            include={
                'activities': True,
                'conversation': True
            }
        )
        logger.info(f"✅ Found {len(messages)} messages")
        
        # Debug: Log message IDs and roles
        for msg in messages:
            logger.info(f"  📨 Message: id={msg.id}, role={msg.role}, conversationId={msg.conversationId}")
        
        # PRODUCTION: Load activities from checkpoints (source of truth)
        # Checkpoints contain ALL activities including file reads
        import json
        from src.database.checkpoint_reader import get_checkpoint_interactions, InteractionType
        
        result = []
        for msg in messages:
            msg_dict = msg.model_dump()
            
            # Initialize thinking blocks and other activities
            thinking_blocks = []
            other_activities = []
            
            # Try to load from checkpoint first (contains file reads)
            # NOTE: Checkpoints are stored using assistant_message_id, so only lookup for assistant messages
            conversation_id = msg_dict.get('conversationId')
            message_id = msg_dict.get('id')
            role = msg_dict.get('role', 'user')
            
            checkpoint_activities = []
            if conversation_id and message_id and role == 'assistant':
                try:
                    checkpoint_data = await get_checkpoint_interactions(project_id, conversation_id, message_id)
                    if checkpoint_data and checkpoint_data.interactions:
                        logger.info(f"📦 Loaded {len(checkpoint_data.interactions)} interactions from checkpoint for message {message_id}")
                        
                        for interaction in checkpoint_data.interactions:
                            if interaction.type == InteractionType.THINKING:
                                thinking_blocks.append({
                                    'content': interaction.content,
                                    'timestamp': None,
                                    'signature': None
                                })
                            elif interaction.type == InteractionType.FILE_CREATE and interaction.files:
                                # Tool call for file creation
                                checkpoint_activities.append({
                                    'type': 'tool_call',
                                    'content': {
                                        'tool': 'createOrUpdateFiles',
                                        'files': [{'path': f.path, 'action': 'created'} for f in interaction.files]
                                    }
                                })
                            elif interaction.type == InteractionType.FILE_READ and interaction.paths:
                                # Tool call for file reading
                                checkpoint_activities.append({
                                    'type': 'tool_call',
                                    'content': {
                                        'tool': 'readFiles',
                                        'files': interaction.paths  # Array of file paths
                                    }
                                })
                except Exception as e:
                    logger.warning(f"Failed to load checkpoint activities for message {message_id}: {e}")
            
            # Fallback to database activities if no checkpoint
            if not checkpoint_activities and msg_dict.get('activities') and len(msg_dict['activities']) > 0:
                for activity in msg_dict['activities']:
                    try:
                        # Content is stored as JSON string, parse it back
                        if isinstance(activity.get('content'), str):
                            activity['content'] = json.loads(activity['content'])
                    except json.JSONDecodeError as e:
                        logger.warning(f"Failed to parse activity content: {e}")
                    
                    # Separate thinking blocks from other activities
                    if activity.get('type') == 'thinking':
                        # Transform thinking activity into thinking block format
                        content = activity.get('content', {})
                        # Handle both 'content' and 'thinking' keys in the content
                        thinking_text = content.get('content') or content.get('thinking', '')
                        if thinking_text:
                            thinking_blocks.append({
                                'content': thinking_text,
                                'timestamp': content.get('timestamp') or activity.get('createdAt'),
                                'signature': content.get('signature')
                            })
                    elif activity.get('type') == 'tool_call':
                        # Extract file operations from tool_call args
                        content = activity.get('content', {})
                        args = content.get('args', {})
                        tool_name = content.get('tool', '')
                        
                        # For file operation tools, move files from args to content level
                        if tool_name in ['createOrUpdateFiles', 'readFiles']:
                            files = args.get('files', [])
                            if files:
                                # Add files array directly to content for frontend consumption
                                content['files'] = files
                                activity['content'] = content
                        
                        other_activities.append(activity)
                    else:
                        other_activities.append(activity)
            
            # Use checkpoint activities if available, otherwise use database activities
            if checkpoint_activities:
                other_activities = checkpoint_activities
                logger.info(f"✅ Using checkpoint activities for message {message_id}")
            
            msg_dict['activities'] = other_activities
            msg_dict['thinkingBlocks'] = thinking_blocks
            
            # Debug log with thinking block details
            logger.info(f"📊 Message {msg_dict.get('id', 'unknown')}: "
                      f"{len(thinking_blocks)} thinking blocks, "
                      f"{len(other_activities)} activities")
            
            # Log activity details
            if other_activities:
                logger.info(f"📋 Activities for message:")
                for i, act in enumerate(other_activities):
                    tool = act.get('content', {}).get('tool', 'unknown')
                    logger.info(f"   [{i+1}] {act.get('type')} - {tool}")
            
            result.append(msg_dict)
        
        # 2. Set Cache (short TTL since messages change frequently)
        # Using 30 seconds TTL to balance performance vs freshness
        await redis_client.set(cache_key, result, ex=30)
        
        return result

    @staticmethod
    async def download_project(project_id: str, project: Optional[Dict[str, Any]] = None) -> Optional[bytes]:
        """
        Download the project as a zip file from the sandbox.
        """
        logger.info(f"📦 Downloading project: {project_id}")
        
        # 1. Get project
        if not project:
            project_model = await db.project.find_unique(where={'id': project_id})
            if not project_model:
                raise ValueError("Project not found")
            project = project_model.model_dump()
            
        # 2. Get or create sandbox
        sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
            sandbox_id=project.get('sandboxId'),
            sandbox_expires_at=project.get('sandboxExpiresAt')
        )
        
        if is_new:
            # Write files if new
            files = await ProjectService.get_project_files(project_id, include_content=True)
            for file in files:
                path = file.get('path')
                content = file.get('content')
                if path and content:
                    full_path = f"/home/user/{path}"
                    sandbox.files.write(full_path, content)
            
            # Update DB
            await db.project.update(
                where={'id': project_id},
                data={
                    'sandboxId': sandbox.sandbox_id,
                    'sandboxExpiresAt': expires_at
                }
            )

        # 3. Create archive using tar (available in Next.js sandbox)
        logger.info("Compressing project files...")
        
        # Create a Node.js script to zip the files using tar
        zip_script = """
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

// Use tar with options to skip permission errors and exclude special files
try {
    execSync('cd /home/user && tar -czf /home/user/.project.tar.gz --exclude=node_modules --exclude=.next --exclude=.git --exclude=.wh.* --exclude=.project.tar.gz --warning=no-file-changed --ignore-failed-read .', { 
        stdio: 'pipe' 
    });
    console.log('Created tar.gz successfully');
} catch (err) {
    // Tar returns exit code 1 even for warnings, check if file was created
    if (fs.existsSync('/home/user/.project.tar.gz')) {
        console.log('Archive created with warnings (expected)');
    } else {
        console.error('Tar failed:', err.message);
        process.exit(1);
    }
}
"""
        
        # Write the script to the sandbox (in /home/user which we have permissions for)
        sandbox.files.write("/home/user/.create_archive.js", zip_script)
        
        # Run the Node.js script
        logger.info("Running archive creation script...")
        try:
            result = sandbox.commands.run("node /home/user/.create_archive.js", timeout=120)
            logger.info(f"Archive creation output: {result.stdout if hasattr(result, 'stdout') else 'success'}")
        except Exception as archive_error:
            # Check if file was created despite the error
            logger.warning(f"Archive creation returned error (checking if file exists anyway): {archive_error}")
            try:
                # Try to check if the file exists
                check_result = sandbox.commands.run("test -f /home/user/.project.tar.gz && echo 'exists'")
                if 'exists' in (check_result.stdout if hasattr(check_result, 'stdout') else ''):
                    logger.info("Archive file was created successfully despite errors")
                else:
                    raise Exception(f"Failed to compress project files: {archive_error}")
            except Exception:
                raise Exception(f"Failed to compress project files: {archive_error}")
        
        logger.info("Archive created successfully, reading file...")
            
        # 4. Read tar.gz file as bytes
        try:
            archive_content = sandbox.files.read("/home/user/.project.tar.gz", format="bytes")
        except TypeError:
            # Older e2b versions might not support format parameter
            archive_content = sandbox.files.read("/home/user/.project.tar.gz")
        except Exception as read_error:
            logger.error(f"Failed to read archive file: {read_error}")
            raise Exception(f"Failed to read archive file: {read_error}")
        
        # Convert bytearray to bytes if needed
        if isinstance(archive_content, bytearray):
            archive_content = bytes(archive_content)
        
        logger.info(f"Archive file size: {len(archive_content) if archive_content else 0} bytes")
        
        # Cleanup
        try:
            sandbox.commands.run("rm /home/user/.project.tar.gz /home/user/.create_archive.js")
        except Exception:
            pass
        
        return archive_content

    @staticmethod
    async def delete_project(project_id: str, user_id: str, project: Optional[Dict[str, Any]] = None) -> bool:
        """
        Delete a project and all associated data.
        
        Steps:
        1. Verify project exists and user owns it
        2. Close sandbox if active
        3. Delete project (cascades to files, conversations, jobs)
        4. Invalidate Redis cache
        
        Returns True if successful
        """
        logger.info(f"🗑️ Deleting project {project_id} for user {user_id}")
        
        # 1. Verify project exists and ownership
        if not project:
            project_model = await db.project.find_unique(where={'id': project_id})
            if not project_model:
                logger.error(f"❌ Project not found: {project_id}")
                raise ValueError("Project not found")
            project = project_model.model_dump()
        
        if project.get('userId') != user_id:
            logger.error(f"❌ User {user_id} does not own project {project_id}")
            raise PermissionError("User does not own this project")
        
        # 2. Kill active sandbox if exists
        sandbox_id = project.get('sandboxId')
        if sandbox_id:
            try:
                logger.info(f"🔌 Attempting to kill sandbox: {sandbox_id}")
                sandbox = Sandbox.connect(sandbox_id)
                sandbox.kill()
                logger.info(f"✅ Killed sandbox {sandbox_id}")
            except Exception as e:
                logger.warning(f"⚠️ Failed to kill sandbox {sandbox_id}: {e}")
                # Continue with deletion anyway - sandbox will auto-expire
        
        # 3. Delete project (triggers cascades for files, conversations, messages, activities, jobs)
        try:
            await db.project.delete(where={'id': project_id})
            logger.info(f"✅ Project {project_id} deleted from database")
        except Exception as e:
            logger.error(f"❌ Failed to delete project from database: {e}")
            raise Exception(f"Failed to delete project: {e}")
        
        # 4. Invalidate Redis caches
        try:
            # Invalidate user's project list
            await redis_client.delete(f"user:{user_id}:projects")
            # Invalidate all project-specific caches
            await redis_client.delete_pattern(f"proj:{project_id}:*")
            logger.info(f"✅ Cache invalidated for project {project_id}")
        except Exception as e:
            logger.warning(f"⚠️ Failed to invalidate cache: {e}")
            # Not critical, continue
        
        logger.info(f"🎉 Project {project_id} ({project.get('name')}) deleted successfully")
        return True
