"""
Clone Agent Runner Service

Manages the execution of clone agents in the background with:
- Logging to WebsiteTemplateScrapeLog for observability
- Background task management
- Error handling and status updates
"""

import asyncio
import base64
import logging
from datetime import datetime, timezone
from typing import Optional

from src.database.client import db
from src.services.langfuse_usage import fetch_trace_totals_with_retry
from src.services.langfuse_trace_id import make_langfuse_trace_id
from src.agent.clone_agent import CloneAgent, CloneAgentContext

logger = logging.getLogger(__name__)


# Best-effort in-process clone task registry (dev/single-worker).
# In multi-worker deployments, DB flagging still works but in-process cancellation may be a no-op.
_CLONE_TASKS: dict[str, asyncio.Task] = {}


def _utcnow():
    return datetime.now(timezone.utc)


async def _sync_clone_langfuse_totals(template_id: str, trace_id: str) -> None:
    # Best-effort: sync authoritative usage/cost from Langfuse into DB (non-billing).
    try:
        totals = await fetch_trace_totals_with_retry(trace_id)
        if totals is not None and (
            totals.cost_usd > 0 or totals.input_tokens > 0 or totals.output_tokens > 0
        ):
            data: dict = {
                "cloneLangfuseSyncedAt": _utcnow(),
            }
            if totals.cost_usd > 0:
                data["cloneLangfuseCostUsd"] = float(totals.cost_usd)
            # Only write token fields when we actually have them, to avoid turning null -> 0.
            if totals.input_tokens > 0 or totals.output_tokens > 0:
                data["cloneLangfuseInputTokens"] = int(totals.input_tokens)
                data["cloneLangfuseOutputTokens"] = int(totals.output_tokens)

            if len(data) > 1:  # more than just syncedAt
                await db.websitetemplate.update(where={"id": template_id}, data=data)
    except Exception as e:
        # Non-fatal: avoid breaking clone completion if Langfuse sync fails.
        logger.warning(
            "Failed to sync clone Langfuse totals (non-fatal)",
            extra={"template_id": template_id, "trace_id": trace_id, "error": str(e)},
            exc_info=True,
        )


async def _log_clone_event(
    run_id: Optional[str],
    task_id: Optional[str],
    level: str,
    message: str
) -> None:
    """Log clone agent events to the scrape logs table."""
    if not run_id:
        logger.info(f"[Clone] {level}: {message}")
        return
        
    try:
        await db.websitetemplatescrapelog.create(
            data={
                "runId": run_id,
                "taskId": task_id,
                "level": level,
                "message": f"[Clone Agent] {message}",
            }
        )
    except Exception as e:
        logger.warning(f"Failed to write clone log: {e}")


async def execute_clone_agent(
    template_id: str,
    html: str,
    screenshot_png: Optional[bytes] = None,
    url: Optional[str] = None,
    title: Optional[str] = None,
    run_id: Optional[str] = None,
    task_id: Optional[str] = None,
    resume: bool = False,
) -> dict:
    """
    Execute the clone agent for a template.
    
    This is the main entry point for running the clone agent.
    It handles logging, status updates, and error handling.
    
    Args:
        template_id: The WebsiteTemplate ID
        html: Scraped HTML content
        screenshot_png: Raw PNG bytes of screenshot
        url: Source URL
        title: Page title
        run_id: Scrape run ID (for logging)
        task_id: Scrape task ID (for logging)
        
    Returns:
        Result dict with status and stored files
    """
    await _log_clone_event(run_id, task_id, "INFO", f"Starting clone agent for template {template_id}")

    # If an admin/user already requested cancellation, do not start.
    try:
        existing = await db.websitetemplate.find_unique(where={"id": template_id})
        if existing and getattr(existing, "cloneStatus", None) == "CANCELLED":
            await _log_clone_event(run_id, task_id, "INFO", "Clone already cancelled; skipping execution")
            return {"status": "cancelled", "stored_files": []}
    except Exception as e:
        # Non-fatal: proceed even if pre-check fails.
        logger.warning(
            "Best-effort pre-check for clone cancellation failed; proceeding",
            extra={"template_id": template_id, "error": str(e)},
            exc_info=True,
        )
    
    # Set initial status
    await db.websitetemplate.update(
        where={"id": template_id},
        data={
            "cloneStatus": "PENDING",
        }
    )
    
    trace_id = make_langfuse_trace_id("clone", template_id)
    try:
        await db.websitetemplate.update(
            where={"id": template_id},
            data={"cloneLangfuseTraceId": trace_id},
        )
    except Exception as e:
        # Non-fatal: cloning can proceed without persisting trace id.
        logger.warning(
            "Failed to persist clone Langfuse trace id (non-fatal)",
            extra={"template_id": template_id, "trace_id": trace_id, "error": str(e)},
            exc_info=True,
        )

    context = CloneAgentContext(
        template_id=template_id,
        run_id=run_id,
        task_id=task_id,
        resume=resume,
        langfuse_trace_id=trace_id,
    )
    
    agent = CloneAgent(context)
    
    screenshot_b64 = None
    if screenshot_png:
        screenshot_b64 = base64.b64encode(screenshot_png).decode('utf-8')
    
    # Ensure these are always defined even if we exit early due to cancellation.
    stored_files = []
    iterations = 0
    total_tokens = 0

    try:
        # Use streaming for better observability
        
        async for event_type, data in agent.run_streaming(
            html=html,
            screenshot_b64=screenshot_b64,
            url=url,
            title=title
        ):
            # Log events for observability with detailed information
            if event_type == "status":
                phase = data.get("phase", "")
                extra_info = ""
                if "html_size" in data:
                    extra_info = f" (HTML: {data['html_size']:,} chars)"
                if "langfuse_enabled" in data:
                    extra_info += f" [Langfuse: {'ON' if data['langfuse_enabled'] else 'OFF'}]"
                if "max_iterations" in data:
                    extra_info = f" (max {data['max_iterations']} iterations)"
                if "iterations" in data:
                    extra_info = f" after {data['iterations']} iterations"
                await _log_clone_event(run_id, task_id, "INFO", f"Phase: {phase}{extra_info}")
                
            elif event_type == "iteration":
                num = data.get("number", 0)
                max_iter = data.get("max", 30)
                await _log_clone_event(run_id, task_id, "INFO", f"🔄 Iteration {num}/{max_iter}")
                
            elif event_type == "thinking_chunk":
                # Real-time visible text chunks.
                # If the agent is outputting structured decision/check blocks, log them verbosely.
                content = data.get("content", "")
                kind = data.get("kind")
                if not content:
                    pass
                elif kind in {"THINKING", "GLOBAL_DECISIONS", "COMPONENT_DECISIONS", "CHECKS"}:
                    # Log full structured thinking content (no truncation)
                    await _log_clone_event(run_id, task_id, "INFO", f"🧠 {content}")
                else:
                    # Log full thinking content (no truncation)
                    if len(content) > 50:
                        await _log_clone_event(run_id, task_id, "DEBUG", f"💭 {content}")
            elif event_type == "thinking":
                # Model thinking block - emit the full content for observability
                content = data.get("content", "")
                signature = data.get("signature")
                # Log full content (increased limit from 500 to 10000 chars)
                max_preview = 10000
                preview = content if len(content) <= max_preview else content[:max_preview] + "…"
                sig_str = f" [sig={signature[:16]}...]" if signature else ""
                await _log_clone_event(
                    run_id, task_id, "DEBUG",
                    f"💭 MODEL_THINKING ({len(content)} chars){sig_str}: {preview}"
                )
                
            elif event_type == "tool_call":
                file_path = data.get("file_path", "")
                description = data.get("description", "")[:50]
                tool_idx = data.get("tool_index", 1)
                tool_total = data.get("tool_total", 1)
                iteration = data.get("iteration", 0)
                await _log_clone_event(
                    run_id, task_id, "INFO", 
                    f"🔧 [Iter {iteration}] Tool {tool_idx}/{tool_total}: Creating {file_path}"
                )
                if description:
                    await _log_clone_event(run_id, task_id, "DEBUG", f"   └─ {description}")
                
            elif event_type == "file_stored":
                file_path = data.get("file_path", "")
                size = data.get("size", 0)
                success = data.get("success", True)
                order = data.get("order", 0)
                iteration = data.get("iteration", 0)
                status_icon = "✅" if success else "❌"
                await _log_clone_event(
                    run_id, task_id, "INFO", 
                    f"{status_icon} [Iter {iteration}] Stored: {file_path} ({size:,} chars, order={order})"
                )
                if not success and data.get("error"):
                    await _log_clone_event(run_id, task_id, "ERROR", f"   └─ storeComponentFile error: {data['error']}")
                stored_files.append(data)
                
            elif event_type == "tool_error":
                name = data.get("name", "unknown")
                error = data.get("error", "")
                await _log_clone_event(run_id, task_id, "ERROR", f"❌ Tool error ({name}): {error}")
                
            elif event_type == "warning":
                message = data.get("message", "")
                await _log_clone_event(run_id, task_id, "WARN", f"⚠️ {message}")

            elif event_type == "agent_retry":
                reason = data.get("reason", "UNKNOWN")
                attempt = data.get("attempt", 0)
                max_attempts = data.get("max_attempts", 0)
                error = data.get("error", "")
                msg = f"🔁 Retry ({reason}) attempt {attempt}/{max_attempts}"
                if error:
                    msg += f": {error}"
                await _log_clone_event(run_id, task_id, "WARN", msg)
                
            elif event_type == "complete":
                iterations = data.get("iterations", 0)
                max_iterations = data.get("max_iterations", None)
                stored_files = data.get("stored_files", [])
                total_tokens = data.get("total_tokens", 0)
                langfuse = "with Langfuse" if data.get("langfuse_trace") else ""
                iter_text = ""
                if max_iterations:
                    iter_text = f" (max {max_iterations} iterations)"
                elif iterations:
                    iter_text = f" ({iterations} iterations)"
                await _log_clone_event(
                    run_id, task_id, "INFO", 
                    f"🎉 Complete: {len(stored_files)} files{iter_text}, {total_tokens:,} tokens {langfuse}"
                )
                
            elif event_type == "error":
                error_msg = data.get("message", "Unknown error")
                error_type = data.get("type", "Error")
                await _log_clone_event(run_id, task_id, "ERROR", f"❌ {error_type}: {error_msg}")
                return {
                    "status": "failed",
                    "error": error_msg,
                    "stored_files": stored_files
                }
        
        await _log_clone_event(
            run_id, task_id, "INFO", 
            f"✨ Clone agent finished: {len(stored_files)} files in {iterations} iterations"
        )
        
        return {
            "status": "success",
            "stored_files": stored_files,
            "iterations": iterations,
            "total_tokens": total_tokens
        }
    except asyncio.CancelledError:
        await _log_clone_event(run_id, task_id, "WARN", "🛑 Clone agent cancelled")
        now = _utcnow()
        try:
            await db.websitetemplate.update(
                where={"id": template_id},
                data={
                    "cloneStatus": "CANCELLED",
                    "cloneError": "Cancelled by user",
                    "cloneCompletedAt": now,
                },
            )
        except Exception as e:
            logger.warning(
                "Failed to mark clone as cancelled (non-fatal)",
                extra={"template_id": template_id, "error": str(e)},
                exc_info=True,
            )

        return {"status": "cancelled", "stored_files": stored_files}
    except Exception as e:
        error_msg = str(e)
        logger.error(f"Clone agent execution failed: {e}", exc_info=True)
        await _log_clone_event(run_id, task_id, "ERROR", f"💥 Exception: {error_msg}")

        # Update status to failed unless a cancellation was requested.
        try:
            latest = await db.websitetemplate.find_unique(where={"id": template_id})
            if latest and getattr(latest, "cloneStatus", None) != "CANCELLED":
                await db.websitetemplate.update(
                    where={"id": template_id},
                    data={
                        "cloneStatus": "FAILED",
                        "cloneError": error_msg,
                    },
                )
        except Exception as e:
            logger.warning(
                "Failed to update clone status to FAILED (non-fatal)",
                extra={"template_id": template_id, "error": str(e)},
                exc_info=True,
            )

        return {
            "status": "failed",
            "error": error_msg,
            "stored_files": []
        }

    finally:
        # Always best-effort sync Langfuse usage/cost once the run has ended.
        # This should run for success, cancellation, and failure.
        try:
            await _sync_clone_langfuse_totals(template_id, trace_id)
        except Exception as e:
            logger.error(
                "Unhandled exception during final Langfuse sync for clone",
                extra={"template_id": template_id, "trace_id": trace_id, "error": str(e)},
                exc_info=True,
            )


def start_clone_agent_background(
    template_id: str,
    html: str,
    screenshot_png: Optional[bytes] = None,
    url: Optional[str] = None,
    title: Optional[str] = None,
    run_id: Optional[str] = None,
    task_id: Optional[str] = None,
) -> None:
    """
    Start the clone agent in the background (fire-and-forget).
    
    This is called from the scrape pipeline after a template is created.
    """
    logger.info(f"Starting background clone agent for template {template_id}")
    
    task = asyncio.create_task(
        execute_clone_agent(
            template_id=template_id,
            html=html,
            screenshot_png=screenshot_png,
            url=url,
            title=title,
            run_id=run_id,
            task_id=task_id
        )
    )

    _CLONE_TASKS[template_id] = task

    def _cleanup(_: asyncio.Task) -> None:
        # Best-effort cleanup (ignore result/exception here).
        _CLONE_TASKS.pop(template_id, None)

    task.add_done_callback(_cleanup)


async def cancel_clone_agent(
    template_id: str,
    run_id: Optional[str] = None,
    task_id: Optional[str] = None,
) -> dict:
    """Request cancellation of a running clone agent.

    - Marks the template as CANCELLED in DB (so UI stops polling / shows terminal state)
    - Best-effort cancels the in-process asyncio task if present
    """
    now = _utcnow()
    template = await db.websitetemplate.find_unique(where={"id": template_id})
    if not template:
        return {"error": "Template not found"}

    # Idempotent cancel.
    if getattr(template, "cloneStatus", None) == "CANCELLED":
        return {"status": "cancelled"}

    await db.websitetemplate.update(
        where={"id": template_id},
        data={
            "cloneStatus": "CANCELLED",
            "cloneError": "Cancelled by user",
            "cloneCompletedAt": now,
        },
    )
    await _log_clone_event(run_id, task_id, "WARN", f"Cancellation requested for template {template_id}")

    task = _CLONE_TASKS.get(template_id)
    if task and not task.done():
        task.cancel()

    return {"status": "cancelled"}


async def get_clone_status(template_id: str) -> dict:
    """
    Get the current clone status for a template.
    
    Returns:
        dict with status, components count, and any error
    """
    template = await db.websitetemplate.find_unique(
        where={"id": template_id},
        include={"components": True}
    )
    
    if not template:
        return {"error": "Template not found"}
    
    components = template.components or []
    
    return {
        "template_id": template_id,
        "status": template.cloneStatus or "NOT_STARTED",
        "started_at": template.cloneStartedAt.isoformat() if template.cloneStartedAt else None,
        "completed_at": template.cloneCompletedAt.isoformat() if template.cloneCompletedAt else None,
        "error": template.cloneError,
        "components_count": len(components),
        "components": [
            {
                "id": c.id,
                "file_path": c.filePath,
                "file_type": c.fileType,
                "order": c.order,
                "description": c.description,
            }
            for c in sorted(components, key=lambda x: x.order)
        ]
    }


async def get_template_components(template_id: str) -> list:
    """
    Get all converted components for a template.
    
    Returns the full content of each component file.
    """
    components = await db.websitetemplatecomponent.find_many(
        where={"websiteTemplateId": template_id},
        order={"order": "asc"}
    )
    
    return [
        {
            "id": c.id,
            "file_path": c.filePath,
            "content": c.content,
            "file_type": c.fileType,
            "order": c.order,
            "description": c.description,
        }
        for c in components
    ]


async def retry_clone_agent(
    template_id: str,
    run_id: Optional[str] = None,
    task_id: Optional[str] = None,
) -> dict:
    """
    Retry the clone agent for a template that previously failed.
    
    Fetches the HTML from storage and re-runs the clone agent.
    """
    template = await db.websitetemplate.find_unique(where={"id": template_id})
    
    if not template:
        return {"error": "Template not found"}
    
    # Get HTML from storage or DB
    html = None
    screenshot_png = None
    
    if template.htmlStorageKey:
        # Fetch from GCS
        from src.services.storage import storage_service
        html = storage_service.download_text(template.htmlStorageKey)
    elif template.html:
        html = template.html
    
    if not html:
        return {"error": "No HTML available for template"}
    
    # Reset clone status
    await db.websitetemplate.update(
        where={"id": template_id},
        data={
            "cloneStatus": "PENDING",
            "cloneError": None,
            "cloneThreadId": None,
        }
    )
    
    # Delete existing components
    await db.websitetemplatecomponent.delete_many(
        where={"websiteTemplateId": template_id}
    )
    
    # Run the clone agent
    return await execute_clone_agent(
        template_id=template_id,
        html=html,
        screenshot_png=screenshot_png,
        url=template.sourceUrl,
        title=template.label,
        run_id=run_id,
        task_id=task_id
    )


async def continue_clone_agent(
    template_id: str,
    run_id: Optional[str] = None,
    task_id: Optional[str] = None,
) -> dict:
    """Continue a clone agent run from the last LangGraph checkpoint.

    Unlike retry, this does NOT delete existing component files and does NOT reset cloneThreadId.
    It attempts to resume using the stored cloneThreadId + checkpointer.
    """
    template = await db.websitetemplate.find_unique(where={"id": template_id})
    if not template:
        return {"error": "Template not found"}

    # Get HTML from storage or DB
    html = None
    screenshot_png = None
    if template.htmlStorageKey:
        from src.services.storage import storage_service

        html = storage_service.download_text(template.htmlStorageKey)
    elif template.html:
        html = template.html

    if not html:
        return {"error": "No HTML available for template"}

    # Best-effort: fetch latest screenshot for this template (if present in scrape tasks)
    try:
        latest_task = await db.websitetemplatescrapetask.find_first(
            where={"websiteTemplateId": template_id, "screenshotStorageKey": {"not": None}},
            order={"createdAt": "desc"},
        )
        if latest_task and latest_task.screenshotStorageKey:
            from src.services.storage import storage_service

            screenshot_png = storage_service.download_bytes(latest_task.screenshotStorageKey)
    except Exception:
        screenshot_png = None

    # Mark as pending and clear the visible error, but keep components + thread id.
    await db.websitetemplate.update(
        where={"id": template_id},
        data={
            "cloneStatus": "PENDING",
            "cloneError": None,
        },
    )

    return await execute_clone_agent(
        template_id=template_id,
        html=html,
        screenshot_png=screenshot_png,
        url=template.sourceUrl,
        title=template.label,
        run_id=run_id,
        task_id=task_id,
        resume=True,
    )
