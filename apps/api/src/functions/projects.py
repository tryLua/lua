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
    """
    try:
        # 1. Fetch files
        files = await get_project_files(project_id)
        if not files:
            return None
            
        # 2. Create Sandbox
        sandbox = SandboxManager.create_sandbox()
        
        # 3. Write files
        for file in files:
            path = file.get('path')
            content = file.get('content')
            if path and content:
                # Ensure directory exists (simple approach)
                # E2B filesystem.write handles parent dirs? 
                # Usually yes, or we might need to mkdir.
                # Let's assume relative paths from /home/user
                full_path = f"/home/user/{path}"
                sandbox.files.write(full_path, content)
        
        # 4. Get URL
        url = SandboxManager.get_url(sandbox)
        return url
        
    except Exception as e:
        print(f"Error starting preview: {e}")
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
