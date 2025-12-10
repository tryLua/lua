from typing import List, Optional, Dict, Any
from src.database.client import db
from src.database.redis import redis_client
from src.sandbox.manager import SandboxManager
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
        # 1. Check Cache
        cache_key = f"proj:{project_id}:msgs:{limit}:{offset}"
        cached_msgs = await redis_client.get(cache_key)
        if cached_msgs:
            return cached_msgs

        logger.info(f"🔍 Fetching messages for project: {project_id}")
        # Fetch messages where the associated conversation belongs to the project
        messages = await db.message.find_many(
            where={
                'conversation': {
                    'projectId': project_id
                }
            },
            order={'createdAt': 'asc'},
            take=limit,
            skip=offset,
            include={
                'activities': True
            }
        )
        logger.info(f"✅ Found {len(messages)} messages")
        
        # Serialize
        result = [m.model_dump() for m in messages]
        
        # 2. Set Cache (1 hour TTL)
        await redis_client.set(cache_key, result, ex=3600)
        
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

        # 3. Install zip if needed and zip files
        logger.info("Compressing project files...")
        
        # Check if zip exists
        check_zip = sandbox.commands.run("which zip")
        if check_zip.exit_code != 0:
            logger.info("Installing zip...")
            # Try apt-get first (Debian/Ubuntu), then apk (Alpine)
            install_res = sandbox.commands.run("apt-get update && apt-get install -y zip")
            if install_res.exit_code != 0:
                sandbox.commands.run("apk add zip")
            
        # Zip /home/user contents, excluding node_modules and .next
        # We assume the app is in /home/user based on Dockerfile
        zip_cmd = sandbox.commands.run(
            "cd /home/user && zip -r /tmp/project.zip . -x 'node_modules/*' '.next/*' '.git/*'"
        )
        
        if zip_cmd.exit_code != 0:
            logger.error(f"Failed to zip project: {zip_cmd.stderr}")
            raise Exception("Failed to compress project files")
            
        # 4. Read zip file
        zip_content = sandbox.files.read("/tmp/project.zip")
        
        # Cleanup
        sandbox.commands.run("rm /tmp/project.zip")
        
        return zip_content
