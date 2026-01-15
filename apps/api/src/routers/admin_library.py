from __future__ import annotations

import json
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.config.settings import Config
from src.database.client import db
from src.middleware.auth import require_admin
from src.services.storage import storage_service

router = APIRouter(prefix="/api/admin/library", tags=["admin-library"])


class BulkDeleteWebsiteTemplatesRequest(BaseModel):
    template_ids: List[str] = Field(default_factory=list)


def _sort_dir(value: str) -> str:
    v = (value or "").strip().lower()
    return "ASC" if v == "asc" else "DESC"


def _normalize_page_size(value: int) -> int:
    allowed = {10, 20, 50, 100}
    try:
        v = int(value)
    except Exception:
        return 20
    if v in allowed:
        return v
    return 20


def _template_order_by(sort_by: str, sort_dir: str) -> str:
    key = (sort_by or "").strip().lower()
    direction = _sort_dir(sort_dir)

    # Only allow known keys -> SQL snippets (avoid SQL injection)
    mapping: Dict[str, str] = {
        "createdat": '"createdAt"',
        "label": '"label"',
        "sourceurl": '"sourceUrl"',
        "theme": '"theme"',
        "design": '"design"',
        "style": '"style"',
        "htmlsizebytes": '"htmlSizeBytes"',
        "aidone": "(COALESCE(\"colorPalette\"::jsonb, '{}'::jsonb) <> '{}'::jsonb OR COALESCE(\"typography\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)",
        "hasdescription": "(COALESCE(\"description\", '') <> '')",
        "hascolorpalette": "(COALESCE(\"colorPalette\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)",
        "hastypography": "(COALESCE(\"typography\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)",
        "hasvectorhints": "(COALESCE(\"vectorHints\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)",
        "tagscount": 'cardinality(COALESCE("tags", ARRAY[]::text[]))',
        "industriescount": 'cardinality(COALESCE("industries", ARRAY[]::text[]))',
    }

    expr = mapping.get(key) or '"createdAt"'
    # Always add a stable tie-breaker
    return f"{expr} {direction}, \"createdAt\" DESC"


def _component_order_by(sort_by: str, sort_dir: str) -> str:
    key = (sort_by or "").strip().lower()
    direction = _sort_dir(sort_dir)

    mapping: Dict[str, str] = {
        "createdat": '"createdAt"',
        "variantname": '"variantName"',
        "category": '"category"',
        "layout": '"layout"',
        "style": '"style"',
        "theme": '"theme"',
        "visualdensity": '"visualDensity"',
        "hasimage": '"hasImage"',
        "hasvideo": '"hasVideo"',
        "hasform": '"hasForm"',
        "hasbackgroundpattern": '"hasBackgroundPattern"',
        "hasdescription": "(COALESCE(\"description\", '') <> '')",
        "tagscount": 'cardinality(COALESCE("tags", ARRAY[]::text[]))',
    }

    expr = mapping.get(key) or '"createdAt"'
    return f"{expr} {direction}, \"createdAt\" DESC"


def _domain_from_url(url: Optional[str]) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        return (parsed.netloc or "").lower()
    except Exception:
        return ""


def _json_is_empty(value: Any) -> bool:
    if value is None:
        return True
    try:
        if isinstance(value, dict):
            return len(value) == 0
        if isinstance(value, str):
            s = value.strip()
            if not s:
                return True
            parsed = json.loads(s)
            return isinstance(parsed, dict) and len(parsed) == 0
    except Exception:
        return False
    return False


def _build_templates_where(
    *,
    query: str,
    domain: str,
    theme: str,
    design: str,
    style: str,
    tag: str,
    industry: str,
    has_ai: bool,
    has_description: bool,
    has_color_palette: bool,
    has_typography: bool,
    has_vector_hints: bool,
) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    q = (query or "").strip()
    if q:
        params.append(f"%{q}%")
        like = f"${len(params)}"
        clauses.append(f'( "label" ILIKE {like} OR COALESCE("description", \'\') ILIKE {like} OR COALESCE("sourceUrl", \'\') ILIKE {like} )')

    dm = (domain or "").strip().lower()
    if dm:
        params.append(f"%{dm}%")
        clauses.append(f'COALESCE("sourceUrl", \'\') ILIKE ${len(params)}')

    th = (theme or "").strip()
    if th:
        params.append(f"%{th}%")
        clauses.append(f'COALESCE("theme", \'\') ILIKE ${len(params)}')

    dg = (design or "").strip()
    if dg:
        params.append(f"%{dg}%")
        clauses.append(f'COALESCE("design", \'\') ILIKE ${len(params)}')

    st = (style or "").strip()
    if st:
        params.append(f"%{st}%")
        clauses.append(f'COALESCE("style", \'\') ILIKE ${len(params)}')

    tg = (tag or "").strip()
    if tg:
        # tags is text[]
        params.append([tg])
        clauses.append(f'COALESCE("tags", ARRAY[]::text[]) @> ${len(params)}::text[]')

    ind = (industry or "").strip()
    if ind:
        params.append([ind])
        clauses.append(f'COALESCE("industries", ARRAY[]::text[]) @> ${len(params)}::text[]')

    if has_description:
        clauses.append('COALESCE("description", \'\') <> \'\'')

    if has_ai:
        clauses.append("(COALESCE(\"colorPalette\"::jsonb, '{}'::jsonb) <> '{}'::jsonb OR COALESCE(\"typography\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)")

    if has_color_palette:
        clauses.append("(COALESCE(\"colorPalette\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)")

    if has_typography:
        clauses.append("(COALESCE(\"typography\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)")

    if has_vector_hints:
        clauses.append("(COALESCE(\"vectorHints\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)")

    if not clauses:
        return "", []

    return "WHERE " + " AND ".join(clauses), params


def _build_components_where(
    *,
    query: str,
    tag: str,
    category: str,
    layout: str,
    theme: str,
    style: str,
    visual_density: str,
    has_image: bool,
    has_video: bool,
    has_form: bool,
    has_background_pattern: bool,
    has_description: bool,
) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    q = (query or "").strip()
    if q:
        params.append(f"%{q}%")
        like = f"${len(params)}"
        clauses.append(f'( "variantName" ILIKE {like} OR COALESCE("description", \'\') ILIKE {like} )')

    tg = (tag or "").strip()
    if tg:
        params.append([tg])
        clauses.append(f'COALESCE("tags", ARRAY[]::text[]) @> ${len(params)}::text[]')

    if (category or "").strip():
        params.append((category or "").strip())
        clauses.append(f'"category" = ${len(params)}')
    if (layout or "").strip():
        params.append((layout or "").strip())
        clauses.append(f'"layout" = ${len(params)}')
    if (theme or "").strip():
        params.append((theme or "").strip())
        clauses.append(f'"theme" = ${len(params)}')
    if (style or "").strip():
        params.append((style or "").strip())
        clauses.append(f'"style" = ${len(params)}')

    if (visual_density or "").strip():
        params.append((visual_density or "").strip())
        clauses.append(f'COALESCE("visualDensity", \'\') = ${len(params)}')

    if has_image:
        clauses.append('COALESCE("hasImage", false) = true')

    if has_video:
        clauses.append('COALESCE("hasVideo", false) = true')

    if has_form:
        clauses.append('COALESCE("hasForm", false) = true')

    if has_background_pattern:
        clauses.append('COALESCE("hasBackgroundPattern", false) = true')

    if has_description:
        clauses.append('COALESCE("description", \'\') <> \'\'')

    if not clauses:
        return "", []
    return "WHERE " + " AND ".join(clauses), params


@router.get("/website-templates")
async def list_website_templates(
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(20, ge=1, le=200),
    query: str = Query("", max_length=200),
    semantic_query: str = Query("", max_length=400),
    domain: str = Query("", max_length=200),
    tag: str = Query("", max_length=100),
    industry: str = Query("", max_length=100),
    theme: str = Query("", max_length=100),
    design: str = Query("", max_length=100),
    style: str = Query("", max_length=100),
    has_ai: bool = Query(False),
    has_description: bool = Query(False),
    has_color_palette: bool = Query(False),
    has_typography: bool = Query(False),
    has_vector_hints: bool = Query(False),
    sort_by: str = Query("createdAt", max_length=50),
    sort_dir: str = Query("desc", max_length=10),
    admin=Depends(require_admin),
):
    page_size = _normalize_page_size(page_size)
    offset = (page - 1) * page_size

    semantic_q = (semantic_query or "").strip()
    keyword_q = (query or "").strip()
    if semantic_q:
        # If semantic search is used, avoid double-filtering by keyword unless caller explicitly sends both.
        # UI should send semantic_query and leave query empty.
        pass

    where_sql, params = _build_templates_where(
        query=keyword_q,
        domain=domain,
        theme=theme,
        design=design,
        style=style,
        tag=tag,
        industry=industry,
        has_ai=has_ai,
        has_description=has_description,
        has_color_palette=has_color_palette,
        has_typography=has_typography,
        has_vector_hints=has_vector_hints,
    )
    params = list(params)

    ai_done_expr = "(COALESCE(\"colorPalette\"::jsonb, '{}'::jsonb) <> '{}'::jsonb OR COALESCE(\"typography\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)"
    has_description_expr = "(COALESCE(\"description\", '') <> '')"
    has_color_palette_expr = "(COALESCE(\"colorPalette\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)"
    has_typography_expr = "(COALESCE(\"typography\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)"
    has_vector_hints_expr = "(COALESCE(\"vectorHints\"::jsonb, '{}'::jsonb) <> '{}'::jsonb)"

    similarity_select = "NULL::float8 AS similarity"
    order_by_sql = _template_order_by(sort_by, sort_dir)
    semantic_params: List[Any] = []
    semantic_where_prefix = ""
    if semantic_q:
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
                query_embedding = embeddings.embed_query(semantic_q)
        except Exception:
            query_embedding = None

        if query_embedding is not None:
            similarity_select = f"(1 - (\"embedding\" <=> $1::vector))::float8 AS similarity"
            semantic_params.append(query_embedding)
            semantic_where_prefix = "WHERE \"embedding\" IS NOT NULL"

            if where_sql:
                # where_sql starts with WHERE ...; append as AND ...
                where_sql = semantic_where_prefix + " AND " + where_sql[len("WHERE ") :]
            else:
                where_sql = semantic_where_prefix

            order_by_sql = '"embedding" <=> $1::vector'
            params = semantic_params + params

    total_row = await db.query_first(
        f'SELECT COUNT(*)::int AS total FROM "website_templates" {where_sql}',
        *params,
    )
    total = int((total_row or {}).get("total") or 0)

    params.append(page_size)
    limit_param = f"${len(params)}"
    params.append(offset)
    offset_param = f"${len(params)}"

    rows = await db.query_raw(
        f'''
        SELECT
          "id",
          "label",
          "sourceUrl",
          "screenshot",
          "htmlStorageKey",
          "htmlSha256",
          "htmlSizeBytes",
          "htmlPreview",
          "description",
          "theme",
          "design",
          "style",
          "industries",
          "tags",
          "colorPalette",
          "typography",
          "vectorHints",
          {ai_done_expr} AS "aiDone",
          {has_description_expr} AS "hasDescription",
          {has_color_palette_expr} AS "hasColorPalette",
          {has_typography_expr} AS "hasTypography",
          {has_vector_hints_expr} AS "hasVectorHints",
          cardinality(COALESCE("tags", ARRAY[]::text[])) AS "tagsCount",
          cardinality(COALESCE("industries", ARRAY[]::text[])) AS "industriesCount",
          (SELECT COUNT(*)::int FROM "website_template_components" WHERE "websiteTemplateId" = "website_templates"."id") AS "componentsCount",
          "cloneLangfuseInputTokens",
          "cloneLangfuseOutputTokens",
          "cloneLangfuseCostUsd",
          {similarity_select},
          "createdAt"
        FROM "website_templates"
        {where_sql}
        ORDER BY {order_by_sql}
        LIMIT {limit_param}
        OFFSET {offset_param}
        ''',
        *params,
    )

    items: List[Dict[str, Any]] = []
    for r in rows:
        d = _domain_from_url(r.get("sourceUrl"))
        items.append(
            {
                "id": r.get("id"),
                "label": r.get("label"),
                "sourceUrl": r.get("sourceUrl"),
                "domain": d,
                "screenshot": storage_service.refresh_gcs_signed_url(r.get("screenshot")),
                "htmlStorageKey": r.get("htmlStorageKey"),
                "htmlSha256": r.get("htmlSha256"),
                "htmlSizeBytes": r.get("htmlSizeBytes"),
                "htmlPreview": r.get("htmlPreview"),
                "description": r.get("description"),
                "theme": r.get("theme"),
                "design": r.get("design"),
                "style": r.get("style"),
                "industries": r.get("industries") or [],
                "tags": r.get("tags") or [],
                "colorPalette": r.get("colorPalette"),
                "typography": r.get("typography"),
                "vectorHints": r.get("vectorHints"),
                "aiDone": bool(r.get("aiDone")),
                "hasDescription": bool(r.get("hasDescription")),
                "hasColorPalette": bool(r.get("hasColorPalette")),
                "hasTypography": bool(r.get("hasTypography")),
                "hasVectorHints": bool(r.get("hasVectorHints")),
                "tagsCount": int(r.get("tagsCount") or 0),
                "industriesCount": int(r.get("industriesCount") or 0),
                "componentsCount": int(r.get("componentsCount") or 0),
                "cloneInputTokens": int(r.get("cloneLangfuseInputTokens") or 0),
                "cloneOutputTokens": int(r.get("cloneLangfuseOutputTokens") or 0),
                "cloneCostUsd": float(r.get("cloneLangfuseCostUsd") or 0.0),
                "similarity": r.get("similarity"),
                "createdAt": r.get("createdAt"),
            }
        )

    return {
        "items": items,
        "page": page,
        "pageSize": page_size,
        "total": total,
    }


@router.get("/website-templates/stats")
async def website_template_stats(admin=Depends(require_admin)):
    # Keep this cheap-ish: count + small sample for domain/theme/style aggregations.
    total = await db.websitetemplate.count()
    
    # Calculate global totals for token tracking
    aggregate_row = await db.query_raw(
        '''
        SELECT 
            SUM("cloneLangfuseInputTokens")::bigint as total_input,
            SUM("cloneLangfuseOutputTokens")::bigint as total_output,
            SUM("cloneLangfuseCostUsd")::float8 as total_cost
        FROM "website_templates"
        '''
    )
    agg = (aggregate_row[0] if aggregate_row else {})
    total_input = int(agg.get("total_input") or 0)
    total_output = int(agg.get("total_output") or 0)
    total_cost = float(agg.get("total_cost") or 0.0)

    rows = await db.query_raw(
        '''
        SELECT "sourceUrl", "theme", "style", "tags", "industries"
        FROM "website_templates"
        ORDER BY "createdAt" DESC
        LIMIT 500
        '''
    )

    domains = [_domain_from_url(r.get("sourceUrl")) for r in rows]
    domains = [d for d in domains if d]
    domain_counts = Counter(domains).most_common(20)

    theme_counts = Counter([(r.get("theme") or "").strip() for r in rows if (r.get("theme") or "").strip()]).most_common(20)
    style_counts = Counter([(r.get("style") or "").strip() for r in rows if (r.get("style") or "").strip()]).most_common(20)

    tag_counts: Counter[str] = Counter()
    industry_counts: Counter[str] = Counter()
    for r in rows:
        for t in (r.get("tags") or []):
            if t:
                tag_counts[t] += 1
        for i in (r.get("industries") or []):
            if i:
                industry_counts[i] += 1

    return {
        "totalTemplates": total,
        "sampled": len(rows),
        "totalInputTokens": total_input,
        "totalOutputTokens": total_output,
        "totalCostUsd": total_cost,
        "distinctDomainsApprox": len(set(domains)),
        "topDomains": [{"domain": d, "count": c} for d, c in domain_counts],
        "topThemes": [{"theme": t, "count": c} for t, c in theme_counts],
        "topStyles": [{"style": s, "count": c} for s, c in style_counts],
        "topTags": [{"tag": t, "count": c} for t, c in tag_counts.most_common(20)],
        "topIndustries": [{"industry": i, "count": c} for i, c in industry_counts.most_common(20)],
    }


@router.get("/website-templates/{template_id}/html")
async def get_website_template_html(template_id: str, admin=Depends(require_admin)):
    wt = await db.query_first(
        'SELECT "id", "html", "htmlStorageKey" FROM "website_templates" WHERE "id" = $1',
        template_id,
    )
    if not wt:
        raise HTTPException(status_code=404, detail="Template not found")

    html: Optional[str] = None
    storage_key = wt.get("htmlStorageKey")
    if storage_key and storage_service.is_gcp_enabled():
        html = storage_service.download_text(storage_key)

    if not html:
        html = wt.get("html")

    return {"id": wt.get("id"), "html": html or ""}


@router.get("/website-templates/{template_id}/embedding-document")
async def get_website_template_embedding_document(template_id: str, admin=Depends(require_admin)):
    wt = await db.query_first(
        'SELECT "id", "embeddingDocument" FROM "website_templates" WHERE "id" = $1',
        template_id,
    )
    if not wt:
        raise HTTPException(status_code=404, detail="Template not found")

    return {"id": wt.get("id"), "document": wt.get("embeddingDocument") or ""}


@router.delete("/website-templates/{template_id}")
async def delete_website_template(template_id: str, admin=Depends(require_admin)):
    wt = await db.websitetemplate.find_unique(where={"id": template_id})
    if not wt:
        raise HTTPException(status_code=404, detail="Template not found")

    await db.websitetemplate.delete(where={"id": template_id})
    return {"deleted": True, "template_id": template_id}


@router.post("/website-templates/bulk-delete")
async def bulk_delete_website_templates(
    payload: BulkDeleteWebsiteTemplatesRequest,
    admin=Depends(require_admin),
):
    template_ids = [t for t in (payload.template_ids or []) if (t or "").strip()]
    if not template_ids:
        raise HTTPException(status_code=400, detail="No template_ids provided")

    result = await db.websitetemplate.delete_many(where={"id": {"in": template_ids}})

    deleted_count: Optional[int] = None
    if isinstance(result, int):
        deleted_count = result
    else:
        deleted_count = getattr(result, "count", None)
        if deleted_count is None and isinstance(result, dict):
            deleted_count = result.get("count")

    return {
        "requested": len(template_ids),
        "deleted": int(deleted_count or 0),
    }


@router.get("/components")
async def list_components(
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(20, ge=1, le=200),
    query: str = Query("", max_length=200),
    semantic_query: str = Query("", max_length=400),
    tag: str = Query("", max_length=100),
    category: str = Query("", max_length=100),
    layout: str = Query("", max_length=100),
    theme: str = Query("", max_length=100),
    style: str = Query("", max_length=100),
    visual_density: str = Query("", max_length=100),
    has_image: bool = Query(False),
    has_video: bool = Query(False),
    has_form: bool = Query(False),
    has_background_pattern: bool = Query(False),
    has_description: bool = Query(False),
    sort_by: str = Query("createdAt", max_length=50),
    sort_dir: str = Query("desc", max_length=10),
    admin=Depends(require_admin),
):
    page_size = _normalize_page_size(page_size)
    offset = (page - 1) * page_size

    semantic_q = (semantic_query or "").strip()
    keyword_q = (query or "").strip()

    where_sql, params = _build_components_where(
        query=keyword_q,
        tag=tag,
        category=category,
        layout=layout,
        theme=theme,
        style=style,
        visual_density=visual_density,
        has_image=has_image,
        has_video=has_video,
        has_form=has_form,
        has_background_pattern=has_background_pattern,
        has_description=has_description,
    )
    params = list(params)

    order_by_sql = _component_order_by(sort_by, sort_dir)
    similarity_select = "NULL::float8 AS similarity"
    semantic_params: List[Any] = []
    semantic_where_prefix = ""
    if semantic_q:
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
                query_embedding = embeddings.embed_query(semantic_q)
        except Exception:
            query_embedding = None

        if query_embedding is not None:
            similarity_select = f"(1 - (\"embedding\" <=> $1::vector))::float8 AS similarity"
            semantic_params.append(query_embedding)
            semantic_where_prefix = "WHERE \"embedding\" IS NOT NULL"

            if where_sql:
                where_sql = semantic_where_prefix + " AND " + where_sql[len("WHERE ") :]
            else:
                where_sql = semantic_where_prefix

            order_by_sql = '"embedding" <=> $1::vector'
            params = semantic_params + params

    total_row = await db.query_first(
        f'SELECT COUNT(*)::int AS total FROM "components" {where_sql}',
        *params,
    )
    total = int((total_row or {}).get("total") or 0)

    params.append(page_size)
    limit_param = f"${len(params)}"
    params.append(offset)
    offset_param = f"${len(params)}"

    rows = await db.query_raw(
        f'''
        SELECT
          "id",
          "variantName",
          "category",
          "layout",
          "style",
          "theme",
          "visualDensity",
          "hasImage",
          "hasVideo",
          "hasForm",
          "hasBackgroundPattern",
          "screenshot",
          "tags",
          "userId",
          "description",
          cardinality(COALESCE("tags", ARRAY[]::text[])) AS "tagsCount",
          (COALESCE("description", '') <> '') AS "hasDescription",
          {similarity_select},
          "createdAt"
        FROM "components"
        {where_sql}
        ORDER BY {order_by_sql}
        LIMIT {limit_param}
        OFFSET {offset_param}
        ''',
        *params,
    )

    items = [
        {
            "id": r.get("id"),
            "variantName": r.get("variantName"),
            "category": r.get("category"),
            "layout": r.get("layout"),
            "style": r.get("style"),
            "theme": r.get("theme"),
            "visualDensity": r.get("visualDensity"),
            "hasImage": bool(r.get("hasImage")),
            "hasVideo": bool(r.get("hasVideo")),
            "hasForm": bool(r.get("hasForm")),
            "hasBackgroundPattern": bool(r.get("hasBackgroundPattern")),
            "screenshot": storage_service.refresh_gcs_signed_url(r.get("screenshot")),
            "tags": r.get("tags") or [],
            "tagsCount": int(r.get("tagsCount") or 0),
            "description": r.get("description"),
            "hasDescription": bool(r.get("hasDescription")),
            "similarity": r.get("similarity"),
            "userId": r.get("userId"),
            "createdAt": r.get("createdAt"),
        }
        for r in rows
    ]

    return {
        "items": items,
        "page": page,
        "pageSize": page_size,
        "total": total,
    }


@router.get("/components/stats")
async def component_stats(admin=Depends(require_admin)):
    total = await db.component.count()
    rows = await db.query_raw(
        '''
        SELECT "category", "layout", "style", "theme", "userId"
        FROM "components"
        ORDER BY "createdAt" DESC
        LIMIT 500
        '''
    )

    category_counts = Counter([str(r.get("category")) for r in rows if r.get("category")]).most_common(20)
    layout_counts = Counter([str(r.get("layout")) for r in rows if r.get("layout")]).most_common(20)
    style_counts = Counter([str(r.get("style")) for r in rows if r.get("style")]).most_common(20)
    theme_counts = Counter([str(r.get("theme")) for r in rows if r.get("theme")]).most_common(20)

    user_components = sum(1 for r in rows if r.get("userId"))

    return {
        "totalComponents": total,
        "sampled": len(rows),
        "userComponentsApprox": user_components,
        "topCategories": [{"category": k, "count": v} for k, v in category_counts],
        "topLayouts": [{"layout": k, "count": v} for k, v in layout_counts],
        "topStyles": [{"style": k, "count": v} for k, v in style_counts],
        "topThemes": [{"theme": k, "count": v} for k, v in theme_counts],
    }


@router.get("/components/{component_id}/offline-html")
async def get_component_offline_html(component_id: str, admin=Depends(require_admin)):
    comp = await db.query_first(
        'SELECT "id", "structureJson", "reactCode", "category", "layout", "style", "theme", "variantName", "visualDensity", "hasImage", "hasVideo", "hasForm", "hasBackgroundPattern", "propsDefinition", "description", "tags", "createdAt", "updatedAt", "userId", "screenshot" FROM "components" WHERE "id" = $1',
        component_id,
    )
    if not comp:
        raise HTTPException(status_code=404, detail="Component not found")

    structure = comp.get("structureJson") or {}
    offline_html = ""
    source_url = None
    captured_at = None
    try:
        if isinstance(structure, dict):
            offline_html = str(structure.get("offlineHtml") or "")
            source_url = structure.get("sourceUrl")
            captured_at = structure.get("capturedAt")
    except Exception:
        offline_html = ""

    # Normalize tags to always be a list
    tags = comp.get("tags")
    if tags is None:
        tags = []
    elif not isinstance(tags, list):
        tags = list(tags)

    return {
        "id": comp.get("id"),
        "offlineHtml": offline_html,
        "reactCode": comp.get("reactCode"),
        "category": comp.get("category"),
        "layout": comp.get("layout"),
        "style": comp.get("style"),
        "theme": comp.get("theme"),
        "variantName": comp.get("variantName"),
        "visualDensity": comp.get("visualDensity"),
        "hasImage": comp.get("hasImage"),
        "hasVideo": comp.get("hasVideo"),
        "hasForm": comp.get("hasForm"),
        "hasBackgroundPattern": comp.get("hasBackgroundPattern"),
        "propsDefinition": comp.get("propsDefinition") or [],
        "description": comp.get("description"),
        "tags": tags,
        "createdAt": comp.get("createdAt"),
        "updatedAt": comp.get("updatedAt"),
        "userId": comp.get("userId"),
        "screenshot": storage_service.refresh_gcs_signed_url(comp.get("screenshot")),
        "sourceUrl": source_url,
        "capturedAt": captured_at,
    }
