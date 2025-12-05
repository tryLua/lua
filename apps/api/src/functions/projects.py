from typing import List, Optional, Dict, Any
from src.database.client import db

async def get_user_projects(user_id: str) -> List[Dict[str, Any]]:
    """
    Fetch all projects for a given user.
    """
    try:
        projects = await db.project.find_many(
            where={'userId': user_id},
            order={'createdAt': 'desc'}
        )
        return [p.model_dump() for p in projects]
    except Exception as e:
        print(f"Error fetching projects: {e}")
        return []

async def create_project(user_id: str, name: str, description: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Create a new project for a user.
    """
    try:
        project = await db.project.create(
            data={
                'userId': user_id,
                'name': name,
                'description': description or ""
            }
        )
        return project.model_dump()
    except Exception as e:
        print(f"Error creating project: {e}")
        return None

async def get_project_files(project_id: str) -> List[Dict[str, Any]]:
    """
    Fetch all files for a given project.
    """
    try:
        files = await db.projectfile.find_many(
            where={'projectId': project_id}
        )
        return [f.model_dump() for f in files]
    except Exception as e:
        print(f"Error fetching project files: {e}")
        return []

from src.sandbox.manager import SandboxManager

async def start_project_preview(project_id: str) -> Optional[str]:
    """
    Start a sandbox for a project, write files, and return the URL.
    Reuses existing sandbox if available, otherwise creates a new one.
    """
    try:
        print(f"🎬 Starting preview for project: {project_id}")
        
        # 1. Check if project has an existing sandbox
        project = await db.project.find_unique(where={'id': project_id})
        if not project:
            print(f"❌ Project not found: {project_id}")
            return None
            
        # 2. Fetch files
        files = await get_project_files(project_id)
        if not files:
            print(f"❌ No files found for project: {project_id}")
            return None
        
        print(f"📁 Found {len(files)} files to write")
        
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
        print(f"✅ Preview URL: {url}")
        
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
        
    except Exception as e:
        print(f"❌ Error starting preview: {e}")
        return None

async def get_project_messages(project_id: str) -> List[Dict[str, Any]]:
    """
    Fetch all messages for a given project, across all conversations.
    Ordered by creation time.
    """
    try:
        print(f"🔍 Fetching messages for project: {project_id}")
        # Fetch messages where the associated conversation belongs to the project
        messages = await db.message.find_many(
            where={
                'conversation': {
                    'projectId': project_id
                }
            },
            order={'createdAt': 'asc'},
            include={'activities': True}
        )
        print(f"✅ Found {len(messages)} messages")
        
        # Serialize
        return [m.model_dump() for m in messages]
    except Exception as e:
        print(f"Error fetching project messages: {e}")
        return []
