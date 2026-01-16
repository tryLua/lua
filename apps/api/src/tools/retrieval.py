"""
Retrieval Tools for Lua AI Agent
Allows the agent to search for Design Systems and Components in the database.

Configurable via environment variables:
- EMBEDDING_MODEL: Model name for embeddings (default: models/text-embedding-004)
- SEARCH_COMPONENTS_DEFAULT_LIMIT: Default limit for component search (default: 3)
- SEARCH_TEMPLATES_DEFAULT_LIMIT: Default limit for template search (default: 20)
- SEARCH_DESIGN_SYSTEMS_DEFAULT_LIMIT: Default limit for design system search (default: 3)
- USER_LIBRARY_DEFAULT_LIMIT: Default limit for user library fetch (default: 10)
"""
from typing import List, Optional, Dict, Any
import os
import random
import secrets
import logging
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.database.client import db
from src.config.settings import Config
from src.utils.logging import get_logger
import json


logger = get_logger(__name__)


# =====================================================
# ENVIRONMENT CONFIGURATION
# =====================================================

def _get_int(key: str, default: int) -> int:
    """Get int from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return int(val)
        except ValueError:
            pass
    return default


def _get_str(key: str, default: str) -> str:
    """Get string from env with default."""
    return os.environ.get(key, default)


# Embedding model configuration
EMBEDDING_MODEL = _get_str("EMBEDDING_MODEL", "models/text-embedding-004")

# Default search limits
SEARCH_DESIGN_SYSTEMS_DEFAULT_LIMIT = _get_int("SEARCH_DESIGN_SYSTEMS_DEFAULT_LIMIT", 3)
SEARCH_COMPONENTS_DEFAULT_LIMIT = _get_int("SEARCH_COMPONENTS_DEFAULT_LIMIT", 3)
SEARCH_TEMPLATES_DEFAULT_LIMIT = _get_int("SEARCH_TEMPLATES_DEFAULT_LIMIT", 3)
USER_LIBRARY_DEFAULT_LIMIT = _get_int("USER_LIBRARY_DEFAULT_LIMIT", 10)


def _log_tool_use(tool_name: str, **kwargs: Any) -> None:
    """Lightweight console log for tool usage (intentionally print-based)."""
    try:
        payload: Dict[str, Any] = {k: v for k, v in kwargs.items() if v is not None}

        # Keep logs readable and avoid huge blobs.
        if isinstance(payload.get("query"), str):
            payload["query"] = payload["query"][:200]

        logger.debug(
            "tool_used %s",
            tool_name,
            extra={"tool": tool_name, **payload},
        )
    except Exception:
        logger.debug("tool_used %s", tool_name, extra={"tool": tool_name})

# --- Input Schemas ---

class SearchDesignSystemInput(BaseModel):
    query: str = Field(..., description="Semantic query for the design system (e.g., 'Dark mode fintech', 'Playful e-commerce').")
    limit: int = Field(default=SEARCH_DESIGN_SYSTEMS_DEFAULT_LIMIT, description="Number of results to return.")

    class Config:
        arbitrary_types_allowed = True

class SearchComponentInput(BaseModel):
    query: str = Field(..., description="Semantic query for the component (e.g., 'Bento grid hero', '3-column feature grid').")
    category: Optional[str] = Field(default=None, description="Filter by category (HERO, FEATURE, CTA, etc.)")
    layout: Optional[str] = Field(default=None, description="Filter by layout (GRID_3, SPLIT_LEFT, etc.)")
    visual_density: Optional[str] = Field(default=None, description="Filter by density (LOW, MEDIUM, HIGH)")
    has_image: Optional[bool] = Field(default=None, description="Filter components with images")
    has_form: Optional[bool] = Field(default=None, description="Filter components with forms")
    limit: int = Field(default=SEARCH_COMPONENTS_DEFAULT_LIMIT, description="Max candidates to consider (top N). One result is returned, randomly picked from these candidates.")

    class Config:
        arbitrary_types_allowed = True

class SearchWebsiteTemplateInput(BaseModel):
    query: str = Field(
        ..., description="Description of the landing page/website you want (used for semantic matching)."
    )
    theme: Optional[str] = Field(default=None, description="Theme filter (e.g., 'dark', 'light', 'minimal').")
    design: Optional[str] = Field(default=None, description="Design filter (e.g., 'bento', 'editorial', 'split hero').")
    style: Optional[str] = Field(default=None, description="Style filter (e.g., 'modern', 'playful', 'corporate').")
    industries: Optional[List[str]] = Field(
        default=None,
        description="Industries filter (e.g., ['fintech','saas']). Matches any overlap.",
    )
    tags: Optional[List[str]] = Field(
        default=None,
        description="Tags filter (e.g., ['landing','pricing','waitlist']). Matches any overlap.",
    )
    limit: int = Field(default=SEARCH_TEMPLATES_DEFAULT_LIMIT, description="Max candidates to consider (top N).")
    seed: Optional[int] = Field(
        default=None,
        description="Optional seed to make the random choice reproducible.",
    )

    class Config:
        arbitrary_types_allowed = True

class GetUserLibraryInput(BaseModel):
    user_id: str = Field(..., description="The user's ID to fetch library components from.")
    limit: int = Field(default=USER_LIBRARY_DEFAULT_LIMIT, description="Number of components to return.")

    class Config:
        arbitrary_types_allowed = True


class FindWebsiteTemplateInput(BaseModel):
    query: str = Field(..., description="Semantic query describing the landing page/template you want.")
    theme: Optional[str] = Field(default=None, description="Theme filter (e.g., 'dark', 'light', 'minimal').")
    design: Optional[str] = Field(default=None, description="Design filter (e.g., 'bento', 'editorial', 'split hero').")
    style: Optional[str] = Field(default=None, description="Style filter (e.g., 'modern', 'playful', 'corporate').")
    industries: Optional[List[str]] = Field(
        default=None,
        description="Industries filter (e.g., ['fintech','saas']). Matches any overlap.",
    )
    tags: Optional[List[str]] = Field(
        default=None,
        description="Tags filter (e.g., ['landing','pricing','waitlist']). Matches any overlap.",
    )
    filter_limit: int = Field(
        default=15,
        description="First-stage filter size (apply hard filters, then consider up to this many for semantic ranking).",
    )
    top_k: int = Field(
        default=8,
        description="Randomly pick one from the top K semantically-ranked templates (after filtering).",
    )
    seed: Optional[int] = Field(
        default=None,
        description="Optional seed to make the random choice reproducible.",
    )

    class Config:
        arbitrary_types_allowed = True


class GetWebsiteTemplateFileInput(BaseModel):
    template_id: str = Field(..., description="WebsiteTemplate ID.")
    file_path: str = Field(..., description="Relative file path (e.g., 'app/page.tsx', 'components/Hero.tsx').")

    class Config:
        arbitrary_types_allowed = True

# --- Tool Functions ---

async def search_design_systems(query: str, limit: int = SEARCH_DESIGN_SYSTEMS_DEFAULT_LIMIT) -> str:
    """
    Search for global design systems using vector similarity search.
    """
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        
        # Debug: Print API key status
        api_key = Config.GEMINI_API_KEY
        logger.debug(
            "Embedding API key status",
            extra={"has_api_key": bool(api_key)},
        )
        
        # Use configurable embedding model (default: text-embedding-004 with 768 dimensions)
        embeddings = GoogleGenerativeAIEmbeddings(
            model=EMBEDDING_MODEL,
            google_api_key=api_key,
            task_type="retrieval_query",
        )
        
        # Generate embedding for the query
        logger.debug("Generating embedding", extra={"query": query[:200] if isinstance(query, str) else str(query)})
        query_embedding = embeddings.embed_query(query)
        logger.debug("Embedding generated", extra={"dimensions": len(query_embedding)})
        
        # Use raw SQL for vector similarity search (pgvector)
        # Note: Prisma Python doesn't have native vector support yet, so we use raw SQL
        # FIX: Specify ds.id to avoid ambiguous column reference
        sql = """
            SELECT ds.id, w.domain, ds.industry, ds.mood, ds.description, ds.tokens, ds."globalRules",
                   1 - (ds.embedding <=> $1::vector) AS similarity
            FROM design_systems ds
            JOIN websites w ON ds."websiteId" = w.id
            WHERE ds.embedding IS NOT NULL
            ORDER BY ds.embedding <=> $1::vector
            LIMIT $2
        """
        
        results = await db.query_raw(sql, query_embedding, limit)
        
        if not results:
            return "No matching design systems found."
            
        formatted_results = []
        for row in results:
            formatted_results.append({
                "website": row["domain"],
                "industry": row["industry"],
                "mood": row["mood"],
                "description": row["description"],
                "similarity": float(row["similarity"]),
                "tokens": json.loads(row["tokens"]) if isinstance(row["tokens"], str) else row["tokens"],
                "global_rules": json.loads(row["globalRules"]) if isinstance(row["globalRules"], str) else row["globalRules"]
            })
            
        return json.dumps(formatted_results, indent=2)
        
    except Exception as e:
        logger.error("Error in search_design_systems", exc_info=True)
        import traceback
        traceback.print_exc()
        return f"Error searching design systems: {str(e)}"

async def search_components(
    query: str, 
    limit: int = SEARCH_COMPONENTS_DEFAULT_LIMIT, 
    category: Optional[str] = None,
    layout: Optional[str] = None,
    visual_density: Optional[str] = None,
    has_image: Optional[bool] = None,
    has_form: Optional[bool] = None
) -> str:
    """
    Two-stage hybrid search:
    Stage 1: Filter by category, layout, and feature flags (hard constraints)
    Stage 2: Vector similarity search on filtered results (semantic matching)
    """
    try:
        _log_tool_use(
            "searchComponents",
            query=query,
            limit=limit,
            category=category,
            layout=layout,
            visual_density=visual_density,
            has_image=has_image,
            has_form=has_form,
        )

        # We keep the existing UX of retrieving the top-N semantic matches (default: 3),
        # but we return only ONE component (picked randomly) so tool-calling produces a
        # single actionable result.
        limit = max(1, min(int(limit or SEARCH_COMPONENTS_DEFAULT_LIMIT), SEARCH_COMPONENTS_DEFAULT_LIMIT))
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        
        # Debug: Print API key status
        api_key = Config.GEMINI_API_KEY
        logger.debug("[searchComponents] Embedding API key status", extra={"has_api_key": bool(api_key)})
        
        # Use configurable embedding model (default: text-embedding-004 with 768 dimensions)
        embeddings = GoogleGenerativeAIEmbeddings(
            model=EMBEDDING_MODEL,
            google_api_key=api_key,
            task_type="retrieval_query",
        )
        
        # Stage 1: Build WHERE clause for hard filters
        # Note: category, layout, and visualDensity are PostgreSQL enums,
        # so we need to cast the text value to the enum type
        where_conditions = ["embedding IS NOT NULL"]
        params = []
        param_index = 1
        
        if category:
            # Cast to enum type: "ComponentCategory"
            where_conditions.append(f'"category" = ${param_index}::"ComponentCategory"')
            params.append(category)
            param_index += 1
        
        if layout:
            # Cast to enum type: "ComponentLayout"
            where_conditions.append(f'"layout" = ${param_index}::"ComponentLayout"')
            params.append(layout)
            param_index += 1
        
        if visual_density:
            # Cast to enum type: "VisualDensity"
            where_conditions.append(f'"visualDensity" = ${param_index}::"VisualDensity"')
            params.append(visual_density)
            param_index += 1
        
        if has_image is not None:
            where_conditions.append(f'"hasImage" = ${param_index}')
            params.append(has_image)
            param_index += 1
        
        if has_form is not None:
            where_conditions.append(f'"hasForm" = ${param_index}')
            params.append(has_form)
            param_index += 1
        
        where_clause = " AND ".join(where_conditions)
        
        # Stage 2: Generate query embedding for semantic search
        # Note: We already have the embeddings instance created above with the API key
        logger.debug(
            "[searchComponents] Generating embedding",
            extra={"query": query[:200] if isinstance(query, str) else str(query)},
        )
        query_embedding = embeddings.embed_query(query)
        logger.debug("[searchComponents] Embedding generated", extra={"dimensions": len(query_embedding)})
        
        # Add query embedding as next parameter
        params.insert(0, query_embedding)  # Put embedding as $1
        
        # Adjust param indices (shift by 1 since embedding is now $1)
        adjusted_where = where_clause
        for i in range(len(params) - 1, 0, -1):  # Start from end, skip embedding
            adjusted_where = adjusted_where.replace(f'${i}', f'${i + 1}')
        
        # Combined SQL: Filter first, then sort by similarity
        sql = f"""
            SELECT 
                id, category, layout, "variantName", "visualDensity",
                description, "hasImage", "hasVideo", "hasForm",
                "reactCode", "propsDefinition", screenshot, "structureJson",
                1 - (embedding <=> $1::vector) AS similarity
            FROM components
            WHERE {adjusted_where}
            ORDER BY embedding <=> $1::vector
            LIMIT ${len(params) + 1}
        """
        
        params.append(limit)
        
        results = await db.query_raw(sql, *params)
        
        if not results:
            filter_desc = []
            if category:
                filter_desc.append(f"category={category}")
            if layout:
                filter_desc.append(f"layout={layout}")
            filters = ", ".join(filter_desc) if filter_desc else "given filters"
            return f"No matching components found for query '{query}' with {filters}."
            
        picked = results[secrets.randbelow(len(results))]

        structure = picked.get("structureJson")
        if isinstance(structure, str):
            try:
                structure = json.loads(structure)
            except json.JSONDecodeError:
                structure = None
        offline_html = None
        if isinstance(structure, dict):
            offline_html = structure.get("offlineHtml")

        selected = {
            "category": picked["category"],
            "layout": picked["layout"],
            "variant_name": picked["variantName"],
            "visual_density": picked["visualDensity"],
            "description": picked["description"],
            "has_image": picked["hasImage"],
            "has_video": picked["hasVideo"],
            "has_form": picked["hasForm"],
            "similarity": float(picked["similarity"]),
            "react_code": picked["reactCode"],
            "screenshot": picked.get("screenshot"),
            "offline_html": offline_html,
            "props": [],
        }

        props_definition = picked.get("propsDefinition")
        if props_definition:
            try:
                selected["props"] = json.loads(props_definition)
            except json.JSONDecodeError:
                selected["props"] = []

        # Keep response shape compatible (JSON array), but ensure it contains exactly one item.
        return json.dumps([selected], indent=2)
        
    except Exception as e:
        return f"Error searching components: {str(e)}"


async def search_website_templates(
    query: str,
    limit: int = SEARCH_TEMPLATES_DEFAULT_LIMIT,
    theme: Optional[str] = None,
    design: Optional[str] = None,
    style: Optional[str] = None,
    industries: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    seed: Optional[int] = None,
) -> str:
    """Search website/landing-page templates stored as full HTML.

    Behavior:
    - Fetches up to `limit` best candidates (semantic if embeddings exist).
    - Randomly selects 1 from the top-N so repeated prompts can yield variety.
    - Returns ONLY the selected template as a single JSON object (no candidates list).
    """
    try:
        _log_tool_use(
            "searchWebsiteTemplates",
            query=query,
            limit=limit,
            theme=theme,
            design=design,
            style=style,
            industries=industries,
            tags=tags,
            seed=seed,
        )
        from src.services.storage import storage_service

        limit = max(1, min(int(limit or SEARCH_TEMPLATES_DEFAULT_LIMIT), SEARCH_TEMPLATES_DEFAULT_LIMIT))
        industries = [i.strip() for i in (industries or []) if i and i.strip()]
        tags = [t.strip() for t in (tags or []) if t and t.strip()]

        query_embedding = None
        try:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            api_key = Config.GEMINI_API_KEY
            if api_key:
                embeddings = GoogleGenerativeAIEmbeddings(
                    model="models/text-embedding-004",
                    google_api_key=api_key,
                    task_type="retrieval_query",
                )
                query_embedding = embeddings.embed_query(query)
        except Exception as e:
            logger.warning(
                "[searchWebsiteTemplates] Embedding generation failed; falling back to keyword search",
                extra={"error": str(e)},
            )
            query_embedding = None

        rows: List[Dict[str, Any]] = []

        if query_embedding is not None:
            # Vector similarity search via raw SQL (pgvector)
            sql = """
                SELECT
                  wt.id,
                  wt.label,
                  wt.html,
                                    wt."htmlStorageKey" as "htmlStorageKey",
                                    wt."htmlPreview" as "htmlPreview",
                  wt.description,
                  wt.theme,
                  wt.design,
                  wt.style,
                  wt."colorPalette" as "colorPalette",
                  wt.typography,
                  wt."vectorHints" as "vectorHints",
                  wt.industries,
                  wt.tags,
                  wt."sourceUrl" as "sourceUrl",
                  wt.screenshot,
                  1 - (wt.embedding <=> $1::vector) AS similarity
                FROM website_templates wt
                WHERE wt.embedding IS NOT NULL
                  AND ($3::text IS NULL OR wt.theme ILIKE ('%' || $3 || '%'))
                  AND ($4::text IS NULL OR wt.design ILIKE ('%' || $4 || '%'))
                  AND ($5::text IS NULL OR wt.style ILIKE ('%' || $5 || '%'))
                  AND (cardinality($6::text[]) = 0 OR wt.industries && $6::text[])
                  AND (cardinality($7::text[]) = 0 OR wt.tags && $7::text[])
                ORDER BY wt.embedding <=> $1::vector
                LIMIT $2
            """
            rows = await db.query_raw(
                sql,
                query_embedding,
                limit,
                theme,
                design,
                style,
                industries,
                tags,
            )
        else:
            # Keyword fallback (no embeddings yet)
            where: Dict[str, Any] = {}
            if theme:
                where["theme"] = {"contains": theme, "mode": "insensitive"}
            if design:
                where["design"] = {"contains": design, "mode": "insensitive"}
            if style:
                where["style"] = {"contains": style, "mode": "insensitive"}
            if industries:
                where["industries"] = {"hasSome": industries}
            if tags:
                where["tags"] = {"hasSome": tags}

            # If no structured filters were provided, search description/label for the query string.
            if not where:
                where = {
                    "OR": [
                        {"label": {"contains": query, "mode": "insensitive"}},
                        {"description": {"contains": query, "mode": "insensitive"}},
                        {"theme": {"contains": query, "mode": "insensitive"}},
                        {"style": {"contains": query, "mode": "insensitive"}},
                    ]
                }

            rows = await db.websitetemplate.find_many(
                where=where,
                take=limit,
                order={"updatedAt": "desc"},
            )
            # Prisma model objects -> dict-like
            rows = [r.model_dump() if hasattr(r, "model_dump") else dict(r) for r in rows]

        if not rows:
            return "No matching website templates found."

        # Pick one randomly from the top-N.
        if seed is not None:
            rng = random.Random(int(seed))
            picked = rng.choice(rows)
        else:
            picked = rows[secrets.randbelow(len(rows))]

        # Prefer GCS-backed HTML when present
        picked_html = picked.get("html")
        storage_key = picked.get("htmlStorageKey")
        if (not picked_html) and storage_key and storage_service.is_gcp_enabled():
            downloaded = storage_service.download_text(storage_key)
            if downloaded:
                picked_html = downloaded
        if not picked_html:
            picked_html = picked.get("htmlPreview")

        # Return only the selected template (no candidates list needed)
        selected = {
            "id": picked.get("id"),
            "label": picked.get("label"),
            "html": picked_html,
            "description": picked.get("description"),
            "theme": picked.get("theme"),
            "design": picked.get("design"),
            "style": picked.get("style"),
            "color_palette": picked.get("colorPalette"),
            "typography": picked.get("typography"),
            "vector_hints": picked.get("vectorHints"),
            "industries": picked.get("industries"),
            "tags": picked.get("tags"),
            "source_url": picked.get("sourceUrl"),
        }

        return json.dumps(selected, indent=2)

    except Exception as e:
        logger.error("Error in search_website_templates", exc_info=True)
        import traceback

        traceback.print_exc()
        return f"Error searching website templates: {str(e)}"

async def get_user_library(user_id: str, limit: int = USER_LIBRARY_DEFAULT_LIMIT) -> str:
    """
    Fetch components from a user's personal library (saved components).
    Use this when the user mentions "my library", "my saved components", or wants
    to use components they've captured before.
    """
    try:
        logger.debug("Fetching user library", extra={"user_id": user_id, "limit": limit})
        
        # Query user's saved components with full component details
        user_components = await db.user_components.find_many(
            where={"userId": user_id},
            include={"component": True},
            order={"savedAt": "desc"},
            take=limit
        )
        
        if not user_components:
            return f"User has no saved components in their library. Suggest using searchComponents to find components from the global database instead."
        
        formatted_results = []
        for uc in user_components:
            comp = uc.component
            if comp:
                # Include FULL react code for replication
                formatted_results.append({
                    "category": comp.category,
                    "layout": comp.layout,
                    "style": comp.style,
                    "theme": comp.theme,
                    "variant_name": comp.variantName,
                    "visual_density": comp.visualDensity,
                    "description": comp.description,
                    "tags": comp.tags,
                    "has_image": comp.hasImage,
                    "has_video": comp.hasVideo,
                    "has_form": comp.hasForm,
                    "react_code": comp.reactCode,  # Full code for AI to replicate
                    "saved_at": uc.savedAt.isoformat() if uc.savedAt else None
                })
        
        logger.debug(
            "Returning components from user library",
            extra={"user_id": user_id, "count": len(formatted_results)},
        )
        return json.dumps(formatted_results, indent=2)
        
    except Exception as e:
        logger.error("Error in get_user_library", exc_info=True, extra={"user_id": user_id})
        import traceback
        traceback.print_exc()
        return f"Error fetching user library: {str(e)}"


async def find_website_template(
    query: str,
    filter_limit: int = 15,  # Increased for better variety
    top_k: int = 8,  # Increased from 3 for more variety
    theme: Optional[str] = None,
    design: Optional[str] = None,
    style: Optional[str] = None,
    industries: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    seed: Optional[int] = None,
) -> str:
    """Find the best React-based WebsiteTemplate and return its file manifest.

    Workflow (matches the requested behavior):
    1) Apply hard filters (theme/design/style/industries/tags)
    2) Rank semantically inside that filtered pool
    3) Randomly pick 1 from the top_k

    IMPORTANT: This only returns templates that already have stored component files.
    """
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        # ===== DEBUG LOGGING START =====
        logger.info("=" * 60)
        logger.info("DEBUG: find_website_template called")
        logger.info(f"  query: {query}")
        logger.info(f"  filter_limit (input): {filter_limit}")
        logger.info(f"  top_k (input): {top_k}")
        logger.info(f"  theme: {theme}")
        logger.info(f"  design: {design}")
        logger.info(f"  style: {style}")
        logger.info(f"  industries: {industries}")
        logger.info(f"  tags: {tags}")
        logger.info(f"  seed: {seed}")
        # ===== DEBUG LOGGING END =====

        industries = [i.strip() for i in (industries or []) if i and i.strip()]
        tags = [t.strip() for t in (tags or []) if t and t.strip()]
        filter_limit = max(1, min(int(filter_limit or 15), 50))
        top_k = max(1, min(int(top_k or 8), 15))
        
        # ===== DEBUG: After normalization =====
        logger.info(f"  filter_limit (normalized): {filter_limit}")
        logger.info(f"  top_k (normalized): {top_k}")

        api_key = Config.GEMINI_API_KEY
        if not api_key:
            return json.dumps({"error": "Embedding API key not configured"})

        embeddings = GoogleGenerativeAIEmbeddings(
            model=EMBEDDING_MODEL,
            google_api_key=api_key,
            task_type="retrieval_query",
        )
        query_embedding = embeddings.embed_query(query)

        # Only return templates that already have component files.
        sql = """
            SELECT
              wt.id,
              wt.label,
              wt.theme,
              wt.design,
              wt.style,
              wt.industries,
              wt.tags,
              wt."sourceUrl" as "sourceUrl",
              1 - (wt.embedding <=> $1::vector) AS similarity
            FROM website_templates wt
            WHERE wt.embedding IS NOT NULL
              AND EXISTS (
                SELECT 1 FROM website_template_components c
                WHERE c."websiteTemplateId" = wt.id
              )
              AND ($2::text IS NULL OR wt.theme ILIKE ('%' || $2 || '%'))
              AND ($3::text IS NULL OR wt.design ILIKE ('%' || $3 || '%'))
              AND ($4::text IS NULL OR wt.style ILIKE ('%' || $4 || '%'))
              AND (cardinality($5::text[]) = 0 OR wt.industries && $5::text[])
              AND (cardinality($6::text[]) = 0 OR wt.tags && $6::text[])
            ORDER BY wt.embedding <=> $1::vector
            LIMIT $7
        """

        candidates = await db.query_raw(
            sql,
            query_embedding,
            theme,
            design,
            style,
            industries,
            tags,
            filter_limit,
        )

        # ===== DEBUG: Log all candidates =====
        logger.info(f"DEBUG: Found {len(candidates) if candidates else 0} candidates from DB")
        if candidates:
            for i, c in enumerate(candidates):
                logger.info(f"  [{i}] id={c.get('id')[:8]}... label={c.get('label')} similarity={c.get('similarity'):.4f}")
        # ===== END DEBUG =====

        # ===== FALLBACK: If strict filters return 0, retry without filters =====
        used_fallback = False
        if not candidates and (theme or design or style or industries or tags):
            logger.info("DEBUG: FALLBACK: Retrying without filters (strict search returned 0)")
            fallback_sql = """
                SELECT
                  wt.id,
                  wt.label,
                  wt.theme,
                  wt.design,
                  wt.style,
                  wt.industries,
                  wt.tags,
                  wt."sourceUrl" as "sourceUrl",
                  1 - (wt.embedding <=> $1::vector) AS similarity
                FROM website_templates wt
                WHERE wt.embedding IS NOT NULL
                  AND EXISTS (
                    SELECT 1 FROM website_template_components c
                    WHERE c."websiteTemplateId" = wt.id
                  )
                ORDER BY wt.embedding <=> $1::vector
                LIMIT $2
            """
            candidates = await db.query_raw(fallback_sql, query_embedding, filter_limit)
            used_fallback = True
            logger.info(f"DEBUG: FALLBACK found {len(candidates) if candidates else 0} candidates")
            if candidates:
                for i, c in enumerate(candidates[:8]):  # Log top 8
                    logger.info(f"  [{i}] id={c.get('id')[:8]}... label={c.get('label')} sim={c.get('similarity'):.4f}")
        # ===== END FALLBACK =====

        if not candidates:
            return json.dumps(
                {
                    "error": "No matching templates found (with stored component files)",
                    "query": query,
                    "filters": {
                        "theme": theme,
                        "design": design,
                        "style": style,
                        "industries": industries,
                        "tags": tags,
                    },
                }
            )

        pool = candidates[: min(top_k, len(candidates))]
        
        # ===== DEBUG: Log pool and selection =====
        logger.info(f"DEBUG: Pool size = {len(pool)} (top_k={top_k})")
        logger.info("DEBUG: Templates in selection pool:")
        for i, p in enumerate(pool):
            logger.info(f"  [{i}] id={p.get('id')[:8]}... label={p.get('label')} sim={p.get('similarity'):.4f}")
        # ===== END DEBUG =====
        
        if seed is not None:
            rng = random.Random(int(seed))
            picked = rng.choice(pool)
            logger.info(f"DEBUG: Used seed={seed} for selection")
        else:
            random_index = secrets.randbelow(len(pool))
            picked = pool[random_index]
            logger.info(f"DEBUG: Random index = {random_index} (from 0 to {len(pool)-1})")

        template_id = picked.get("id")
        
        # ===== DEBUG: Log final selection =====
        logger.info("=" * 60)
        logger.info(f"DEBUG: SELECTED TEMPLATE")
        logger.info(f"  template_id: {template_id}")
        logger.info(f"  label: {picked.get('label')}")
        logger.info(f"  similarity: {picked.get('similarity'):.4f}")
        logger.info("=" * 60)
        # ===== END DEBUG =====
        rows = await db.websitetemplatecomponent.find_many(
            where={"websiteTemplateId": template_id},
            order={"order": "asc"},
        )
        files_manifest = [
            {
                "file_path": r.filePath,
                "file_type": r.fileType,
                "order": r.order,
                "description": r.description,
            }
            for r in rows
        ]

        return json.dumps(
            {
                "template_id": template_id,
                "label": picked.get("label"),
                "source_url": picked.get("sourceUrl"),
                "theme": picked.get("theme"),
                "design": picked.get("design"),
                "style": picked.get("style"),
                "similarity": float(picked.get("similarity") or 0.0),
                "files_count": len(files_manifest),
                "files_manifest": files_manifest,
                "selection": {
                    "filter_limit": filter_limit,
                    "top_k": top_k,
                    "seed": seed,
                },
            },
            indent=2,
        )

    except Exception as e:
        logger.error("Error in find_website_template", exc_info=True)
        return json.dumps({"error": f"Error finding template: {str(e)}"})


async def get_website_template_file(template_id: str, file_path: str) -> str:
    """Fetch a single stored file for a WebsiteTemplate (no truncation)."""
    try:
        # ===== DEBUG LOGGING =====
        logger.info(f"DEBUG: get_website_template_file called")
        logger.info(f"  template_id: {template_id}")
        logger.info(f"  file_path: {file_path}")
        # ===== END DEBUG =====
        
        file_path = (file_path or "").strip().lstrip("/")
        if not file_path:
            return json.dumps({"error": "file_path is required", "template_id": template_id})

        row = await db.websitetemplatecomponent.find_unique(
            where={
                "websiteTemplateId_filePath": {
                    "websiteTemplateId": template_id,
                    "filePath": file_path,
                }
            }
        )

        if not row:
            return json.dumps(
                {
                    "error": "File not found for template",
                    "template_id": template_id,
                    "file_path": file_path,
                }
            )

        return json.dumps(
            {
                "template_id": template_id,
                "file_path": row.filePath,
                "file_type": row.fileType,
                "order": row.order,
                "description": row.description,
                "content": row.content,
            },
            indent=2,
        )

    except Exception as e:
        logger.error("Error in get_website_template_file", exc_info=True)
        return json.dumps(
            {
                "error": f"Error fetching template file: {str(e)}",
                "template_id": template_id,
                "file_path": file_path,
            }
        )

# --- Tool Set Class ---

class RetrievalToolSet:
    def get_tools(self) -> List[StructuredTool]:
        return [
            StructuredTool.from_function(
                coroutine=search_components,
                name="searchComponents",
                description="Search for specific React components (hero, nav, cards) from the global database.",
                args_schema=SearchComponentInput
            ),
            StructuredTool.from_function(
                coroutine=find_website_template,
                name="findWebsiteTemplate",
                description=(
                    "Find the best matching WebsiteTemplate that already has stored React/Next.js component files. "
                    "Applies hard filters first (theme/design/style/tags/industries), then semantic ranking, then returns a single picked template_id and its files manifest."
                ),
                args_schema=FindWebsiteTemplateInput,
            ),
            StructuredTool.from_function(
                coroutine=get_website_template_file,
                name="getWebsiteTemplateFile",
                description=(
                    "Fetch a single stored file for a WebsiteTemplate by template_id + file_path (returns full content, no truncation). "
                    "Use this after findWebsiteTemplate to pull app/page.tsx and component files one-by-one."
                ),
                args_schema=GetWebsiteTemplateFileInput,
            ),
        ]
