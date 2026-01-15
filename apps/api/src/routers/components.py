from fastapi import APIRouter, HTTPException, Depends
from src.middleware import get_current_user, require_ownership
from src.database.client import db
from src.database.redis import redis_client
from src.config.settings import Config
from src.services.storage import storage_service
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
        cache_key = f"user:{user_id}:library_components:{limit}:{offset}:{category or 'ALL'}"
        cached = await redis_client.get(cache_key)
        if cached is not None:
            return cached

        # Use raw SQL to avoid fetching large component fields (reactCode/structureJson/embedding).
        rows = await db.query_raw(
            'SELECT c."id", c."category", c."layout", c."style", c."theme", c."screenshot", c."variantName", c."visualDensity", '
            'c."hasImage", c."hasVideo", c."hasForm", c."hasBackgroundPattern", c."description", c."tags", '
            'uc."savedAt", c."createdAt", c."updatedAt" '
            'FROM "user_components" uc '
            'JOIN "components" c ON c."id" = uc."componentId" '
            'WHERE uc."userId" = $1 '
            'ORDER BY uc."savedAt" DESC '
            'LIMIT $2 OFFSET $3',
            user_id,
            limit,
            offset,
        )

        # Filter by category if provided (keeps legacy behavior: total is not category-filtered).
        components = []
        for row in rows or []:
            if category and str(row.get("category")) != category:
                continue

            saved_at = row.get("savedAt")
            created_at = row.get("createdAt")
            updated_at = row.get("updatedAt")

            def _to_iso(v):
                if v is None:
                    return None
                # asyncpg/query_raw may return datetimes or already-serialized strings
                if hasattr(v, "isoformat"):
                    try:
                        return v.isoformat()
                    except Exception:
                        return str(v)
                return str(v)

            components.append(
                {
                    "id": row.get("id"),
                    "category": row.get("category"),
                    "layout": row.get("layout"),
                    "style": row.get("style"),
                    "theme": row.get("theme"),
                    "screenshot": storage_service.refresh_gcs_signed_url(row.get("screenshot")),
                    "variantName": row.get("variantName"),
                    "visualDensity": row.get("visualDensity"),
                    "hasImage": row.get("hasImage"),
                    "hasVideo": row.get("hasVideo"),
                    "hasForm": row.get("hasForm"),
                    "hasBackgroundPattern": row.get("hasBackgroundPattern"),
                    # Keep response shape stable for the web types.
                    # Prompt enrichment loads the source of truth server-side.
                    "reactCode": "",
                    "description": row.get("description"),
                    "tags": row.get("tags") or [],
                    "savedAt": _to_iso(saved_at),
                    "createdAt": _to_iso(created_at),
                    "updatedAt": _to_iso(updated_at),
                }
            )

        total = await db.user_components.count(where={"userId": user_id})

        payload = {"components": components, "total": total, "limit": limit, "offset": offset}
        await redis_client.set(cache_key, payload, ex=Config.REDIS_SHORT_TTL_SECONDS)
        return payload
        
    except Exception as e:
        logger.error(f"Error fetching user components: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch components")
