from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import json
import asyncio
import logging
import base64
from src.middleware import get_current_user
from src.database.client import db
from src.services.points import PointsService, InsufficientCreditsError
from src.config import get_model_for_user, calculate_credits
from src.functions.generate_v2 import generate_code
from src.services.jobs import job_service
from src.utils.logging import bind_log_context
from src.utils.serialization import custom_serializer

logger = logging.getLogger(__name__)

router = APIRouter()


def _bind_job_id_to_request_log_context(http_request: Request, job_id: str) -> None:
    try:
        log_tokens = getattr(getattr(http_request, "state", None), "log_tokens", None)
        new_tokens = bind_log_context(job_id=job_id)
        if isinstance(log_tokens, dict):
            log_tokens.update(new_tokens)
        else:
            http_request.state.log_tokens = new_tokens
    except Exception:
        logger.warning("Failed to bind job_id to log context", extra={"job_id": job_id}, exc_info=True)

# Input validation constants
MAX_PROMPT_LENGTH = 50000  # 50k characters max
MAX_REFERENCE_IMAGES = 2
MAX_REFERENCE_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB per image


class ReferenceImage(BaseModel):
    data_url: str = Field(..., min_length=1)
    name: Optional[str] = Field(None, max_length=200)

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=MAX_PROMPT_LENGTH)
    conversation_history: Optional[List[Dict[str, Any]]] = None
    project_id: Optional[str] = Field(None, max_length=50)
    user_id: Optional[str] = Field(None, max_length=50)
    selected_components: Optional[List[Dict[str, Any]]] = None

class CreateJobRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    project_id: str
    conversation_history: Optional[List[Dict[str, Any]]] = None
    selected_components: Optional[List[Dict[str, Any]]] = None
    reference_images: Optional[List[ReferenceImage]] = None


def _validate_reference_images(reference_images: Optional[List[ReferenceImage]]) -> Optional[List[Dict[str, Any]]]:
    if not reference_images:
        return None
    if len(reference_images) > MAX_REFERENCE_IMAGES:
        raise HTTPException(status_code=400, detail=f"Max {MAX_REFERENCE_IMAGES} reference images allowed")

    cleaned: List[Dict[str, Any]] = []
    for img in reference_images:
        data_url = (img.data_url or "").strip()
        if not data_url.startswith("data:image/"):
            raise HTTPException(status_code=400, detail="Reference images must be data URLs starting with data:image/")
        if "base64," not in data_url:
            raise HTTPException(status_code=400, detail="Reference images must be base64-encoded data URLs")

        # Best-effort size check based on decoded base64 payload.
        try:
            b64 = data_url.split("base64,", 1)[1]
            raw = base64.b64decode(b64, validate=False)
            if len(raw) > MAX_REFERENCE_IMAGE_BYTES:
                raise HTTPException(status_code=400, detail=f"Each reference image must be <= {MAX_REFERENCE_IMAGE_BYTES // (1024*1024)}MB")
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid reference image encoding")

        cleaned.append({"data_url": data_url, "name": img.name})
    return cleaned

@router.post("/api/generate")
async def generate(
    http_request: Request,
    request: GenerateRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Generate code based on prompt.
    
    Flow:
    1. Validate user exists and has credits
    2. Reserve estimated credits based on token estimates
    3. Run AI generation (streaming)
    4. Finalize credits based on actual token usage
    5. On error: refund if AI wasn't called, charge actual if it was
    
    Returns a streaming response with Server-Sent Events.
    Requires authentication.
    """
    # Use authenticated user's ID if not provided
    user_id = request.user_id or current_user["user_id"]
    
    # Verify user is generating for themselves
    if user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Can only generate for yourself")

    # INDUSTRY STANDARD PATH: if we have a project, use durable jobs + event log.
    # This makes refresh/cancel/network failures reliable because streaming is only a viewer.
    if request.project_id:
        job = await job_service.create_job(
            user_id=user_id,
            project_id=request.project_id,
            prompt=request.prompt,
            conversation_history=request.conversation_history,
            selected_components=request.selected_components,
        )

        # Bind job_id for request-scoped log correlation.
        _bind_job_id_to_request_log_context(http_request, job["job_id"])

        # Start execution in background if this is a newly created job.
        # If create_job returned an existing running job, execute_job will no-op.
        asyncio.create_task(job_service.execute_job(job["job_id"]))

        async def job_event_generator():
            async for event in job_service.stream_job_events(job["job_id"], user_id):
                yield f'data: {json.dumps(event, default=custom_serializer)}\n\n'

        return StreamingResponse(
            job_event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    
    # Get user and check credits
    user = await db.user.find_unique(where={"id": user_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Estimate tokens needed (conservative estimate for reservation)
    # Prompt length / 4 gives rough token count, add buffer for system prompt (~2000 tokens)
    prompt_tokens = len(request.prompt) // 4
    history_tokens = sum(len(m.get('content', '')) // 4 for m in (request.conversation_history or []))
    estimated_input = prompt_tokens + history_tokens + 2000  # Add system prompt buffer
    estimated_output = 4000  # Conservative output estimate (most responses are under this)
    
    # Get the appropriate model for this user's plan
    model_config = get_model_for_user(user.plan)
    
    # Calculate estimated credits based on token estimates
    estimated_credits = calculate_credits(model_config.id, estimated_input, estimated_output)
    
    # Ensure minimum reservation
    estimated_credits = max(0.05, estimated_credits)
    
    # Check if user has enough credits
    ps = PointsService(db)
    has_enough, balance = await ps.check_credits(user_id, estimated_credits)
    
    if not has_enough:
        raise HTTPException(
            status_code=402,  # Payment Required
            detail={
                "error": "insufficient_credits",
                "required": estimated_credits,
                "available": balance,
                "message": f"You need {estimated_credits:.2f} credits but only have {balance:.2f}. Please upgrade or buy more credits."
            }
        )
    
    try:
        # Reserve credits based on estimates
        reservation = await ps.reserve_credits(
            user_id=user_id,
            estimated_input_tokens=estimated_input,
            estimated_output_tokens=estimated_output,
            model_id=model_config.id,
            project_id=request.project_id
        )
        
        async def event_generator():
            total_input_tokens = 0
            total_output_tokens = 0
            ai_was_called = False
            
            # Track IDs for checkpoint file sync
            tracked_project_id = None
            tracked_conversation_id = None
            tracked_assistant_message_id = None
            
            try:
                # Send initial event with reservation info
                yield f'data: {json.dumps({"type": "billing", "data": {"reserved_credits": reservation["credits"], "balance_after": round(balance - reservation["credits"], 2)}}, default=custom_serializer)}\n\n'
                
                async for event in generate_code(
                    prompt=request.prompt,
                    project_id=request.project_id,
                    user_id=user_id,
                    conversation_history=request.conversation_history,
                    model_id=model_config.id,
                    selected_components=request.selected_components,
                ):
                    ai_was_called = True
                    
                    # Track IDs for checkpoint sync
                    if event.get("type") == "tracking":
                        tracking_data = event.get("data", {})
                        tracked_project_id = tracking_data.get("project_id")
                        tracked_conversation_id = tracking_data.get("conversation_id")
                        # IMPORTANT:
                        # Our LangGraph thread_id is built using the *assistant_message_id*
                        # (see src/functions/generate_v2.py -> get_thread_id(..., assistant_message_id)).
                        # If we sync using the user message id, we will look up a different (non-existent)
                        # checkpoint thread and sync 0 files.
                        tracked_assistant_message_id = (
                            tracking_data.get("assistant_message_id")
                            or tracking_data.get("user_message_id")
                        )
                        logger.info(
                            f"📍 Tracking IDs: proj={tracked_project_id}, conv={tracked_conversation_id}, assistant_msg={tracked_assistant_message_id}"
                        )
                    
                    # Track token usage from events
                    if event.get("type") == "token_usage":
                        token_data = event.get("data", {})
                        input_tkns = token_data.get("input_tokens", 0)
                        output_tkns = token_data.get("output_tokens", 0)
                        if input_tkns > 0 or output_tkns > 0:
                            total_input_tokens = input_tkns  # Use latest total, not cumulative
                            total_output_tokens = output_tkns
                            logger.info(f"📊 Token usage received: {input_tkns} in, {output_tkns} out")
                    
                    # Log outgoing event
                    logger.info(f"📤 Sending Event: {event['type']}")
                    
                    # Format as Server-Sent Event
                    yield f'data: {json.dumps(event, default=custom_serializer)}\n\n'
                
                # Finalize credits with actual usage
                if total_input_tokens > 0 or total_output_tokens > 0:
                    logger.info(f"💰 Finalizing with ACTUAL tokens: {total_input_tokens} in, {total_output_tokens} out")
                    actual_credits = await ps.finalize_credits(
                        reservation=reservation,
                        input_tokens=total_input_tokens,
                        output_tokens=total_output_tokens,
                        model_id=model_config.id,
                        project_id=request.project_id
                    )
                else:
                    # No tokens reported - this shouldn't happen, log a warning
                    # Use minimal fallback to avoid overcharging
                    logger.warning(f"⚠️ No token usage reported! Using minimal fallback.")
                    fallback_input = prompt_tokens + 1000  # Just prompt + small buffer
                    fallback_output = 500  # Minimal output
                    actual_credits = await ps.finalize_credits(
                        reservation=reservation,
                        input_tokens=fallback_input,
                        output_tokens=fallback_output,
                        model_id=model_config.id,
                        project_id=request.project_id
                    )
                
                # Get updated balance
                updated_user = await db.user.find_unique(where={"id": user_id})
                
                # Send final billing event
                yield f'data: {json.dumps({"type": "billing_final", "data": {"credits_charged": actual_credits, "new_balance": round(float(updated_user.points), 2), "tokens_used": {"input": total_input_tokens, "output": total_output_tokens}}}, default=custom_serializer)}\n\n'
                
                # CHECKPOINT-BASED FILE SYNC (Industry Standard)
                # After generation completes, sync files from checkpoint to database
                # This is reliable because checkpoint has complete state
                if tracked_project_id and tracked_conversation_id and tracked_assistant_message_id:
                    try:
                        from src.database.checkpoint_reader import sync_files_from_checkpoint_to_db
                        logger.info(f"🔄 Starting checkpoint file sync for {tracked_project_id}")
                        
                        sync_result = await sync_files_from_checkpoint_to_db(
                            project_id=tracked_project_id,
                            conversation_id=tracked_conversation_id,
                            message_id=tracked_assistant_message_id,
                        )
                        
                        logger.info(f"✅ File sync complete: {sync_result['synced']} files synced, {sync_result['failed']} failed")
                        
                        # Send file sync event to frontend
                        yield f'data: {json.dumps({"type": "files_synced", "data": sync_result}, default=custom_serializer)}\n\n'
                        
                    except Exception as sync_err:
                        logger.error(f"⚠️ File sync error (non-fatal): {sync_err}")
                        yield f'data: {json.dumps({"type": "files_sync_error", "data": {"error": str(sync_err)}}, default=custom_serializer)}\n\n'
                
            except asyncio.CancelledError:
                # Client disconnected (user clicked Stop)
                logger.info(f"🛑 Client disconnected - user stopped generation")
                
                if ai_was_called and (total_input_tokens > 0 or total_output_tokens > 0):
                    # Charge for tokens actually used
                    try:
                        actual_credits = await ps.charge_partial(
                            reservation=reservation,
                            input_tokens=total_input_tokens,
                            output_tokens=total_output_tokens,
                            model_id=model_config.id,
                            reason="User stopped generation"
                        )
                        logger.info(f"💰 Charged {actual_credits:.4f} credits for partial generation")
                    except Exception as billing_err:
                        logger.error(f"❌ Billing error on cancel: {billing_err}")
                else:
                    # No tokens used - full refund
                    try:
                        refunded = await ps.refund_credits(reservation, "User stopped before AI generation")
                        logger.info(f"💸 Refunded {refunded:.4f} credits - user stopped early")
                    except Exception as billing_err:
                        logger.error(f"❌ Refund error on cancel: {billing_err}")
                
                # Re-raise to properly close the connection
                raise
                
            except Exception as e:
                logger.error(f"Error in generate: {e}")
                
                if ai_was_called and (total_input_tokens > 0 or total_output_tokens > 0):
                    # AI was called and used tokens - charge for what was used
                    try:
                        actual_credits = await ps.charge_partial(
                            reservation=reservation,
                            input_tokens=total_input_tokens,
                            output_tokens=total_output_tokens,
                            model_id=model_config.id,
                            reason=f"Partial: {str(e)[:50]}"
                        )
                        yield f'data: {json.dumps({"type": "billing_partial", "data": {"credits_charged": actual_credits, "reason": "Error after partial generation"}}, default=custom_serializer)}\n\n'
                    except Exception as billing_err:
                        logger.error(f"❌ Billing error: {billing_err}")
                else:
                    # AI was never called or returned 0 tokens - full refund
                    try:
                        refunded = await ps.refund_credits(reservation, f"Server error: {str(e)[:50]}")
                        yield f'data: {json.dumps({"type": "billing_refund", "data": {"credits_refunded": refunded, "reason": "Error before AI generation"}}, default=custom_serializer)}\n\n'
                    except Exception as billing_err:
                        logger.error(f"❌ Refund error: {billing_err}")
                
                yield f'data: {json.dumps({"type": "error", "data": {"error": str(e)}}, default=custom_serializer)}\n\n'
        
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
        )
    
    except InsufficientCreditsError as e:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_credits",
                "required": e.required,
                "available": e.available,
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/jobs")
async def create_job(
    http_request: Request,
    request: CreateJobRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Create a new generation job.
    
    Returns job_id immediately. The job runs in background.
    Use GET /api/jobs/{job_id}/stream to receive events.
    
    Benefits:
    - User can refresh/leave without losing progress
    - Automatic retry on failure
    - Reconnect to running job
    """
    user_id = current_user["user_id"]
    
    try:
        reference_images = _validate_reference_images(request.reference_images)
        job = await job_service.create_job(
            user_id=user_id,
            project_id=request.project_id,
            prompt=request.prompt,
            conversation_history=request.conversation_history,
            selected_components=request.selected_components,
            reference_images=reference_images,
        )
        
        # Start job execution in background
        # (In future, this will be triggered by Cloud Tasks)
        task = asyncio.create_task(job_service.execute_job(job["job_id"]))
        try:
            job_service.register_task(job["job_id"], task)
        except Exception:
            logger.warning(
                "Failed to register background task (non-fatal)",
                extra={"job_id": job["job_id"]},
                exc_info=True,
            )

        # Bind job_id for request-scoped log correlation.
        _bind_job_id_to_request_log_context(http_request, job["job_id"])
        
        return job
        
    except InsufficientCreditsError as e:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_credits",
                "required": e.required,
                "available": e.available,
            }
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Create job error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/jobs/{job_id}")
async def get_job(
    http_request: Request,
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get job status and details."""
    _bind_job_id_to_request_log_context(http_request, job_id)

    job = await job_service.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your job")
    
    return job


@router.get("/api/jobs/{job_id}/stream")
async def stream_job(
    http_request: Request,
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Stream job events via Server-Sent Events.
    
    If job is already completed, returns all stored events.
    If job is running, streams live events.
    
    Supports reconnection - just call this endpoint again.
    """
    user_id = current_user["user_id"]

    _bind_job_id_to_request_log_context(http_request, job_id)
    
    async def event_generator():
        try:
            async for event in job_service.stream_job_events(job_id, user_id):
                yield f'data: {json.dumps(event, default=custom_serializer)}\n\n'
        except Exception as e:
            logger.error(f"Stream error for job {job_id}: {e}")
            yield f'data: {json.dumps({"type": "error", "data": {"error": str(e)}})}\n\n'
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.post("/api/jobs/{job_id}/cancel")
async def cancel_job(
    http_request: Request,
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Cancel a running job."""
    _bind_job_id_to_request_log_context(http_request, job_id)

    try:
        result = await job_service.cancel_job(job_id, current_user["user_id"])
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
