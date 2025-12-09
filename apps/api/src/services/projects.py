from typing import List, Optional, Dict, Any
from src.database.client import db
from src.sandbox.manager import SandboxManager
import logging

logger = logging.getLogger(__name__)

class ProjectService:
    @staticmethod
    async def get_user_projects(user_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all projects for a given user.
        """
        projects = await db.project.find_many(
            where={'userId': user_id},
            order={'createdAt': 'desc'}
        )
        return [p.model_dump() for p in projects]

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
        return project.model_dump()

    @staticmethod
    async def get_project_files(project_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all files for a given project.
        """
        files = await db.projectfile.find_many(
            where={'projectId': project_id}
        )
        return [f.model_dump() for f in files]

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
        files = await ProjectService.get_project_files(project_id)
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
        
        return url

    @staticmethod
    async def get_project_messages(project_id: str, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Fetch all messages for a given project, across all conversations.
        Ordered by creation time.
        """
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
        return [m.model_dump() for m in messages]
