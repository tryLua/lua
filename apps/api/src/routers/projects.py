from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from typing import Optional
import logging
from src.middleware import get_current_user, verify_project_ownership
from src.services.projects import ProjectService
from src.database.client import db
from src.services.jobs import job_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])

MAX_PROJECT_NAME_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500

class CreateProjectRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=MAX_PROJECT_NAME_LENGTH)
    description: Optional[str] = Field(None, max_length=MAX_DESCRIPTION_LENGTH)

class UpdateVisibilityRequest(BaseModel):
    is_public: bool = Field(..., description="True for PUBLIC, False for PRIVATE")

@router.get("")
async def list_projects(
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List projects for a user (requires authentication)"""
    # Users can only list their own projects
    if user_id != current_user["id"]:
        raise HTTPException(status_code=403, detail="Can only list your own projects")
    return await ProjectService.get_user_projects(user_id)

@router.post("")
async def create_new_project(
    request: CreateProjectRequest,
    current_user: dict = Depends(get_current_user)
):
    """Create a new project (requires authentication)"""
    # Users can only create projects for themselves
    if request.user_id != current_user["id"]:
        raise HTTPException(status_code=403, detail="Can only create projects for yourself")
    project = await ProjectService.create_project(request.user_id, request.name, request.description)
    if not project:
        raise HTTPException(status_code=500, detail="Failed to create project")
    return project

@router.get("/{project_id}")
async def get_project(
    project_id: str,
    project: dict = Depends(verify_project_ownership)
):
    """Get project details (requires ownership)"""
    return project

@router.get("/{project_id}/files")
async def get_files(
    project_id: str,
    project: dict = Depends(verify_project_ownership),
    current_user: dict = Depends(get_current_user)
):
    """Get all files for a project (requires ownership)"""
    # Only include content if user is PRO
    is_pro = current_user.get("plan") == "PRO"
    return await ProjectService.get_project_files(project_id, include_content=is_pro)

@router.post("/{project_id}/preview")
async def preview_project(
    project_id: str,
    project: dict = Depends(verify_project_ownership)
):
    """Start a preview sandbox for the project (requires ownership)"""
    url = await ProjectService.start_project_preview(project_id, project)
    if not url:
        raise HTTPException(status_code=500, detail="Failed to start preview")
    return {"url": url}

@router.get("/{project_id}/messages")
async def get_messages(
    project_id: str,
    limit: int = 50,
    offset: int = 0,
    project: dict = Depends(verify_project_ownership)
):
    """Get conversation history for a project (requires ownership)"""
    return await ProjectService.get_project_messages(project_id, limit, offset)

@router.get("/{project_id}/active-job")
async def get_project_active_job(
    project_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get active job for a project (if any).
    
    Used by frontend to resume showing progress after page refresh.
    """
    # Verify ownership
    project = await db.project.find_unique(where={"id": project_id})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.userId != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not your project")
    
    job = await job_service.get_project_active_job(project_id)
    
    if not job:
        return {"active_job": None}
    
    return {"active_job": job}

@router.patch("/{project_id}/visibility")
async def update_project_visibility(
    project_id: str,
    request: UpdateVisibilityRequest,
    project: dict = Depends(verify_project_ownership),
    current_user: dict = Depends(get_current_user)
):
    """Update project visibility (requires ownership and PRO plan)"""
    # Only PRO users can change visibility
    if current_user.get("plan") != "PRO":
        raise HTTPException(status_code=403, detail="Changing project visibility is a Pro feature")

    try:
        visibility = "PUBLIC" if request.is_public else "PRIVATE"
        await db.project.update(
            where={"id": project_id},
            data={"visibility": visibility}
        )
        
        # Invalidate cache
        from src.database.redis import redis_client
        await redis_client.delete(f"user:{current_user['id']}:projects")
        
        return {"visibility": visibility, "is_public": request.is_public}
    except Exception as e: # Changed bare except to specific Exception
        logger.exception(f"Failed to update project visibility {project_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{project_id}/download")
async def download_project(
    project_id: str,
    project: dict = Depends(verify_project_ownership),
    current_user: dict = Depends(get_current_user)
):
    """Download project as zip (requires ownership and PRO plan)"""
    # Only PRO users can download
    if current_user.get("plan") != "PRO":
        raise HTTPException(status_code=403, detail="Downloading projects is a Pro feature")

    try:
        archive_content = await ProjectService.download_project(project_id, project)
        return Response(
            content=archive_content,
            media_type="application/gzip",
            headers={
                "Content-Disposition": f"attachment; filename=project-{project_id}.tar.gz"
            }
        )
    except Exception as e: # Changed bare except to specific Exception
        logger.exception(f"Failed to download project {project_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    project: dict = Depends(verify_project_ownership),
    current_user: dict = Depends(get_current_user)
):
    """Delete a project and all its data (requires ownership)"""
    try:
        await ProjectService.delete_project(project_id, current_user["id"], project)
        return {
            "message": "Project deleted successfully",
            "project_id": project_id
        }
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        # Project not found
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception(f"Failed to delete project {project_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
