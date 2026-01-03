import logging
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.middleware import require_admin
from src.database.client import db
from src.services.website_template_scrape_runs import create_run, start_run_background

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/template-scrapes", tags=["admin-scrapes"])


class CreateScrapeRunRequest(BaseModel):
    urls: List[str] = Field(..., description="List of full URLs to scrape")
    concurrency: int = Field(5, ge=1, le=25)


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
    )

    # Fire-and-forget background execution in this API process.
    start_run_background(run_id)

    return {"run_id": run_id}


@router.get("/runs")
async def list_scrape_runs(
    limit: int = 20,
    offset: int = 0,
    _: dict = Depends(require_admin),
):
    limit = max(1, min(int(limit or 20), 100))
    offset = max(0, int(offset or 0))

    runs = await db.websitetemplatescraperun.find_many(
        take=limit,
        skip=offset,
        order={"createdAt": "desc"},
    )
    return {
        "runs": [r.model_dump() if hasattr(r, "model_dump") else dict(r) for r in runs]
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
