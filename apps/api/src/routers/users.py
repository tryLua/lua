from fastapi import APIRouter, HTTPException, Depends
from src.middleware import get_current_user, require_ownership
from src.services.points import PointsService
from src.services.payments import PaymentsService
from src.database.client import db
from src.config.pricing import get_plans, Plan
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/user", tags=["users"])

@router.get("/{user_id}/billing")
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


@router.get("/{user_id}/transactions")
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

@router.get("/{user_id}/subscription")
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


@router.post("/{user_id}/subscription/cancel")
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

@router.get("/{user_id}/library")
async def get_user_library(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(require_ownership("user_id"))
):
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
        logger.error(f"Error getting user library: {e}")
        raise HTTPException(status_code=500, detail=str(e))
