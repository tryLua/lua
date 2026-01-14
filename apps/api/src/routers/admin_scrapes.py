import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from src.middleware import require_admin
from src.database.client import db
from src.services.website_template_scrape_runs import create_run, start_run_background

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/template-scrapes", tags=["admin-scrapes"])


class CreateScrapeRunRequest(BaseModel):
    urls: List[str] = Field(
        ...,
        description='List of URLs or domains to scrape. If scheme is missing (e.g. "example.com"), https:// is assumed.',
    )
    concurrency: int = Field(5, ge=1, le=25)
    include_media: bool = Field(
        False,
        description="If true, keep <img>/<video> and media URLs (base64 data: is still stripped).",
    )


@router.post("/runs")
async def create_scrape_run(
    body: CreateScrapeRunRequest,
    admin_user: dict = Depends(require_admin),
):
    if not body.urls:
        raise HTTPException(status_code=400, detail="urls is required")

    run_id = await create_run(
        created_by_user_id=admin_user["user_id"],
        urls=body.urls,
        concurrency=body.concurrency,
        include_media=bool(body.include_media),
    )

    # Fire-and-forget background execution in this API process.
    start_run_background(run_id)

    return {"run_id": run_id}


@router.get("/runs")
async def list_scrape_runs(
    limit: int = 20,
    offset: int = 0,
    status: Optional[str] = None,
    sort_by: str = "createdAt",
    sort_dir: str = "desc",
    _: dict = Depends(require_admin),
):
    limit = max(1, min(int(limit or 20), 100))
    offset = max(0, int(offset or 0))

    allowed_statuses = {"PENDING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"}
    where = {}
    if status:
        parts = [p.strip().upper() for p in str(status).split(",") if p and p.strip()]
        invalid = [p for p in parts if p not in allowed_statuses]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Invalid status filter: {', '.join(invalid)}")
        where = {"status": {"in": parts}}

    allowed_sort_fields = {"createdAt", "totalTasks", "succeededTasks", "failedTasks", "status", "concurrency"}
    sort_by = str(sort_by or "createdAt").strip()
    if sort_by not in allowed_sort_fields:
        raise HTTPException(status_code=400, detail=f"Invalid sort_by. Allowed: {', '.join(sorted(allowed_sort_fields))}")

    sort_dir = str(sort_dir or "desc").lower().strip()
    if sort_dir not in {"asc", "desc"}:
        raise HTTPException(status_code=400, detail="Invalid sort_dir. Use asc or desc")

    runs = await db.websitetemplatescraperun.find_many(
        take=limit,
        skip=offset,
        where=where,
        order={sort_by: sort_dir},
    )

    total = None
    try:
        total = await db.websitetemplatescraperun.count(where=where)
    except Exception:
        total = None

    return {
        "runs": [r.model_dump() if hasattr(r, "model_dump") else dict(r) for r in runs],
        "limit": limit,
        "offset": offset,
        "total": total,
    }


@router.get("/runs/{run_id}")
async def get_scrape_run(
    run_id: str,
    _: dict = Depends(require_admin),
):
    run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    tasks = await db.websitetemplatescrapetask.find_many(
        where={"runId": run_id},
        order={"createdAt": "asc"},
    )

    return {
        "run": run.model_dump() if hasattr(run, "model_dump") else dict(run),
        "tasks": [t.model_dump() if hasattr(t, "model_dump") else dict(t) for t in tasks],
    }


@router.post("/runs/{run_id}/cancel")
async def cancel_scrape_run(
    run_id: str,
    _: dict = Depends(require_admin),
):
    run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    # Idempotent cancel.
    if run.status == "CANCELLED":
        return {"status": "cancelled"}

    now = datetime.now(timezone.utc)

    # IMPORTANT: also cancel tasks so the admin UI stops polling immediately.
    # Otherwise tasks can remain PENDING/RUNNING until the background executor
    # happens to pick them up and observe run cancellation.
    updated = await db.websitetemplatescrapetask.update_many(
        where={"runId": run_id, "status": {"in": ["PENDING", "RUNNING"]}},
        data={"status": "CANCELLED", "completedAt": now},
    )

    await db.websitetemplatescraperun.update(
        where={"id": run_id},
        data={"status": "CANCELLED", "completedAt": now},
    )

    try:
        count = getattr(updated, "count", None)
        logger.info("Cancelled scrape run", extra={"run_id": run_id, "tasks_cancelled": count})
    except Exception:
        logger.warning(
            "Failed to log scrape run cancellation details",
            extra={"run_id": run_id},
            exc_info=True,
        )
    return {"status": "cancelled"}


@router.post("/tasks/{task_id}/retry")
async def retry_task(
    task_id: str,
    _: dict = Depends(require_admin),
):
    task = await db.websitetemplatescrapetask.find_unique(where={"id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    await db.websitetemplatescrapetask.update(
        where={"id": task_id},
        data={"status": "PENDING", "error": None, "completedAt": None, "startedAt": None},
    )

    # Kick the run executor again (it will pick up pending/failed tasks).
    start_run_background(task.runId)

    return {"status": "queued", "run_id": task.runId}


@router.get("/tasks/{task_id}/logs")
async def get_task_logs(
    task_id: str,
    limit: int = 200,
    _: dict = Depends(require_admin),
):
    limit = max(1, min(int(limit or 200), 500))

    logs = await db.websitetemplatescrapelog.find_many(
        where={"taskId": task_id},
        take=limit,
        order={"createdAt": "asc"},
    )
    return {
        "logs": [l.model_dump() if hasattr(l, "model_dump") else dict(l) for l in logs]
    }


@router.get("/runs/{run_id}/logs")
async def get_run_logs(
    run_id: str,
    limit: int = 500,
    _: dict = Depends(require_admin),
):
    limit = max(1, min(int(limit or 500), 1000))

    logs = await db.websitetemplatescrapelog.find_many(
        where={"runId": run_id},
        take=limit,
        order={"createdAt": "asc"},
    )
    return {
        "logs": [l.model_dump() if hasattr(l, "model_dump") else dict(l) for l in logs]
    }


# =============================================================================
# CLONE AGENT OBSERVABILITY ENDPOINTS
# =============================================================================

@router.get("/templates/{template_id}/clone-status")
async def get_template_clone_status(
    template_id: str,
    _: dict = Depends(require_admin),
):
    """Get the clone agent status for a template."""
    from src.services.clone_agent_runner import get_clone_status
    
    result = await get_clone_status(template_id)
    # NOTE: get_clone_status always returns an "error" field for clone failures (or None).
    # Only return 404 when the template itself is missing.
    if result.get("error") == "Template not found":
        raise HTTPException(status_code=404, detail=result["error"])
    
    return result


@router.get("/templates/{template_id}/components")
async def get_template_components(
    template_id: str,
    _: dict = Depends(require_admin),
):
    """Get all converted React/Tailwind components for a template."""
    from src.services.clone_agent_runner import get_template_components
    
    components = await get_template_components(template_id)
    return {"components": components}


@router.post("/templates/{template_id}/clone-retry")
async def retry_template_clone(
    template_id: str,
    payload: Optional[dict] = None,
    _: dict = Depends(require_admin),
):
    """Retry the clone agent for a failed template."""
    from src.services.clone_agent_runner import retry_clone_agent

    run_id = None
    task_id = None
    if isinstance(payload, dict):
        run_id = payload.get("run_id")
        task_id = payload.get("task_id")

    result = await retry_clone_agent(template_id, run_id=run_id, task_id=task_id)
    if "error" in result and result.get("status") != "success":
        raise HTTPException(status_code=400, detail=result["error"])
    
    return result


@router.post("/templates/{template_id}/clone-continue")
async def continue_template_clone(
    template_id: str,
    payload: Optional[dict] = None,
    _: dict = Depends(require_admin),
):
    """Continue the clone agent from last checkpoint for a template (no delete)."""
    from src.services.clone_agent_runner import continue_clone_agent

    run_id = None
    task_id = None
    if isinstance(payload, dict):
        run_id = payload.get("run_id")
        task_id = payload.get("task_id")

    result = await continue_clone_agent(template_id, run_id=run_id, task_id=task_id)
    if "error" in result and result.get("status") != "success":
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.post("/templates/{template_id}/clone-cancel")
async def cancel_template_clone(
    template_id: str,
    payload: Optional[dict] = None,
    _: dict = Depends(require_admin),
):
    """Cancel a currently running clone agent for a template."""
    from src.services.clone_agent_runner import cancel_clone_agent

    run_id = None
    task_id = None
    if isinstance(payload, dict):
        run_id = payload.get("run_id")
        task_id = payload.get("task_id")

    result = await cancel_clone_agent(template_id, run_id=run_id, task_id=task_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@router.get("/templates/{template_id}/download-next-app")
async def download_template_next_app(
    template_id: str,
    _: dict = Depends(require_admin),
):
    """Download a runnable Next.js app built from the stored component files (no sandbox)."""
    from src.services.template_exports import build_next_app_tar_gz_for_template

    try:
        archive, filename = await build_next_app_tar_gz_for_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Failed to build template Next.js archive", extra={"template_id": template_id})
        raise HTTPException(status_code=500, detail=str(e))

    return Response(
        content=archive,
        media_type="application/gzip",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
        },
    )


@router.post("/templates/{template_id}/clone-start")
async def start_template_clone(
    template_id: str,
    _: dict = Depends(require_admin),
):
    """Manually start the clone agent for a template."""
    template = await db.websitetemplate.find_unique(where={"id": template_id})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    # Get HTML
    html = None
    if template.htmlStorageKey:
        from src.services.storage import storage_service
        html = storage_service.download_text(template.htmlStorageKey)
    elif template.html:
        html = template.html
    
    if not html:
        raise HTTPException(status_code=400, detail="No HTML available for template")
    
    # Start clone agent
    from src.services.clone_agent_runner import start_clone_agent_background
    start_clone_agent_background(
        template_id=template_id,
        html=html,
        url=template.sourceUrl,
        title=template.label,
    )
    
    return {"status": "started", "template_id": template_id}


@router.get("/runs/{run_id}/clone-summary")
async def get_run_clone_summary(
    run_id: str,
    _: dict = Depends(require_admin),
):
    """Get a summary of clone agent status for all templates in a run."""
    # IMPORTANT:
    # Avoid fetching ALL fields for ALL tasks in a run.
    # This endpoint can involve thousands of rows and large payload columns,
    # which can overwhelm the Prisma engine and trigger httpx.ReadError.
    scrape_tasks_summary = {
        "total_tasks": 0,
        "pending": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
        "cancelled": 0,
        "succeeded_templates": 0,  # Tasks that successfully created a template
    }

    # 1) Count tasks by status in the DB (low payload)
    grouped = None
    try:
        grouped = await db.websitetemplatescrapetask.group_by(
            by=["status"],
            where={"runId": run_id},
            _count={"_all": True},
        )
    except Exception:
        grouped = None

    if grouped is not None:
        for row in grouped:
            status = getattr(row, "status", None) or row.get("status")
            count = (
                getattr(getattr(row, "_count", None), "_all", None)
                if hasattr(row, "_count")
                else (row.get("_count", {}) or {}).get("_all")
            )
            try:
                count_int = int(count or 0)
            except Exception:
                count_int = 0

            scrape_tasks_summary["total_tasks"] += count_int
            if status == "PENDING":
                scrape_tasks_summary["pending"] += count_int
            elif status == "RUNNING":
                scrape_tasks_summary["running"] += count_int
            elif status == "SUCCEEDED":
                scrape_tasks_summary["completed"] += count_int
            elif status == "FAILED":
                scrape_tasks_summary["failed"] += count_int
            elif status == "CANCELLED":
                scrape_tasks_summary["cancelled"] += count_int
    else:
        # Fallback if group_by isn't available
        # NOTE: Prisma Python doesn't support `select`, so we fetch all fields
        tasks_min = await db.websitetemplatescrapetask.find_many(
            where={"runId": run_id},
        )
        scrape_tasks_summary["total_tasks"] = len(tasks_min)
        for t in tasks_min:
            status = t.status
            if status == "PENDING":
                scrape_tasks_summary["pending"] += 1
            elif status == "RUNNING":
                scrape_tasks_summary["running"] += 1
            elif status == "SUCCEEDED":
                scrape_tasks_summary["completed"] += 1
            elif status == "FAILED":
                scrape_tasks_summary["failed"] += 1
            elif status == "CANCELLED":
                scrape_tasks_summary["cancelled"] += 1

    # 2) Fetch only the succeeded tasks that produced a WebsiteTemplate
    # NOTE: Prisma Python doesn't support `select`, so we fetch all fields
    succeeded_tasks = await db.websitetemplatescrapetask.find_many(
        where={
            "runId": run_id,
            "status": "SUCCEEDED",
            "websiteTemplateId": {"not": None},
        },
    )
    scrape_tasks_summary["succeeded_templates"] = len(succeeded_tasks)

    template_ids = [t.websiteTemplateId for t in succeeded_tasks if t.websiteTemplateId]
    task_id_by_template_id = {
        t.websiteTemplateId: t.id
        for t in succeeded_tasks
        if t.websiteTemplateId and t.id
    }
    
    # Filter templates to only those successfully created during scraping
    # This matches the original logic for building `templates` array
    # NOTE: Prisma Python doesn't support `select`, use `include` for relations
    templates = await db.websitetemplate.find_many(
        where={"id": {"in": template_ids}},
        include={"components": True},
    )
    
    summary = {
        "total": len(templates),
        "pending": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
        "not_started": 0,
        "total_components": 0,
    }
    
    template_statuses = []
    for t in templates:
        status = t.cloneStatus or "NOT_STARTED"
        components = t.components or []
        
        summary["total_components"] += len(components)

        if status == "PENDING":
            summary["pending"] += 1
        elif status == "RUNNING":
            summary["running"] += 1
        elif status == "COMPLETED":
            summary["completed"] += 1
        elif status == "FAILED":
            summary["failed"] += 1
        else:
            summary["not_started"] += 1
        
        # Count components by file type
        component_types = {}
        for c in components:
            ft = c.fileType or "unknown"
            component_types[ft] = component_types.get(ft, 0) + 1
        
        # Check if template has HTML source without fetching full HTML content
        has_html = bool(t.htmlStorageKey) or bool((t.htmlSizeBytes or 0) > 0)
        html_size = t.htmlSizeBytes or 0
        
        template_statuses.append({
            "id": t.id,
            "label": t.label,
            "clone_status": status,
            "clone_error": t.cloneError,
            "components_count": len(components),
            "task_id": task_id_by_template_id.get(t.id),
            # New fields
            "has_html": has_html,
            "html_size_bytes": html_size,
            "component_types": component_types,  # e.g. {"tsx": 5, "css": 1}
        })
    
    return {
        "templates": template_statuses,
        "summary": summary,
        "scrape_tasks_summary": scrape_tasks_summary, # NEW
    }


@router.get("/runs/{run_id}/live")
async def get_run_live_logs(
    run_id: str,
    since_id: Optional[str] = None,
    limit: int = 50,
    _: dict = Depends(require_admin),
):
    """
    Get live logs for a run (for polling-based observability).
    
    Use since_id to get only logs after a certain point for incremental updates.
    """
    limit = max(1, min(int(limit or 50), 200))
    
    where = {"runId": run_id}
    if since_id:
        # Get logs created after the since_id log
        ref_log = await db.websitetemplatescrapelog.find_unique(where={"id": since_id})
        if ref_log:
            where["createdAt"] = {"gt": ref_log.createdAt}
    
    logs = await db.websitetemplatescrapelog.find_many(
        where=where,
        take=limit,
        order={"createdAt": "asc"},
    )
    
    # Get run status
    run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
    
    return {
        "logs": [l.model_dump() if hasattr(l, "model_dump") else dict(l) for l in logs],
        "run_status": run.status if run else None,
        "last_log_id": logs[-1].id if logs else since_id,
    }
