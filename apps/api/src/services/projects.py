from typing import List, Optional, Dict, Any
import time
import re
import secrets
from src.database.client import db
from src.database.redis import redis_client
from src.config.settings import Config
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
        
        # 2. Set Cache (long TTL; configurable)
        await redis_client.set(cache_key, result, ex=Config.REDIS_LONG_TTL_SECONDS)
        
        return result

    @staticmethod
    async def create_project(user_id: str, name: str, description: Optional[str] = None) -> Dict[str, Any]:
        """
        Create a new project for a user.
        """
        from src.config import Plan

        def _norm(text: str) -> str:
            return re.sub(r"\s+", " ", (text or "").strip()).lower()

        def _should_autogenerate_name(proposed_name: str, seed_text: Optional[str]) -> bool:
            n = (proposed_name or "").strip()
            if not n:
                return True

            n_lower = n.lower()
            if n_lower in {"new project", "project", "untitled", "untitled project"}:
                return True

            # Frontend currently generates name from prompt snippets; treat this as auto-generated.
            if n.endswith("..."):
                return True

            if seed_text:
                # If the provided name is a prefix of the prompt/description, it's almost certainly auto.
                if _norm(seed_text).startswith(_norm(n)):
                    return True

            return False

        def _generate_fallback_name() -> str:
            # Dependency-free fallback for cases where we can't extract enough
            # meaningful words from the first prompt.
            suffix = secrets.token_hex(2).upper()  # 4 hex chars
            return f"New Project {suffix}"

        def _extract_prompt_title(seed_text: Optional[str]) -> Optional[str]:
            """Best-effort: derive a short (2-word) title from the user's first prompt."""
            if not seed_text:
                return None

            text = (seed_text or "").strip()
            if not text:
                return None

            # Remove fenced code blocks, inline code, and URLs (often noisy).
            text = re.sub(r"```.*?```", " ", text, flags=re.S)
            text = re.sub(r"`[^`]*`", " ", text)
            text = re.sub(r"https?://\S+", " ", text)
            text = re.sub(r"\bwww\.\S+", " ", text)

            # Keep only alphanumerics; treat everything else as separators.
            text = re.sub(r"[^A-Za-z0-9]+", " ", text)
            words = [w for w in text.split() if w]

            stopwords = {
                "a",
                "an",
                "and",
                "are",
                "as",
                "at",
                "be",
                "build",
                "builder",
                "by",
                "can",
                "create",
                "design",
                "do",
                "for",
                "from",
                "generate",
                "i",
                "in",
                "is",
                "it",
                "landing",
                "make",
                "me",
                "my",
                "of",
                "on",
                "page",
                "please",
                "site",
                "the",
                "to",
                "want",
                "web",
                "website",
                "with",
                "you",
                "your",
            }

            picked: List[str] = []
            for raw in words:
                w = raw.lower()
                if w in stopwords:
                    continue
                if w.isdigit():
                    continue
                if len(w) <= 2:
                    continue
                picked.append(w)
                if len(picked) >= 2:
                    break

            if len(picked) >= 2:
                return f"{picked[0]} {picked[1]}".title()
            if len(picked) == 1:
                return f"{picked[0]} Project".title()
            return None

        user = await db.user.find_unique(where={"id": user_id})
        if not user:
            logger.error(f"User not found during project creation: {user_id}")
            raise ValueError("User not found")

        # If the client passes a prompt-derived name (common on first message), replace it with a
        # 2-word name derived from the user's first prompt (description). Dependency-free fallback.
        if _should_autogenerate_name(name, description):
            name = _extract_prompt_title(description) or _generate_fallback_name()

        clean_description = (description or "").strip() or ""

        # Determine visibility and paid status based on user plan
        visibility = "PRIVATE" if user.plan == Plan.PRO else "PUBLIC"
        is_paid = user.plan == Plan.PRO

        logger.info(f"📝 Creating project for {user.plan} user: visibility={visibility}, isPaid={is_paid}")

        project = await db.project.create(
            data={
                'userId': user_id,
                'name': name,
                'description': clean_description,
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
        cache_key = f"proj:{project_id}:files:{1 if include_content else 0}"
        cached_files = await redis_client.get(cache_key)
        if cached_files is not None:
            return cached_files

        files = await db.projectfile.find_many(
            where={'projectId': project_id}
        )
        
        result = []
        for f in files:
            file_data = f.model_dump()
            if not include_content:
                file_data['content'] = None
            result.append(file_data)

        # Short TTL (configurable): files change during generation/edits.
        await redis_client.set(cache_key, result, ex=Config.REDIS_SHORT_TTL_SECONDS)
            
        return result

    @staticmethod
    async def start_project_preview(project_id: str) -> Optional[str]:
        """
        Start a sandbox for a project, write files, and return the URL.
        Reuses existing sandbox if available, otherwise creates a new one.
        """
        logger.info(f"🎬 Starting preview for project: {project_id}")
        
        # 1. Check if project has an existing sandbox
        project = await db.project.find_unique(where={'id': project_id})
        if not project:
            logger.error(f"❌ Project not found: {project_id}")
            raise ValueError(f"Project not found: {project_id}")
            
        # 2. Fetch files
        files = await ProjectService.get_project_files(project_id, include_content=True)
        if not files:
            logger.warning(f"⚠️ No files found for project: {project_id}")
        
        logger.info(f"📁 Found {len(files)} files to write")
        
        # 3. Try to reuse existing sandbox or create new
        sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
            sandbox_id=project.sandboxId,
            sandbox_expires_at=project.sandboxExpiresAt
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
            # Invalidate per-project cache used by verify_project_ownership
            await redis_client.delete(f"proj:{project_id}:project")
            # Invalidate project list cache
            if project.userId:
                await redis_client.delete(f"user:{project.userId}:projects")
        
        return url

    @staticmethod
    async def get_project_messages(project_id: str, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Fetch all messages for a given project, across all conversations.
        Ordered by creation time.
        """
        start_total = time.perf_counter()

        # 1. Check Cache
        cache_key = f"proj:{project_id}:msgs:{limit}:{offset}"
        t0 = time.perf_counter()
        cached_msgs = await redis_client.get(cache_key)
        cache_get_ms = (time.perf_counter() - t0) * 1000.0
        if cached_msgs:
            return cached_msgs

        logger.info(f"🔍 Fetching messages for project: {project_id}")
        # Fetch messages where the associated conversation belongs to the project
        # Include conversation to get conversationId for checkpoint lookup
        t1 = time.perf_counter()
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
        query_ms = (time.perf_counter() - t1) * 1000.0
        logger.info(f"✅ Found {len(messages)} messages")

        # Debug logs can be very expensive (stdout I/O). Keep them at DEBUG.
        if logger.isEnabledFor(logging.DEBUG):
            for msg in messages:
                logger.debug(
                    "Message: id=%s, role=%s, conversationId=%s",
                    msg.id,
                    msg.role,
                    msg.conversationId,
                )
        
        # Fast path: use DB activities only.
        # Activities are persisted during job execution so we avoid expensive per-message checkpoint reads.
        import json
        
        t2 = time.perf_counter()
        result = []
        total_thinking_blocks = 0
        total_activities = 0
        for msg in messages:
            msg_dict = msg.model_dump()
            
            # Initialize thinking blocks and other activities
            thinking_blocks = []
            other_activities = []

            # Load from database activities
            if msg_dict.get('activities') and len(msg_dict['activities']) > 0:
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
            
            msg_dict['activities'] = other_activities
            msg_dict['thinkingBlocks'] = thinking_blocks

            total_thinking_blocks += len(thinking_blocks)
            total_activities += len(other_activities)

            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(
                    "Message %s: %s thinking blocks, %s activities",
                    msg_dict.get('id', 'unknown'),
                    len(thinking_blocks),
                    len(other_activities),
                )
            
            result.append(msg_dict)

        shape_ms = (time.perf_counter() - t2) * 1000.0
        
        # 2. Set Cache (short TTL since messages change frequently)
        # TTL is configurable via REDIS_SHORT_TTL_SECONDS.
        t3 = time.perf_counter()
        await redis_client.set(cache_key, result, ex=Config.REDIS_SHORT_TTL_SECONDS)
        cache_set_ms = (time.perf_counter() - t3) * 1000.0

        total_ms = (time.perf_counter() - start_total) * 1000.0
        if total_ms >= 250:
            logger.info(
                "⏱️  messages(project=%s, n=%s): cache_get=%.1fms query=%.1fms shape=%.1fms cache_set=%.1fms total=%.1fms (thinking=%s activities=%s)",
                project_id,
                len(result),
                cache_get_ms,
                query_ms,
                shape_ms,
                cache_set_ms,
                total_ms,
                total_thinking_blocks,
                total_activities,
            )
        
        return result

    @staticmethod
    async def download_project(project_id: str) -> Optional[bytes]:
        """
        Download the project as a zip file from the sandbox.
        """
        logger.info(f"📦 Downloading project: {project_id}")
        
        # 1. Get project
        project = await db.project.find_unique(where={'id': project_id})
        if not project:
            raise ValueError("Project not found")
            
        # 2. Get or create sandbox
        sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
            sandbox_id=project.sandboxId,
            sandbox_expires_at=project.sandboxExpiresAt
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
            # Invalidate per-project cache used by verify_project_ownership
            await redis_client.delete(f"proj:{project_id}:project")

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
    async def delete_project(project_id: str, user_id: str) -> bool:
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
        project = await db.project.find_unique(where={'id': project_id})
        if not project:
            logger.error(f"❌ Project not found: {project_id}")
            raise ValueError("Project not found")
        
        if project.userId != user_id:
            logger.error(f"❌ User {user_id} does not own project {project_id}")
            raise PermissionError("User does not own this project")
        
        # 2. Kill active sandbox if exists
        if project.sandboxId:
            try:
                logger.info(f"🔌 Attempting to kill sandbox: {project.sandboxId}")
                sandbox = Sandbox.connect(project.sandboxId)
                sandbox.kill()
                logger.info(f"✅ Killed sandbox {project.sandboxId}")
            except Exception as e:
                logger.warning(f"⚠️ Failed to kill sandbox {project.sandboxId}: {e}")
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
        
        logger.info(f"🎉 Project {project_id} ({project.name}) deleted successfully")
        return True
