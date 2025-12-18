from fastapi import APIRouter, HTTPException, Depends
from src.middleware import get_current_user, require_ownership
from src.database.client import db
from typing import Optional
import logging
import json

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/components", tags=["components"])

@router.get("/{user_id}")
async def get_user_components(
    user_id: str,
    limit: int = 50,
    offset: int = 0,
    category: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_ownership("user_id"))
):
    """
    Get all components saved by a user (from their library).
    Requires authentication and ownership verification.
    
    Args:
        user_id: The user's ID
        limit: Number of components to return (max 100)
        offset: Pagination offset
        category: Optional filter by component category (HERO, FEATURE, CTA, etc.)
    """
    # Validate query params
    if limit < 1 or limit > 100:
        limit = 50
    if offset < 0:
        offset = 0
        
    try:
        # Build the query
        where_clause = {"userId": user_id}
        
        # Apply category filter if provided
        if category:
            where_clause["category"] = category
        
        # Find components for this user
        components_list = await db.component.find_many(
            where=where_clause,
            order={"createdAt": "desc"},
            skip=offset,
            take=limit
        )
        
        components = []
        for component in components_list:
            # Parse structureJson to get the screenshot if it exists
            struct_data = {}
            if component.structureJson:
                try:
                    struct_data = json.loads(component.structureJson) if isinstance(component.structureJson, str) else component.structureJson
                except Exception:
                    pass
            
            components.append({
                "id": component.id,
                "category": component.category,
                "layout": component.layout,
                "visualDensity": component.visualDensity,
                "hasImage": component.hasImage,
                "hasVideo": component.hasVideo,
                "hasForm": component.hasForm,
                "hasBackgroundPattern": component.hasBackgroundPattern,
                "reactCode": component.reactCode,
                "description": component.description,
                # Fallback to structureJson for screenshot
                "screenshot": struct_data.get("component", {}).get("screenshot") or struct_data.get("screenshot"),
                "variantName": component.variantName,
                "savedAt": component.createdAt.isoformat() if component.createdAt else None,
                "createdAt": component.createdAt.isoformat() if component.createdAt else None,
                "updatedAt": component.updatedAt.isoformat() if component.updatedAt else None,
            })
        
        # Get total count for pagination
        total = await db.component.count(where=where_clause)
        
        return {
            "components": components,
            "total": total,
            "limit": limit,
            "offset": offset
        }
        
    except Exception as e:
        logger.error(f"Error fetching user components: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch components")
