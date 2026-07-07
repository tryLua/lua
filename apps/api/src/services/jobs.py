"""
Job Service - Core logic for background job execution

Handles job lifecycle:
1. Create job (quick, returns job_id to user)
2. Execute job (long-running, publishes events via PostgreSQL NOTIFY)
3. Stream job events (SSE endpoint subscribes to job)
4. Cancel/query job status

This allows users to refresh/leave while jobs continue in background.

Configurable via environment variables:
- GENERATION_MIN_CREDITS: Minimum credits per generation (default: 0.05)
- FILE_SYNC_MAX_RETRIES: Max retries for file sync (default: 5)
- FILE_SYNC_RETRY_DELAY: Base delay between retries in seconds (default: 0.2)
"""

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Optional, AsyncGenerator, Dict, Any, List

from prisma import Json
from src.database.client import db
from src.services.pubsub import RedisPubSub, publish_job_event
from src.services.points import PointsService, InsufficientCreditsError
from src.services.langfuse_usage import fetch_trace_totals_with_retry
from src.services.langfuse_trace_id import make_langfuse_trace_id
from src.services.storage import storage_service
from src.functions.generate_v2 import generate_code
from src.config.models import get_model_for_user
from src.config.pricing import calculate_credits
from src.utils.logging import bind_log_context, reset_log_context


logger = logging.getLogger(__name__)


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


def _get_float(key: str, default: float) -> float:
    """Get float from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return float(val)
        except ValueError:
            pass
    return default


# Job configuration
GENERATION_MIN_CREDITS = _get_float("GENERATION_MIN_CREDITS", 0.05)
FILE_SYNC_MAX_RETRIES = _get_int("FILE_SYNC_MAX_RETRIES", 5)
FILE_SYNC_RETRY_DELAY = _get_float("FILE_SYNC_RETRY_DELAY", 0.2)


def _upload_reference_images_to_gcs(
    reference_images: List[Dict[str, Any]],
    project_id: str,
) -> List[str]:
    """
    Upload reference images to GCS and return list of signed URLs.
    
    Args:
        reference_images: List of dicts with 'data_url' (base64 data URL)
        project_id: Project ID for organizing uploads
        
    Returns:
        List of GCS signed URLs (valid for 7 days)
    """
    if not reference_images:
        return []
    
    if not storage_service.is_gcp_enabled():
        logger.warning("GCS not enabled - reference images will not be persisted")
        return []
    
    gcs_urls: List[str] = []
    
    for img in reference_images:
        if not isinstance(img, dict):
            continue
        data_url = str(img.get("data_url") or "").strip()
        if not data_url:
            continue
        
        try:
            # Upload to GCS under project folder
            signed_url, blob_name = storage_service.upload_screenshot(
                data_url,
                folder=f"reference_images/{project_id}"
            )
            if signed_url:
                gcs_urls.append(signed_url)
                logger.debug(f"Uploaded reference image to GCS: {blob_name}")
        except Exception as e:
            logger.warning(f"Failed to upload reference image: {e}")
            continue
    
    return gcs_urls


class JobService:
    """
    Service for managing generation jobs.
    
    Flow:
    1. create_job() - Creates job record, returns job_id immediately
    2. execute_job() - Called async, runs the actual generation
    3. stream_job_events() - SSE endpoint streams events to frontend
    """
    
    def __init__(self):
        self.db = db
        self.pubsub = RedisPubSub
        # Best-effort in-process task registry (dev/single-worker). Allows immediate cancellation.
        # In multi-worker deployments, DB flagging still works; task cancellation may be a no-op.
        self._running_tasks: Dict[str, asyncio.Task] = {}
        # Best-effort in-process cache for multimodal inputs (e.g., reference images).
        # NOTE: This is not durable across process restarts. If you need durability, persist in DB or blob storage.
        self._reference_images_by_job: Dict[str, List[Dict[str, Any]]] = {}

    def register_task(self, job_id: str, task: asyncio.Task) -> None:
        if not job_id or not task:
            return
        self._running_tasks[job_id] = task

    def _get_task(self, job_id: str) -> Optional[asyncio.Task]:
        return self._running_tasks.get(job_id)

    def _unregister_task(self, job_id: str) -> None:
        self._running_tasks.pop(job_id, None)
    
    # =========================================================================
    # JOB CREATION
    # =========================================================================
    
    async def create_job(
        self,
        user_id: str,
        project_id: str,
        prompt: str,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        selected_components: Optional[List[Dict[str, Any]]] = None,
        reference_images: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Create a new job and return job info.
        
        This is fast - just creates the DB record.
        The actual execution happens in execute_job().
        
        Args:
            user_id: User creating the job
            project_id: Project to run job for
            prompt: User's prompt
            conversation_history: Optional previous messages
            selected_components: Optional user's selected library components
            
        Returns:
            Job info dict with job_id
        """
        # Validate user exists
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError("User not found")
        
        # Validate project exists and belongs to user
        project = await self.db.project.find_unique(where={"id": project_id})
        if not project:
            raise ValueError("Project not found")
        if project.userId != user_id:
            raise ValueError("Project does not belong to user")
        
        # Check for existing running job for this project
        existing_job = await self.db.job.find_first(
            where={
                "projectId": project_id,
                "status": {"in": ["PENDING", "RUNNING"]}
            }
        )
        if existing_job:
            # Return the existing job instead of creating a new one
            return {
                "job_id": existing_job.id,
                "status": existing_job.status,
                "created_at": existing_job.createdAt.isoformat(),
                "existing": True
            }
        
        # Estimate tokens for credit check
        prompt_tokens = len(prompt) // 4
        history_tokens = sum(
            len(m.get('content', '')) // 4 
            for m in (conversation_history or [])
        )
        estimated_input = prompt_tokens + history_tokens + 2000
        estimated_output = 4000
        
        # Get model for user's plan
        model_config = get_model_for_user(user.plan)
        estimated_credits = calculate_credits(model_config.id, estimated_input, estimated_output)
        estimated_credits = max(GENERATION_MIN_CREDITS, estimated_credits)
        
        # Check if user has enough credits
        if user.points < estimated_credits:
            raise InsufficientCreditsError(estimated_credits, float(user.points))
        
        # Create job record - use scalar field names directly
        job_data = {
            "userId": user_id,
            "projectId": project_id,
            "prompt": prompt,
            "status": "PENDING",
            "progress": 0
        }
        
        # Only add conversationHistory if it has data
        if conversation_history:
            job_data["conversationHistory"] = Json(conversation_history)
        
        # Only add selectedComponents if it has data
        if selected_components:
            job_data["selectedComponents"] = Json(selected_components)
        
        job = await self.db.job.create(data=job_data)

        # Upload reference images to GCS and store URLs for this job.
        # URLs are persisted in the message when it's created (in generate_code_v2).
        if reference_images:
            gcs_urls = _upload_reference_images_to_gcs(reference_images, project_id)
            if gcs_urls:
                # Store GCS URLs (not base64) for the agent to use
                self._reference_images_by_job[job.id] = [
                    {"gcs_url": url} for url in gcs_urls
                ]
                logger.info(f"Uploaded {len(gcs_urls)} reference images to GCS for job {job.id}")
            else:
                # Fallback: keep original base64 if GCS upload failed
                self._reference_images_by_job[job.id] = reference_images
        
        return {
            "job_id": job.id,
            "status": "PENDING",
            "created_at": job.createdAt.isoformat(),
            "estimated_credits": estimated_credits
        }
    
    # =========================================================================
    # JOB EXECUTION
    # =========================================================================
    
    async def execute_job(self, job_id: str) -> None:
        """
        Execute a job (long-running operation).
        
        This is called by:
        - Background task in the same request (for now)
        - Cloud Tasks HTTP call (future)
        
        Publishes events via PostgreSQL NOTIFY as the job progresses.
        Stores all events in JobEvent table for replay.
        """
        # Bind job correlation early so all logs include job_id.
        tokens = bind_log_context(job_id=job_id)

        # Register task early so cancel can interrupt even before first yield.
        try:
            current = asyncio.current_task()
            if current is not None:
                self.register_task(job_id, current)
        except Exception:
            pass

        # Fetch job with relations
        job = await self.db.job.find_unique(
            where={"id": job_id},
            include={"user": True, "project": True}
        )
        
        if not job:
            logger.warning("Job not found", extra={"job_id": job_id})
            return

        # Enrich correlation with user_id once available.
        try:
            tokens.update(bind_log_context(user_id=getattr(job, "userId", None)))
        except Exception:
            pass
        
        if job.status != "PENDING":
            logger.info(
                "Job not pending; skipping execution",
                extra={"job_id": job_id, "status": job.status},
            )
            return
        
        # Update status to RUNNING
        await self.db.job.update(
            where={"id": job_id},
            data={
                "status": "RUNNING",
                "startedAt": datetime.now(timezone.utc),
                # Deterministic per-job trace ID (lets us fetch authoritative tokens/cost from Langfuse later)
                "langfuseTraceId": make_langfuse_trace_id("job", job_id),
            }
        )
        
        # Notify subscribers
        await self._publish_event(job_id, "status", {"status": "RUNNING"})
        
        # Get model for user's plan
        model_config = get_model_for_user(job.user.plan)

        # Enrich selected components (HTML/CSS is stored in Component.structureJson.offlineHtml).
        # The client-side selection often has placeholder reactCode, so we load the source of truth.
        selected_components_enriched: Optional[List[Dict[str, Any]]] = None
        if job.selectedComponents:
            try:
                raw_selected = job.selectedComponents
                if not isinstance(raw_selected, list):
                    raw_selected = []

                selected_components_enriched = []
                for raw in raw_selected[:20]:
                    comp_id = None
                    if isinstance(raw, dict):
                        comp_id = raw.get("id")
                    if not comp_id:
                        continue

                    # Verify the user saved/owns this component.
                    # (Prevents attaching arbitrary component IDs.)
                    link = await self.db.user_components.find_first(
                        where={"userId": job.userId, "componentId": comp_id}
                    )
                    if not link:
                        continue

                    comp = await self.db.component.find_unique(where={"id": comp_id})
                    if not comp:
                        continue

                    structure = comp.structureJson or {}
                    if isinstance(structure, str):
                        try:
                            structure = json.loads(structure)
                        except Exception:
                            structure = {}

                    offline_html = ""
                    if isinstance(structure, dict):
                        offline_html = str(structure.get("offlineHtml") or "")

                    selected_components_enriched.append(
                        {
                            "id": comp.id,
                            "variantName": comp.variantName,
                            "category": str(comp.category) if comp.category is not None else None,
                            "layout": str(comp.layout) if comp.layout is not None else None,
                            "style": str(comp.style) if comp.style is not None else None,
                            "theme": str(comp.theme) if comp.theme is not None else None,
                            "visualDensity": str(comp.visualDensity)
                            if comp.visualDensity is not None
                            else None,
                            "description": comp.description,
                            "tags": comp.tags or [],
                            "reactCode": comp.reactCode,
                            "offlineHtml": offline_html,
                        }
                    )
            except Exception:
                selected_components_enriched = job.selectedComponents
        
        # Reserve credits
        ps = PointsService(self.db)
        prompt_tokens = len(job.prompt) // 4
        history_tokens = sum(
            len(m.get('content', '')) // 4 
            for m in (job.conversationHistory or [])
        )
        estimated_input = prompt_tokens + history_tokens + 2000
        estimated_output = 4000
        
        reservation = None
        total_input_tokens = 0
        total_output_tokens = 0

        class CreditsExhaustedError(Exception):
            def __init__(self, message: str, *, input_tokens: int, output_tokens: int):
                super().__init__(message)
                self.input_tokens = input_tokens
                self.output_tokens = output_tokens
        
        try:
            # Reserve credits
            reservation = await ps.reserve_credits(
                user_id=job.userId,
                estimated_input_tokens=estimated_input,
                estimated_output_tokens=estimated_output,
                model_id=model_config.id,
                project_id=job.projectId
            )

            reserved_credits = float(reservation.get("credits") or 0.0)
            # Best-effort estimates until we get real token_usage events.
            est_input_tokens = int(estimated_input)
            est_output_tokens = 0
            used_real_token_usage = False
            
            await self.db.job.update(
                where={"id": job_id},
                data={"billingStatus": "RESERVED"}
            )
            
            # Publish billing event
            await self._publish_event(job_id, "billing", {
                "reserved_credits": reservation["credits"],
                "balance_after": reservation.get("balance_after")
            })
            
        except InsufficientCreditsError as e:
            await self._fail_job(job_id, f"Insufficient credits: need {e.required:.2f}, have {e.available:.2f}")
            return
        except Exception as e:
            await self._fail_job(job_id, f"Billing error: {str(e)}")
            return
        
        # Track IDs for checkpoint file sync + message persistence
        tracked_project_id = None
        tracked_conversation_id = None
        tracked_message_id = None

        # Event sequence counter (used for stable unique Activity keys)
        event_seq = 0

        # Persist partial assistant content during execution so cancel/refresh never loses chat text.
        partial_assistant_text: str = ""
        last_persist_at = 0.0
        last_persist_len = 0

        def _extract_text_from_interaction_log(payload: Dict[str, Any]) -> str:
            """Extract latest assistant text snapshot from an interaction_log payload."""
            model_data = (payload or {}).get("model") or {}
            messages = model_data.get("messages")
            if not isinstance(messages, list):
                return ""

            for msg in reversed(messages):
                if not isinstance(msg, dict):
                    continue
                if msg.get("type") != "ai":
                    continue

                content = msg.get("content")
                if isinstance(content, str):
                    return content

                if isinstance(content, list):
                    text_parts: List[str] = []
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            text_parts.append(str(block.get("text") or ""))
                        elif isinstance(block, str):
                            text_parts.append(block)
                    return "".join(text_parts)

            return ""

        async def _persist_partial_message(force: bool = False) -> None:
            nonlocal last_persist_at, last_persist_len
            if not tracked_message_id:
                return
            if not partial_assistant_text:
                return

            now = time.time()
            # Throttle DB writes: at most once/sec unless forced, and only if content grew.
            if not force:
                if now - last_persist_at < 1.0:
                    return
                if len(partial_assistant_text) <= last_persist_len:
                    return

            try:
                await self.db.message.update(
                    where={"id": tracked_message_id},
                    data={"content": partial_assistant_text},
                )
                last_persist_at = now
                last_persist_len = len(partial_assistant_text)
            except Exception:
                # Non-fatal: streaming should continue even if a partial write fails.
                return

        async def _sync_files_with_retry() -> None:
            """Attempt checkpoint->DB sync with a short retry window to avoid race with last checkpoint write."""
            if not (tracked_project_id and tracked_conversation_id and tracked_message_id):
                logger.warning(
                    "Cannot sync files - missing tracking IDs",
                    extra={
                        "job_id": job_id,
                        "project_id": tracked_project_id,
                        "conversation_id": tracked_conversation_id,
                        "message_id": tracked_message_id,
                    },
                )
                return

            from src.database.checkpoint_reader import sync_files_from_checkpoint_to_db
            from src.database.redis import redis_client

            last_err: Optional[Exception] = None
            for attempt in range(1, FILE_SYNC_MAX_RETRIES + 1):
                try:
                    sync_result = await sync_files_from_checkpoint_to_db(
                        project_id=tracked_project_id,
                        conversation_id=tracked_conversation_id,
                        message_id=tracked_message_id,
                    )

                    # Invalidate messages cache after artifact persistence
                    await redis_client.delete_pattern(f"proj:{tracked_project_id}:msgs:*")

                    await self._publish_event(job_id, "files_synced", sync_result, persist=True)
                    return
                except Exception as e:
                    last_err = e
                    await asyncio.sleep(min(FILE_SYNC_RETRY_DELAY * attempt, 1.0))

            logger.warning(
                "File sync error (non-fatal)",
                extra={"job_id": job_id, "error": str(last_err)},
            )
            await self._publish_event(job_id, "files_sync_error", {"error": str(last_err)}, persist=True)

        async def _upsert_activity(activity_type: str, key: str, content: Dict[str, Any]) -> None:
            """Persist a message activity in DB (idempotent via unique key)."""
            if not tracked_message_id:
                return
            try:
                await self.db.activity.upsert(
                    where={
                        "messageId_type_key": {
                            "messageId": tracked_message_id,
                            "type": activity_type,
                            "key": key,
                        }
                    },
                    data={
                        "create": {
                            "messageId": tracked_message_id,
                            "type": activity_type,
                            "key": key,
                            "content": Json(content),
                        },
                        "update": {
                            "content": Json(content),
                        },
                    },
                )
            except Exception as e:
                # Non-fatal: generation must continue even if activity persistence fails.
                logger.warning(
                    "[Job %s] Failed to upsert activity (type=%s key=%s): %s",
                    job_id,
                    activity_type,
                    key,
                    e,
                )
                return

        async def _persist_activity_from_event(event_type: str, payload: Dict[str, Any]) -> None:
            """Map streaming events into DB Activity rows for fast reload."""
            nonlocal event_seq
            if not tracked_message_id:
                return

            # Keep keys stable and deterministic where possible.
            if event_type == "thinking":
                event_seq += 1
                await _upsert_activity(
                    "thinking",
                    f"thinking:{job_id}:{event_seq}",
                    {
                        "content": str((payload or {}).get("content") or ""),
                        "timestamp": (payload or {}).get("timestamp"),
                        "signature": (payload or {}).get("signature"),
                    },
                )
            elif event_type == "todo":
                await _upsert_activity(
                    "todo",
                    "latest",
                    {
                        "todos": (payload or {}).get("todos") or [],
                    },
                )
            elif event_type == "file_create":
                path = (payload or {}).get("path")
                if not path:
                    return
                await _upsert_activity(
                    "tool_call",
                    f"file_create:{path}",
                    {
                        "tool": "createOrUpdateFiles",
                        "files": [
                            {
                                "path": path,
                                "action": str((payload or {}).get("action") or "created"),
                            }
                        ],
                    },
                )
            elif event_type == "file_read":
                path = (payload or {}).get("path")
                if not path:
                    return
                await _upsert_activity(
                    "tool_call",
                    f"file_read:{path}",
                    {
                        "tool": "readFiles",
                        "files": [path],
                    },
                )
        
        CANCEL_REQUEST_FLAG = "__CANCEL_REQUESTED__"

        try:
            # Run the actual generation
            async for event in generate_code(
                prompt=job.prompt,
                project_id=job.projectId,
                user_id=job.userId,
                conversation_history=job.conversationHistory,
                model_id=model_config.id,
                selected_components=selected_components_enriched,
                reference_images=self._reference_images_by_job.pop(job_id, None),
                job_id=job_id,
            ):
                # Check if job was cancelled (fetch full job, Prisma Python doesn't support select)
                cancelled_job = await self.db.job.find_unique(where={"id": job_id})
                if cancelled_job:
                    cancel_requested = (
                        cancelled_job.currentStep == CANCEL_REQUEST_FLAG
                        or (
                            cancelled_job.status == "CANCELLED"
                            and cancelled_job.completedAt is None
                        )
                    )
                    if cancel_requested:
                        logger.info("Cancel requested; stopping execution", extra={"job_id": job_id})
                        raise asyncio.CancelledError("Job cancelled by user")
                
                # Track IDs for checkpoint sync
                if event.get("type") == "tracking":
                    tracking_data = event.get("data", {})
                    tracked_project_id = tracking_data.get("project_id")
                    tracked_conversation_id = tracking_data.get("conversation_id")
                    # IMPORTANT: Use assistant_message_id - checkpoint is stored with this ID!
                    tracked_message_id = tracking_data.get("assistant_message_id")
                    logger.debug(
                        "Tracking IDs",
                        extra={
                            "job_id": job_id,
                            "project_id": tracked_project_id,
                            "conversation_id": tracked_conversation_id,
                            "message_id": tracked_message_id,
                        },
                    )

                    # Link job -> assistant message for debugging/recovery.
                    if tracked_message_id:
                        try:
                            await self.db.job.update(
                                where={"id": job_id},
                                data={"messageId": tracked_message_id},
                            )
                        except Exception:
                            pass

                
                # Track token usage
                if event.get("type") == "token_usage":
                    token_data = event.get("data", {})
                    total_input_tokens = token_data.get("input_tokens", total_input_tokens)
                    total_output_tokens = token_data.get("output_tokens", total_output_tokens)

                    if isinstance(total_input_tokens, int) and isinstance(total_output_tokens, int):
                        used_real_token_usage = True

                        # If we've hit the reserved budget, try to top-up from remaining balance.
                        if reserved_credits > 0:
                            current_cost = calculate_credits(
                                model_config.id,
                                total_input_tokens or est_input_tokens,
                                total_output_tokens,
                            )
                            if current_cost >= reserved_credits:
                                try:
                                    topup_amount = max(GENERATION_MIN_CREDITS, round(reserved_credits * 0.5, 2))
                                    topup = await ps.reserve_additional_credits(
                                        user_id=job.userId,
                                        transaction_id=reservation["transaction_id"],
                                        additional_credits=topup_amount,
                                    )
                                    reserved_credits = round(reserved_credits + float(topup["credits"]), 4)
                                    reservation["credits"] = reserved_credits

                                    await self._publish_event(
                                        job_id,
                                        "billing_topup",
                                        {
                                            "added_credits": float(topup["credits"]),
                                            "reserved_credits": reserved_credits,
                                            "balance_after": topup.get("balance_after"),
                                        },
                                        persist=True,
                                    )
                                except InsufficientCreditsError:
                                    await self._publish_event(
                                        job_id,
                                        "credits_exhausted",
                                        {
                                            "reserved_credits": reserved_credits,
                                            "estimated_credits_used": round(float(current_cost), 4),
                                            "input_tokens": total_input_tokens,
                                            "output_tokens": total_output_tokens,
                                            "message": "Credits exhausted. Please add credits to continue.",
                                        },
                                        persist=True,
                                    )
                                    raise CreditsExhaustedError(
                                        "Credits exhausted. Please add credits to continue.",
                                        input_tokens=total_input_tokens or est_input_tokens,
                                        output_tokens=total_output_tokens,
                                    )
                
                # Update progress for certain events
                if event.get("type") == "todo":
                    await self._update_progress(job_id, event.get("data", {}))

                # Persist activities for fast message reload (no checkpoints on read path)
                try:
                    await _persist_activity_from_event(event.get("type"), event.get("data") or {})
                except Exception as e:
                    # Non-fatal: generation must continue even if activity persistence fails.
                    logger.warning(
                        "[Job %s] Failed to persist activity from event (type=%s): %s",
                        job_id,
                        event.get("type"),
                        e,
                    )

                # Persist partial assistant message content continuously
                try:
                    if event.get("type") == "interaction_log":
                        snapshot = _extract_text_from_interaction_log(event.get("data") or {})
                        if snapshot:
                            partial_assistant_text = snapshot
                            await _persist_partial_message()
                    elif event.get("type") == "content":
                        payload = event.get("data") or {}
                        text_delta = payload.get("text")
                        if isinstance(text_delta, str) and text_delta:
                            partial_assistant_text += text_delta
                            await _persist_partial_message()
                except Exception:
                    pass

                # Best-effort budget guard when token_usage isn't available yet.
                # We estimate output tokens from streamed text and stop when the reserved budget is used up.
                if reservation and reserved_credits > 0 and not used_real_token_usage:
                    est_output_tokens = max(est_output_tokens, len(partial_assistant_text) // 4)
                    est_cost = calculate_credits(model_config.id, est_input_tokens, est_output_tokens)
                    if est_cost >= reserved_credits:
                        try:
                            topup_amount = max(GENERATION_MIN_CREDITS, round(reserved_credits * 0.5, 2))
                            topup = await ps.reserve_additional_credits(
                                user_id=job.userId,
                                transaction_id=reservation["transaction_id"],
                                additional_credits=topup_amount,
                            )
                            reserved_credits = round(reserved_credits + float(topup["credits"]), 4)
                            reservation["credits"] = reserved_credits

                            await self._publish_event(
                                job_id,
                                "billing_topup",
                                {
                                    "added_credits": float(topup["credits"]),
                                    "reserved_credits": reserved_credits,
                                    "balance_after": topup.get("balance_after"),
                                },
                                persist=True,
                            )
                        except InsufficientCreditsError:
                            await self._publish_event(
                                job_id,
                                "credits_exhausted",
                                {
                                    "reserved_credits": reserved_credits,
                                    "estimated_credits_used": round(float(est_cost), 4),
                                    "input_tokens": est_input_tokens,
                                    "output_tokens": est_output_tokens,
                                    "message": "Credits exhausted. Please add credits to continue.",
                                },
                                persist=True,
                            )
                            raise CreditsExhaustedError(
                                "Credits exhausted. Please add credits to continue.",
                                input_tokens=est_input_tokens,
                                output_tokens=est_output_tokens,
                            )
                
                # Serialize event data to ensure it's JSON-compatible
                event_data = event.get("data", {})
                try:
                    # Try to serialize - this catches non-JSON-serializable types
                    serialized_data = json.loads(json.dumps(event_data, default=str))
                except (TypeError, ValueError):
                    # If serialization fails, convert to string representation
                    serialized_data = {"_raw": str(event_data)}
                
                # Store event in DB
                await self.db.jobevent.create(
                    data={
                        "jobId": job_id,
                        "type": event.get("type", "unknown"),
                        "data": Json(serialized_data)
                    }
                )
                
                # Publish to subscribers
                await self._publish_event(job_id, event.get("type"), serialized_data)
            
            # Ensure latest assistant content is flushed before finalization
            await _persist_partial_message(force=True)

            # Invalidate project message caches once at finalization (activities/content may have changed).
            if tracked_project_id:
                try:
                    from src.database.redis import redis_client
                    await redis_client.delete_pattern(f"proj:{tracked_project_id}:msgs:*")
                except Exception:
                    pass

            # Persist files on successful completion as well.
            # This makes project artifacts durable even if the client disconnects after completion.
            await _sync_files_with_retry()

            # Job completed successfully
            await self._complete_job(
                job_id, reservation, ps,
                total_input_tokens, total_output_tokens,
                model_config.id,
                tracked_project_id, tracked_conversation_id, tracked_message_id
            )
            
        except asyncio.CancelledError:
            # Flush partial content + try to persist files even on cancel.
            await _persist_partial_message(force=True)
            await _sync_files_with_retry()
            await self._cancel_job(
                job_id, reservation, ps,
                total_input_tokens, total_output_tokens,
                model_config.id
            )
            
        except Exception as e:
            logger.error("Job execution error", exc_info=True, extra={"job_id": job_id})
            await _persist_partial_message(force=True)
            await _sync_files_with_retry()
            if 'CreditsExhaustedError' in type(e).__name__:
                # Stop early with a clear error. Charge partial based on best available token counts.
                input_toks = getattr(e, 'input_tokens', total_input_tokens)
                output_toks = getattr(e, 'output_tokens', total_output_tokens)
                await self._fail_job(
                    job_id,
                    str(e),
                    reservation,
                    ps,
                    int(input_toks or 0),
                    int(output_toks or 0),
                    model_config.id,
                )
            else:
                await self._fail_job(
                    job_id, str(e), reservation, ps,
                    total_input_tokens, total_output_tokens,
                    model_config.id
                )

        finally:
            self._unregister_task(job_id)
            reset_log_context(tokens)
    
    # =========================================================================
    # JOB STATUS UPDATES
    # =========================================================================
    
    async def _publish_event(
        self,
        job_id: str,
        event_type: str,
        data: Dict[str, Any],
        *,
        persist: bool = False,
    ) -> None:
        """Publish event to subscribers and (optionally) persist it for replay."""

        # Normalize to JSON-safe payloads (handles Decimal/datetime/etc via default=str)
        try:
            serialized_data = json.loads(json.dumps(data, default=str))
        except (TypeError, ValueError):
            serialized_data = {"_raw": str(data)}

        if persist:
            try:
                await self.db.jobevent.create(
                    data={
                        "jobId": job_id,
                        "type": event_type,
                        "data": Json(serialized_data),
                    }
                )
            except Exception:
                # Non-fatal: streaming should continue even if persistence fails.
                pass

        await publish_job_event(job_id, event_type, serialized_data)
        # This is very chatty; keep it at DEBUG so prod stays clean.
        logger.debug("Job event published", extra={"job_id": job_id, "event_type": event_type})

    
    async def _update_progress(self, job_id: str, todo_data: Dict[str, Any]) -> None:
        """Update job progress based on todo status."""
        # Simple progress estimation based on todo status
        status = todo_data.get("status", "pending")
        text = todo_data.get("text", "")
        
        # Update current step
        await self.db.job.update(
            where={"id": job_id},
            data={"currentStep": text[:100] if text else None}
        )

    async def _sync_langfuse_usage(self, job_id: str) -> None:
        # Best-effort: sync authoritative usage/cost from Langfuse into DB (non-billing).
        try:
            trace_id = make_langfuse_trace_id("job", job_id)
            totals = await fetch_trace_totals_with_retry(trace_id)
            if totals is not None and (
                totals.cost_usd > 0 or totals.input_tokens > 0 or totals.output_tokens > 0
            ):
                data: dict = {
                    "langfuseSyncedAt": datetime.now(timezone.utc),
                }
                if totals.cost_usd > 0:
                    data["langfuseCostUsd"] = float(totals.cost_usd)
                # Only write token fields when present to avoid null -> 0.
                if totals.input_tokens > 0 or totals.output_tokens > 0:
                    data["langfuseInputTokens"] = int(totals.input_tokens)
                    data["langfuseOutputTokens"] = int(totals.output_tokens)
                if len(data) > 1:
                    await self.db.job.update(where={"id": job_id}, data=data)
        except Exception as e:
            # Non-fatal: if Langfuse usage sync fails, continue without blocking job completion.
            logger.warning(
                "Failed to sync job Langfuse usage (non-fatal)",
                extra={"job_id": job_id, "error": str(e)},
                exc_info=True,
            )
    
    async def _complete_job(
        self, job_id: str, reservation: dict, ps: PointsService,
        input_tokens: int, output_tokens: int, model_id: str,
        tracked_project_id: Optional[str] = None,
        tracked_conversation_id: Optional[str] = None,
        tracked_message_id: Optional[str] = None
    ) -> None:
        """Mark job as completed and finalize billing."""
        
        # Finalize credits
        final_input_tokens = int(input_tokens or 0)
        final_output_tokens = int(output_tokens or 0)
        if final_input_tokens <= 0 and final_output_tokens <= 0:
            # Fallback for no token reporting
            final_input_tokens = 1000
            final_output_tokens = 500

        credits_used = await ps.finalize_credits(
            reservation=reservation,
            input_tokens=final_input_tokens,
            output_tokens=final_output_tokens,
            model_id=model_id,
        )
        
        # Get updated user balance
        user = await self.db.user.find_unique(where={"id": reservation["user_id"]})
        
        await self.db.job.update(
            where={"id": job_id},
            data={
                "status": "COMPLETED",
                "completedAt": datetime.now(timezone.utc),
                "inputTokens": final_input_tokens,
                "outputTokens": final_output_tokens,
                "creditsUsed": credits_used,
                "billingStatus": "FINALIZED",
                "progress": 100,
            }
        )

        await self._sync_langfuse_usage(job_id)
        
        await self._publish_event(job_id, "billing_final", {
            "credits_charged": credits_used,
            "new_balance": round(float(user.points), 2) if user else 0,
            "tokens_used": {"input": final_input_tokens, "output": final_output_tokens}
        }, persist=True)
        
        # NOTE: Files are synced during execution finalization (including cancel/fail) in execute_job.
        
        await self._publish_event(job_id, "completed", {
            "credits_used": credits_used
        }, persist=True)
        
        logger.info(
            "Job completed",
            extra={"job_id": job_id, "credits_used": round(float(credits_used), 6)},
        )
    
    async def _fail_job(
        self, job_id: str, error: str,
        reservation: Optional[dict] = None, ps: Optional[PointsService] = None,
        input_tokens: int = 0, output_tokens: int = 0, model_id: Optional[str] = None
    ) -> None:
        """Mark job as failed and handle billing."""
        
        billing_status = "PENDING"
        
        if reservation and ps:
            try:
                if input_tokens > 0 or output_tokens > 0:
                    await ps.charge_partial(
                        reservation, input_tokens, output_tokens,
                        model_id, f"Failed: {error[:50]}"
                    )
                    billing_status = "PARTIAL"
                else:
                    await ps.refund_credits(reservation, f"Failed: {error[:50]}")
                    billing_status = "REFUNDED"
            except Exception as e:
                logger.error(
                    "Billing error during failure handling",
                    exc_info=True,
                    extra={"job_id": job_id},
                )
        
        await self.db.job.update(
            where={"id": job_id},
            data={
                "status": "FAILED",
                "completedAt": datetime.now(timezone.utc),
                "error": error[:500],
                "billingStatus": billing_status,
                "inputTokens": input_tokens,
                "outputTokens": output_tokens
            }
        )

        await self._sync_langfuse_usage(job_id)
        
        await self._publish_event(job_id, "failed", {"error": error}, persist=True)
        logger.warning("Job failed", extra={"job_id": job_id, "error": error[:200]})
    
    async def _cancel_job(
        self,
        job_id: str,
        reservation: Optional[dict],
        ps: Optional[PointsService],
        input_tokens: int,
        output_tokens: int,
        model_id: Optional[str],
    ) -> None:
        """Mark job as cancelled and handle billing."""

        # If we cancelled before reservation was created (or billing service isn't available),
        # still mark the job as cancelled without trying to charge/refund.
        if not reservation or not ps or not model_id:
            await self.db.job.update(
                where={"id": job_id},
                data={
                    "status": "CANCELLED",
                    "completedAt": datetime.now(timezone.utc),
                    "billingStatus": "REFUNDED",
                    "inputTokens": input_tokens,
                    "outputTokens": output_tokens,
                },
            )
            await self._publish_event(job_id, "cancelled", {}, persist=True)
            logger.info("Job cancelled (no reservation)", extra={"job_id": job_id})
            return

        billing_status = "REFUNDED"

        try:
            if input_tokens > 0 or output_tokens > 0:
                await ps.charge_partial(
                    reservation, input_tokens, output_tokens,
                    model_id, "User cancelled"
                )
                billing_status = "PARTIAL"
            else:
                await ps.refund_credits(reservation, "User cancelled")
        except Exception as e:
            logger.error(
                "Billing error during cancellation",
                exc_info=True,
                extra={"job_id": job_id},
            )

        await self.db.job.update(
            where={"id": job_id},
            data={
                "status": "CANCELLED",
                "completedAt": datetime.now(timezone.utc),
                "billingStatus": billing_status,
                "inputTokens": input_tokens,
                "outputTokens": output_tokens
            }
        )

        await self._sync_langfuse_usage(job_id)
        
        await self._publish_event(job_id, "cancelled", {}, persist=True)
        logger.info("Job cancelled", extra={"job_id": job_id})
    
    # =========================================================================
    # JOB QUERIES
    # =========================================================================
    
    async def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job status and details."""
        job = await self.db.job.find_unique(where={"id": job_id})
        if not job:
            return None
        
        return {
            "job_id": job.id,
            "project_id": job.projectId,
            "user_id": job.userId,
            "status": job.status,
            "progress": job.progress,
            "current_step": job.currentStep,
            "created_at": job.createdAt.isoformat(),
            "started_at": job.startedAt.isoformat() if job.startedAt else None,
            "completed_at": job.completedAt.isoformat() if job.completedAt else None,
            "error": job.error,
            "credits_used": job.creditsUsed,
            "tokens": {
                "input": job.inputTokens,
                "output": job.outputTokens
            }
        }
    
    async def get_project_active_job(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Get active (pending/running) job for a project."""
        job = await self.db.job.find_first(
            where={
                "projectId": project_id,
                "status": {"in": ["PENDING", "RUNNING"]}
            },
            order={"createdAt": "desc"}
        )
        
        if not job:
            return None
        
        return await self.get_job(job.id)
    
    async def cancel_job(self, job_id: str, user_id: str) -> Dict[str, Any]:
        """Cancel a running job."""
        job = await self.db.job.find_unique(where={"id": job_id})
        
        if not job:
            raise ValueError("Job not found")
        
        if job.userId != user_id:
            raise ValueError("Not your job")

        # Idempotent cancel: if job is already terminal, don't 400.
        if job.status in ["COMPLETED", "FAILED"] or (job.status == "CANCELLED" and job.completedAt):
            return {"status": "noop", "job_id": job_id, "job_status": job.status}

        CANCEL_REQUEST_FLAG = "__CANCEL_REQUESTED__"

        if job.status == "PENDING":
            # Job hasn't started; safe to mark terminal immediately.
            await self.db.job.update(
                where={"id": job_id},
                data={
                    "status": "CANCELLED",
                    "completedAt": datetime.now(timezone.utc),
                    "billingStatus": "REFUNDED",
                },
            )
            await self._publish_event(job_id, "cancelled", {}, persist=True)
            return {"status": "cancelled", "job_id": job_id}

        if job.currentStep == CANCEL_REQUEST_FLAG or (job.status == "CANCELLED" and job.completedAt is None):
            # Already requested.
            return {"status": "cancelling", "job_id": job_id}

        # RUNNING: request cancellation without emitting terminal state.
        # IMPORTANT: mark status=CANCELLED immediately (but keep completedAt NULL)
        # so new generations don't get attached to this still-running job.
        # The executor will observe the flag/status, flush persistence, then set completedAt
        # and emit the real terminal 'cancelled' event.
        await self.db.job.update(
            where={"id": job_id},
            data={
                "status": "CANCELLED",
                "currentStep": CANCEL_REQUEST_FLAG,
            },
        )

        await self._publish_event(job_id, "cancelling", {}, persist=True)

        # Best-effort immediate cancellation in this process.
        task = self._get_task(job_id)
        if task and not task.done():
            task.cancel()

        return {"status": "cancelling", "job_id": job_id}
    
    # =========================================================================
    # EVENT STREAMING
    # =========================================================================
    
    async def stream_job_events(self, job_id: str, user_id: str) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream job events for SSE endpoint.
        
        If job is already completed, returns stored events.
        If job is running, subscribes to live events.
        """
        job = await self.db.job.find_unique(where={"id": job_id})
        
        if not job:
            yield {"type": "error", "data": {"error": "Job not found"}}
            return
        
        if job.userId != user_id:
            yield {"type": "error", "data": {"error": "Not your job"}}
            return
        
        # Send initial status
        yield {
            "type": "status",
            "data": {
                "status": job.status,
                "progress": job.progress,
                "current_step": job.currentStep
            }
        }
        
        # If job already completed, return stored events
        # NOTE: status=CANCELLED is terminal only when completedAt is set. During RUNNING cancellation
        # we request cancel via currentStep flag so the stream stays alive for finalization events.
        if job.status in ["COMPLETED", "FAILED"] or (job.status == "CANCELLED" and job.completedAt):
            events = await self.db.jobevent.find_many(
                where={"jobId": job_id},
                order={"createdAt": "asc"}
            )
            
            for event in events:
                yield {"type": event.type, "data": event.data}
            
            # Send terminal event
            if job.status == "COMPLETED":
                yield {"type": "completed", "data": {"credits_used": job.creditsUsed}}
            elif job.status == "FAILED":
                yield {"type": "failed", "data": {"error": job.error}}
            else:
                yield {"type": "cancelled", "data": {}}
            
            return
        
        # For running jobs, first replay stored events (important for tracking IDs after page refresh)
        stored_events = await self.db.jobevent.find_many(
            where={"jobId": job_id},
            order={"createdAt": "asc"}
        )
        
        for event in stored_events:
            yield {"type": event.type, "data": event.data}
        
        # Subscribe to live events for running jobs.
        # If Redis pub/sub is unavailable (common in local dev), fall back to polling persisted JobEvent rows.
        try:
            async for event in self.pubsub.subscribe(job_id):
                yield event

                # Break on terminal events
                # Note: "complete" is the agent's internal signal, "completed" is the final job status
                if event.get("type") in ["complete", "completed", "failed", "cancelled"]:
                    break
        except Exception:
            logger.warning(
                "Pub/sub unavailable; falling back to DB polling for job events",
                extra={"job_id": job_id},
                exc_info=True,
            )

            seen_event_ids = {e.id for e in stored_events}
            last_seen_created_at = stored_events[-1].createdAt if stored_events else None
            last_heartbeat = asyncio.get_running_loop().time()

            while True:
                # Keep the SSE connection alive.
                now = asyncio.get_running_loop().time()
                if now - last_heartbeat >= 15:
                    last_heartbeat = now
                    yield {"type": "heartbeat", "data": {"source": "db_poll"}}

                job = await self.db.job.find_unique(where={"id": job_id})
                if not job:
                    yield {"type": "error", "data": {"error": "Job not found"}}
                    return

                where = {"jobId": job_id}
                if last_seen_created_at is not None:
                    # Use gte to avoid missing events with identical timestamps; dedupe by id.
                    where["createdAt"] = {"gte": last_seen_created_at}

                try:
                    new_events = await self.db.jobevent.find_many(where=where, order={"createdAt": "asc"})
                except Exception:
                    new_events = []

                for e in new_events:
                    if e.id in seen_event_ids:
                        continue
                    seen_event_ids.add(e.id)
                    last_seen_created_at = e.createdAt
                    yield {"type": e.type, "data": e.data}

                    if e.type in ["complete", "completed", "failed", "cancelled"]:
                        return

                # Terminal by job status (covers cases where terminal event wasn't persisted).
                if job.status in ["COMPLETED", "FAILED"] or (job.status == "CANCELLED" and job.completedAt):
                    if job.status == "COMPLETED":
                        yield {"type": "completed", "data": {"credits_used": job.creditsUsed}}
                    elif job.status == "FAILED":
                        yield {"type": "failed", "data": {"error": job.error}}
                    else:
                        yield {"type": "cancelled", "data": {}}
                    return

                await asyncio.sleep(1.0)


# Singleton instance
job_service = JobService()
