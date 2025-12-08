"""
FastAPI server for Lua AI Builder
Provides RESTful API endpoints for the AI agent
"""
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import json
import asyncio
import os
import logging
from src.config.settings import Config
from src.database.client import db, connect_db, disconnect_db
from src.functions.generate import generate_code
from src.functions.extraction import process_component_capture, process_global_scan
from src.services.points import PointsService, InsufficientCreditsError
from src.services.payments import PaymentsService
from src.config import get_model_for_user, calculate_credits, Plan
from src.middleware import (
    get_current_user,
    get_optional_user,
    require_ownership,
    verify_project_ownership,
    verify_project_access,
    SecurityHeadersMiddleware,
)

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Lua AI Builder API", version="1.0.0")

# CORS middleware - use environment variable for allowed origins
ALLOWED_ORIGINS = os.environ.get(
    "CORS_ORIGINS", 
    "http://localhost:5173,http://localhost:3000"
).split(",")

# Security headers middleware (add first)
app.add_middleware(SecurityHeadersMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

@app.on_event("startup")
async def startup():
    await connect_db()

@app.on_event("shutdown")
async def shutdown():
    await disconnect_db()

# Input validation constants
MAX_PROMPT_LENGTH = 50000  # 50k characters max
MAX_PROJECT_NAME_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=MAX_PROMPT_LENGTH)
    conversation_history: Optional[List[Dict[str, Any]]] = None
    project_id: Optional[str] = Field(None, max_length=50)
    user_id: Optional[str] = Field(None, max_length=50)

class GenerateResponse(BaseModel):
    status: str
    message: str

class CreateProjectRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=MAX_PROJECT_NAME_LENGTH)
    description: Optional[str] = Field(None, max_length=MAX_DESCRIPTION_LENGTH)

class UpdateProjectVisibilityRequest(BaseModel):
    visibility: str = Field(..., pattern="^(PRIVATE|PUBLIC)$")

@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "service": "Lua AI Builder API"}

@app.get("/health")
async def health():
    """Detailed health check"""
    try:
        Config.validate()
        return {
            "status": "healthy",
            "model": Config.MODEL_NAME,
            "sandbox_configured": bool(Config.E2B_API_KEY),
            "database_connected": db.is_connected()
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

def custom_serializer(obj):
    """JSON serializer for objects not serializable by default json code"""
    # Handle LangChain/Pydantic models
    if hasattr(obj, 'model_dump'):
        return obj.model_dump()
    if hasattr(obj, 'dict') and callable(obj.dict):
        return obj.dict()
    # Handle LangGraph Overwrite objects
    if type(obj).__name__ == 'Overwrite' and hasattr(obj, 'value'):
        return obj.value
    # Handle other objects with to_dict
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    # Fallback to string
    return str(obj)

from src.functions.projects import get_user_projects, create_project

@app.get("/api/projects")
async def list_projects(
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List projects for a user (requires authentication)"""
    # Users can only list their own projects
    if user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Can only list your own projects")
    return await get_user_projects(user_id)

@app.post("/api/projects")
async def create_new_project(
    request: CreateProjectRequest,
    current_user: dict = Depends(get_current_user)
):
    """Create a new project (requires authentication)"""
    # Users can only create projects for themselves
    if request.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Can only create projects for yourself")
    project = await create_project(request.user_id, request.name, request.description)
    if not project:
        raise HTTPException(status_code=500, detail="Failed to create project")
    return project

from src.functions.projects import get_project_files

@app.get("/api/projects/{project_id}/files")
async def get_files(
    project_id: str,
    project: dict = Depends(verify_project_ownership)
):
    """Get all files for a project (requires ownership)"""
    return await get_project_files(project_id)

from src.functions.projects import start_project_preview

@app.post("/api/projects/{project_id}/preview")
async def preview_project(
    project_id: str,
    project: dict = Depends(verify_project_ownership)
):
    """Start a preview sandbox for the project (requires ownership)"""
    url = await start_project_preview(project_id)
    if not url:
        raise HTTPException(status_code=500, detail="Failed to start preview")
    return {"url": url}

from src.functions.projects import get_project_messages

@app.get("/api/projects/{project_id}/messages")
async def get_messages(
    project_id: str,
    limit: int = 50,
    offset: int = 0,
    project: dict = Depends(verify_project_ownership)
):
    """Get paginated conversation history for a project (requires ownership)"""
    return await get_project_messages(project_id, limit=limit, offset=offset)


@app.get("/api/projects/public")
async def list_public_projects(
    limit: int = 20,
    offset: int = 0
):
    """
    List all public projects (for community dashboard).
    No authentication required.
    Returns projects visible to everyone (FREE user projects).
    """
    # Validate query params
    if limit < 1 or limit > 100:
        limit = 20
    if offset < 0:
        offset = 0
    
    try:
        # Run find_many and count in parallel for efficiency
        projects_task = db.project.find_many(
            where={
                'visibility': 'PUBLIC',
                'isPaid': False
            },
            include={'user': True},
            order={'createdAt': 'desc'},
            take=limit,
            skip=offset
        )
        count_task = db.project.count(
            where={
                'visibility': 'PUBLIC',
                'isPaid': False
            }
        )
        
        projects, total = await asyncio.gather(projects_task, count_task)
        
        # Return project info without revealing owner email
        result = []
        for p in projects:
            result.append({
                'id': p.id,
                'name': p.name,
                'description': p.description,
                'creatorName': p.user.name or p.user.email.split('@')[0],
                'createdAt': p.createdAt,
                'visibility': p.visibility
            })
        
        return {'projects': result, 'total': total}
    except Exception as e:
        logger.error(f"Error listing public projects: {e}")
        raise HTTPException(status_code=500, detail="Failed to list public projects")


@app.put("/api/projects/{project_id}/visibility")
async def update_project_visibility(
    project_id: str,
    request: UpdateProjectVisibilityRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Update project visibility (PRIVATE/PUBLIC).
    Only owner can change visibility.
    
    Rules:
    - FREE users: Can only create PUBLIC projects (read-only for others)
    - PRO users: Can create PRIVATE projects (owner-only)
    """
    project = await db.project.find_unique(
        where={'id': project_id},
        include={'user': True}
    )
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Only owner can change visibility
    if project.userId != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Only owner can change project visibility")
    
    # Validate request
    if request.visibility not in ['PRIVATE', 'PUBLIC']:
        raise HTTPException(status_code=400, detail="Visibility must be PRIVATE or PUBLIC")
    
    # Business rule: FREE users can only have PUBLIC projects
    if project.user.plan == Plan.FREE and request.visibility == "PRIVATE":
        raise HTTPException(
            status_code=400,
            detail="FREE users can only create PUBLIC projects. Upgrade to PRO to make private projects."
        )
    
    try:
        updated = await db.project.update(
            where={'id': project_id},
            data={'visibility': request.visibility}
        )
        
        logger.info(f"✅ Project {project_id} visibility changed to {request.visibility}")
        return updated.model_dump()
    except Exception as e:
        logger.error(f"Error updating project visibility: {e}")
        raise HTTPException(status_code=500, detail="Failed to update project visibility")


# =========================================================================
# USER & BILLING ENDPOINTS (Protected)
# =========================================================================

@app.get("/api/user/{user_id}/billing")
async def get_user_billing(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_ownership("user_id"))
):
    """
    Get user's billing information including credits, plan, and usage.
    Requires authentication and ownership verification.
    """
    try:
        ps = PointsService(db)
        info = await ps.get_user_credits(user_id)
        
        if not info:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Add plan details (use fresh config from env)
        from src.config.pricing import get_plans
        plans = get_plans()
        plan_enum = Plan.PRO if info["plan"] == "PRO" else Plan.FREE
        plan_config = plans[plan_enum]
        
        return {
            **info,
            "plan_price": plan_config.price_cents / 100,
            "plan_credits": plan_config.credits,
            "can_buy_addon": info["plan"] == "PRO",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting billing info: {e}")
        raise HTTPException(status_code=500, detail="Failed to get billing info")


@app.get("/api/user/{user_id}/transactions")
async def get_user_transactions(
    user_id: str,
    limit: int = 20,
    offset: int = 0,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_ownership("user_id"))
):
    """
    Get user's point transaction history.
    Requires authentication and ownership verification.
    """
    # Validate query params
    if limit < 1 or limit > 100:
        limit = 20
    if offset < 0:
        offset = 0
        
    try:
        ps = PointsService(db)
        transactions = await ps.get_transaction_history(user_id, limit, offset)
        return {"transactions": transactions}
    except Exception as e:
        logger.error(f"Error getting transactions: {e}")
        raise HTTPException(status_code=500, detail="Failed to get transactions")


# =========================================================================
# PAYMENT ENDPOINTS (Dodo Payments) - Protected
# =========================================================================

class CheckoutRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    success_url: Optional[str] = Field(None, max_length=500)
    cancel_url: Optional[str] = Field(None, max_length=500)

class TopupCheckoutRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    addon_id: str = Field(default="addon", max_length=50)
    success_url: Optional[str] = Field(None, max_length=500)
    cancel_url: Optional[str] = Field(None, max_length=500)


@app.post("/api/payments/checkout/pro")
async def create_pro_checkout(
    request: CheckoutRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Create a checkout session for Pro subscription upgrade.
    Returns checkout URL to redirect user to Dodo payment page.
    Requires authentication.
    """
    # Verify user is creating checkout for themselves
    if request.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Can only create checkout for yourself")
    
    try:
        payments = PaymentsService(db)
        result = await payments.create_pro_checkout(
            user_id=request.user_id,
            success_url=request.success_url,
            cancel_url=request.cancel_url
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Checkout error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create checkout")


@app.post("/api/payments/checkout/addon")
async def create_addon_checkout(
    request: TopupCheckoutRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Create a checkout session for credits add-on (Pro users only).
    Returns checkout URL for one-time payment.
    Requires authentication.
    """
    # Verify user is creating checkout for themselves
    if request.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Can only create checkout for yourself")
    
    try:
        payments = PaymentsService(db)
        result = await payments.create_topup_checkout(
            user_id=request.user_id,
            topup_id=request.addon_id,
            success_url=request.success_url,
            cancel_url=request.cancel_url
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Add-on checkout error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create checkout")


@app.get("/api/payments/addons")
async def list_addon_packages():
    """
    List available add-on packages (configurable via env).
    Only Pro users can purchase add-ons.
    """
    from src.config.pricing import get_topups
    topups = get_topups()
    
    return {
        "addons": [
            {
                "id": addon_id,
                "name": config.name,
                "credits": config.credits,
                "price": config.price_cents / 100,
                "currency": "USD"
            }
            for addon_id, config in topups.items()
        ]
    }


@app.get("/api/user/{user_id}/subscription")
async def get_subscription_status(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_ownership("user_id"))
):
    """
    Get user's current subscription status.
    Requires authentication and ownership verification.
    """
    try:
        payments = PaymentsService(db)
        return await payments.get_subscription_status(user_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Subscription status error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get subscription status")


@app.post("/api/user/{user_id}/subscription/cancel")
async def cancel_subscription(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_ownership("user_id"))
):
    """
    Cancel user's Pro subscription.
    User keeps Pro access until end of billing period.
    Requires authentication and ownership verification.
    """
    try:
        payments = PaymentsService(db)
        return await payments.cancel_subscription(user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Subscription cancel error: {e}")
        raise HTTPException(status_code=500, detail="Failed to cancel subscription")


@app.post("/api/webhooks/dodo")
async def dodo_webhook(request: Request):
    """
    Webhook endpoint for Dodo Payments events.
    
    Handles:
    - payment.succeeded (top-ups)
    - subscription.active (Pro upgrades)
    - subscription.cancelled (downgrades)
    - subscription.renewed (monthly renewals)
    """
    try:
        # Get raw body for signature verification
        body = await request.body()
        headers = dict(request.headers)
        
        payments = PaymentsService(db)
        result = await payments.handle_webhook(body, headers)
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =========================================================================
# GENERATE ENDPOINT (with Points Integration) - Protected
# =========================================================================

@app.post("/api/generate")
async def generate(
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
            
            try:
                # Send initial event with reservation info
                yield f'data: {json.dumps({"type": "billing", "data": {"reserved_credits": reservation["credits"], "balance_after": round(balance - reservation["credits"], 2)}}, default=custom_serializer)}\n\n'
                
                async for event in generate_code(
                    prompt=request.prompt,
                    project_id=request.project_id,
                    user_id=user_id,
                    conversation_history=request.conversation_history,
                    model_id=model_config.id,
                ):
                    ai_was_called = True
                    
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
                    print(f"📤 Sending Event: {event['type']}")
                    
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
                        print(f"❌ Billing error: {billing_err}")
                else:
                    # AI was never called or returned 0 tokens - full refund
                    try:
                        refunded = await ps.refund_credits(reservation, f"Server error: {str(e)[:50]}")
                        yield f'data: {json.dumps({"type": "billing_refund", "data": {"credits_refunded": refunded, "reason": "Error before AI generation"}}, default=custom_serializer)}\n\n'
                    except Exception as billing_err:
                        print(f"❌ Refund error: {billing_err}")
                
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


# =========================================================================
# JOB QUEUE ENDPOINTS - Background Generation (NEW!)
# =========================================================================

from src.services.jobs import job_service

class CreateJobRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    project_id: str
    conversation_history: Optional[List[Dict[str, Any]]] = None


@app.post("/api/jobs")
async def create_job(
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
        job = await job_service.create_job(
            user_id=user_id,
            project_id=request.project_id,
            prompt=request.prompt,
            conversation_history=request.conversation_history
        )
        
        # Start job execution in background
        # (In future, this will be triggered by Cloud Tasks)
        asyncio.create_task(job_service.execute_job(job["job_id"]))
        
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


@app.get("/api/jobs/{job_id}")
async def get_job(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get job status and details."""
    job = await job_service.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your job")
    
    return job


@app.get("/api/jobs/{job_id}/stream")
async def stream_job(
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


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Cancel a running job."""
    try:
        result = await job_service.cancel_job(job_id, current_user["user_id"])
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/projects/{project_id}/active-job")
async def get_project_active_job(
    project_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get active job for a project (if any).
    
    Used by frontend to resume showing progress after page refresh.
    """
    # Verify ownership
    project = await db.project.find_unique(where={"id": project_id})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.userId != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your project")
    
    job = await job_service.get_project_active_job(project_id)
    
    if not job:
        return {"active_job": None}
    
    return {"active_job": job}


# --- Extension Endpoints ---

from src.functions.extraction import process_global_scan, process_component_capture

class ExtensionCaptureRequest(BaseModel):
    type: str  # "GLOBAL_SCAN" or "COMPONENT_CAPTURE"
    data: Dict[str, Any]
    user_id: str
    url: str

@app.post("/api/extension/capture")
async def capture_from_extension(request: ExtensionCaptureRequest):
    """
    Handle data captured from the Chrome Extension.
    """
    try:
        print(f"📥 Received Extension Capture: {request.type} from {request.url}")
        
        # 1. Ensure Website exists
        # from urllib.parse import urlparse
        # domain = urlparse(request.url).netloc
        
        # website = await db.website.find_unique(where={"domain": domain})
        # if not website:
        #     website = await db.website.create(data={
        #         "domain": domain,
        #         "name": request.data.get("meta", {}).get("title", domain)
        #     })
            
        # if request.type == "GLOBAL_SCAN":
        #     # Process Global Design System
        #     extracted_system = await process_global_scan(request.data)
            
        #     # Generate embedding from description
        #     from langchain_google_genai import GoogleGenerativeAIEmbeddings
        #     from src.config.settings import Config
        #     embeddings = GoogleGenerativeAIEmbeddings(
        #         model="models/text-embedding-004",
        #         google_api_key=Config.GEMINI_API_KEY
        #     )
            
        #     # Create semantic text for embedding
        #     semantic_text = f"{extracted_system['industry']} website with {extracted_system['mood']} vibe. {extracted_system['description']}"
        #     embedding_vector = embeddings.embed_query(semantic_text)
            
        #     # Save to DB (without embedding first)
        #     design_system = await db.designsystem.create(data={
        #         "websiteId": website.id,
        #         "tokens": json.dumps(extracted_system["tokens"]),
        #         "globalRules": json.dumps(extracted_system["global_rules"]),
        #         "industry": extracted_system["industry"],
        #         "mood": extracted_system["mood"],
        #         "description": extracted_system["description"],
        #     })
            
        #     # Update embedding using raw SQL
        #     if embedding_vector:
        #         await db.execute_raw(
        #             'UPDATE "design_systems" SET "embedding" = $1::vector WHERE "id" = $2',
        #             embedding_vector,
        #             design_system.id
        #         )
            
        #     return {"status": "success", "id": design_system.id, "type": "design_system"}
            
        # elif request.type == "COMPONENT_CAPTURE":
        #     # Process Component
        #     component_data = request.data.get("component", {})
        #     html = component_data.get("html", "")
        #     styles = component_data.get("structure", {}).get("styles", {})
            
        #     extracted_component = await process_component_capture(html, styles)
            
        #     # Generate embedding from description
        #     from langchain_google_genai import GoogleGenerativeAIEmbeddings
        #     from src.config.settings import Config
        #     embeddings = GoogleGenerativeAIEmbeddings(
        #         model="models/text-embedding-004",
        #         google_api_key=Config.GEMINI_API_KEY
        #     )
            
        #     # Create semantic text for embedding (combining category, layout, and description)
        #     semantic_text = f"{extracted_component.get('category', 'FEATURE')} component. {extracted_component.get('description', '')}"
        #     embedding_vector = embeddings.embed_query(semantic_text)
            
        #     # Save to DB with granular taxonomy
        #     component = await db.component.create(data={
        #         "userId": user_id,
        #         # Granular classification
        #         "category": extracted_component.get("category", "FEATURE"),
        #         "layout": extracted_component.get("layout", "CENTER"),
        #         "variantName": extracted_component.get("variant_name", "unknown_variant"),
        #         "visualDensity": extracted_component.get("visual_density", "MEDIUM"),
        #         
        #         # Feature Flags
        #         "hasImage": extracted_component.get("has_image", False),
        #         "hasVideo": extracted_component.get("has_video", False),
        #         "hasForm": extracted_component.get("has_form", False),
        #         "hasBackgroundPattern": extracted_component.get("has_background_pattern", False),
        #         
        #         # Artifacts
        #         "reactCode": extracted_component.get("react_code", "// Code generation failed"),
        #         "structureJson": json.dumps(component_data), # Save original DOM
        #         "propsDefinition": json.dumps(extracted_component.get("props_definition", [])),
        #         
        #         "description": extracted_component.get("description", "No description generated"),
        #     })
            
        #     # Update embedding using raw SQL if needed
        #     if embedding_vector:
        #         await db.execute_raw(
        #             'UPDATE "components" SET "embedding" = $1::vector WHERE "id" = $2',
        #             embedding_vector,
        #             component.id
        #         )

        #     return {"status": "success", "id": component.id, "type": "component"}
        
        # Temporary success return for testing
        print(f"✅ Bypassing processing for {request.type}")
        return {"status": "success", "message": "Capture received (processing bypassed)", "type": request.type.lower()}
            
        # else:
        #     raise HTTPException(status_code=400, detail="Invalid capture type")

    except Exception as e:
        print(f"❌ Error processing capture: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/user/library")
async def get_user_library(user_id: str):
    """
    Fetch all components captured by the user.
    """
    try:
        components = await db.component.find_many(
            where={"userId": user_id},
            order={"createdAt": "desc"}
        )
        return components
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def start_server(host: str = "0.0.0.0", port: int = 8000):
    """Start the FastAPI server"""
    import uvicorn
    print(f"🚀 Starting Lua AI Builder API server on {host}:{port}")
    print(f"📚 API Documentation: http://{host}:{port}/docs")
    # Use import string for reload support
    uvicorn.run("src.server:app", host=host, port=port, reload=True)

if __name__ == "__main__":
    start_server()
