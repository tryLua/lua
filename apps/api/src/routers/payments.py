from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel, Field
from typing import Optional
from src.middleware import get_current_user
from src.services.payments import PaymentsService
from src.database.client import db
from src.config.pricing import get_topups
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

class CheckoutRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    success_url: Optional[str] = Field(None, max_length=500)
    cancel_url: Optional[str] = Field(None, max_length=500)

class TopupCheckoutRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    addon_id: str = Field(default="addon", max_length=50)
    success_url: Optional[str] = Field(None, max_length=500)
    cancel_url: Optional[str] = Field(None, max_length=500)

@router.post("/api/payments/checkout/pro")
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


@router.post("/api/payments/checkout/addon")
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


@router.get("/api/payments/addons")
async def list_addon_packages():
    """
    List available add-on packages (configurable via env).
    Only Pro users can purchase add-ons.
    """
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

@router.post("/api/webhooks/dodo")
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
