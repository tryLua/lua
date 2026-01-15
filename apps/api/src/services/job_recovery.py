"""
Job Recovery Service - Recover files from checkpoints for OOM-killed jobs.

When Cloud Run containers hit memory limits, they are killed instantly (SIGKILL).
This means cleanup code never runs and files created by the agent are lost.

However, LangGraph checkpoints are saved incrementally after each agent step.
This module recovers files from those checkpoints on server startup.

SCALABILITY FEATURES:
- Non-blocking (runs as background task after startup)
- Limited concurrency (prevents DB overload)
- Per-job timeout (prevents hanging on corrupted checkpoints)
- Max jobs limit (prevents overload from mass OOM events)
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict

logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION - Tune these based on your infrastructure
# ============================================================================
MAX_RECOVERY_JOBS = 50  # Max jobs to process per startup (prevents overload)
RECOVERY_TIMEOUT_PER_JOB = 10  # Seconds timeout per job (prevents hanging)
RECOVERY_CONCURRENCY = 3  # Parallel recoveries (balance speed vs DB load)
STARTUP_DELAY_SECONDS = 2  # Delay before starting recovery (let server init)


async def _recover_single_job(
    job,
    conversation_id: str | None,
    db,
    sync_files_fn,
) -> Dict[str, Any]:
    """
    Recover files for a single job with timeout protection.
    
    Args:
        job: The stuck job record
        db: Prisma database client
        sync_files_fn: The sync_files_from_checkpoint_to_db function
        
    Returns:
        Dict with recovery results: {job_id, recovered, error}
    """
    result = {"job_id": job.id, "recovered": 0, "error": None}
    
    try:
        if job.messageId and conversation_id:
            # Wrap sync in timeout to prevent hanging
            try:
                sync_result = await asyncio.wait_for(
                    sync_files_fn(
                        project_id=job.projectId,
                        conversation_id=conversation_id,
                        message_id=job.messageId,
                    ),
                    timeout=RECOVERY_TIMEOUT_PER_JOB,
                )
                result["recovered"] = sync_result.get("synced", 0)
            except asyncio.TimeoutError:
                result["error"] = "timeout"
                logger.warning(f"File recovery timed out for job {job.id}")
    except Exception as e:
        result["error"] = str(e)
    
    # Always mark job as failed (with recovery info in error message)
    error_msg = "Server restarted - job was terminated"
    if result["recovered"] > 0:
        error_msg += f" ({result['recovered']} files recovered)"
    
    await db.job.update(
        where={"id": job.id},
        data={
            "status": "FAILED",
            "error": error_msg,
            "completedAt": datetime.now(timezone.utc)
        }
    )
    
    return result


async def recover_stuck_jobs():
    """
    Background task: Recover files from checkpoints for OOM-killed jobs.
    
    This function should be called via asyncio.create_task() during server
    startup to avoid blocking the startup process.
    
    Flow:
    1. Wait for server to fully initialize
    2. Find jobs stuck in RUNNING/PENDING state
    3. For each job, extract files from checkpoint and save to DB
    4. Mark all stuck jobs as FAILED
    """
    # Small delay to let server fully initialize
    try:
        await asyncio.sleep(STARTUP_DELAY_SECONDS)
    except asyncio.CancelledError:
        logger.debug("Background job recovery cancelled during startup delay")
        return

    logger.debug("Background job recovery started")
    
    try:
        from src.database.client import db
        from src.database.checkpoint_reader import sync_files_from_checkpoint_to_db
        
        # Find stuck jobs (with limit to prevent overload)
        stuck_jobs = await db.job.find_many(
            where={"status": {"in": ["PENDING", "RUNNING"]}},
            take=MAX_RECOVERY_JOBS,
        )
        
        if not stuck_jobs:
            logger.debug("Background recovery: no stuck jobs found")
            return
        
        logger.info(f"🔄 Background recovery: {len(stuck_jobs)} stuck jobs found")
        
        # Batch-load messages to get conversationId (Job only stores messageId)
        message_ids = [j.messageId for j in stuck_jobs if getattr(j, "messageId", None)]
        message_by_id: dict[str, Any] = {}
        if message_ids:
            messages = await db.message.find_many(where={"id": {"in": message_ids}})
            message_by_id = {m.id: m for m in messages}

        # Process with limited concurrency using semaphore
        semaphore = asyncio.Semaphore(RECOVERY_CONCURRENCY)
        
        async def recover_with_limit(job):
            async with semaphore:
                msg = message_by_id.get(getattr(job, "messageId", None))
                conversation_id = getattr(msg, "conversationId", None) if msg else None
                return await _recover_single_job(
                    job,
                    conversation_id,
                    db,
                    sync_files_from_checkpoint_to_db,
                )
        
        # Run recoveries concurrently (semaphore limits parallelism)
        results = await asyncio.gather(
            *[recover_with_limit(job) for job in stuck_jobs],
            return_exceptions=True
        )
        
        # Calculate summary statistics
        total_recovered = sum(
            r.get('recovered', 0) for r in results if isinstance(r, dict)
        )
        failed_count = sum(
            1 for r in results 
            if isinstance(r, Exception) or (isinstance(r, dict) and r.get('error'))
        )
        
        logger.info(
            f"✅ Background recovery complete: "
            f"{len(stuck_jobs)} jobs processed, "
            f"{total_recovered} files recovered, "
            f"{failed_count} errors"
        )
        
    except Exception as e:
        logger.error(f"Background job recovery failed: {e}")


def schedule_job_recovery():
    """
    Schedule job recovery as a background task.
    
    Call this from server startup to initiate non-blocking recovery.
    
    Usage:
        @app.on_event("startup")
        async def startup():
            await connect_db()
            schedule_job_recovery()  # Non-blocking
    """
    task = asyncio.create_task(recover_stuck_jobs())

    def _on_done(t: asyncio.Task) -> None:
        try:
            exc = t.exception()
        except asyncio.CancelledError:
            logger.debug("Job recovery task cancelled")
            return
        except Exception as e:
            logger.error(f"Job recovery task completion check failed: {e}")
            return

        if exc:
            logger.error(f"Job recovery task failed unexpectedly: {exc}")

    task.add_done_callback(_on_done)
    logger.debug("Job recovery task scheduled")
