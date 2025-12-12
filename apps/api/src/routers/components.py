from fastapi import APIRouter, HTTPException, Depends
from src.middleware import get_current_user, require_ownership
from src.database.client import db
from typing import Optional
import logging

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
        
        # Find user with their saved components
        user_components = await db.user_components.find_many(
            where=where_clause,
            include={
                "components": True  # Include full component details
            },
            order={"savedAt": "desc"},
            skip=offset,
            take=limit
        )
        
        # Filter by category if provided
        components = []
        for uc in user_components:
            component = uc.components
            if component:
                # Apply category filter if specified
                if category and component.category != category:
                    continue
                    
                components.append({
                    "id": component.id,
                    "category": component.category,
                    "layout": component.layout,
                    "style": component.style,
                    "theme": component.theme,
                    "screenshot": component.screenshot,  # Add screenshot URL
                    "variantName": component.variantName,
                    "visualDensity": component.visualDensity,
                    "hasImage": component.hasImage,
                    "hasVideo": component.hasVideo,
                    "hasForm": component.hasForm,
                    "hasBackgroundPattern": component.hasBackgroundPattern,
                    "reactCode": component.reactCode,
                    "description": component.description,
                    "tags": component.tags,
                    "savedAt": uc.savedAt.isoformat() if uc.savedAt else None,
                    "createdAt": component.createdAt.isoformat() if component.createdAt else None,
                    "updatedAt": component.updatedAt.isoformat() if component.updatedAt else None,
                })
        
        # Get total count for pagination
        total = await db.user_components.count(where=where_clause)
        
        return {
            "components": components,
            "total": total,
            "limit": limit,
            "offset": offset
        }
        
    except Exception as e:
        logger.error(f"Error fetching user components: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch components")
