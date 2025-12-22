"""
Dodo Payments Service for Lua
Handles checkout sessions, subscriptions, and webhooks

CREDITS-BASED BILLING (Token-Based):
- Credits calculated from actual AI token costs
- 1 credit = $0.35 worth of AI tokens (configurable)
- Credits use 2 decimal places (e.g., 1.45, 47.23)
- All values configurable via environment variables
"""
import os
import logging
from typing import Optional, Literal
from datetime import datetime, timezone

from dodopayments import AsyncDodoPayments
from prisma import Prisma, Json
from prisma.enums import Plan

from src.config.pricing import get_plans, get_topups
from src.config.settings import Config

logger = logging.getLogger(__name__)


class PaymentsService:
    """Service for handling Dodo Payments integration"""
    
    def __init__(self, db: Prisma):
        self.db = db
        
        # Get API keys from environment
        self.api_key = os.environ.get("DODO_API_KEY")
        self.webhook_secret = os.environ.get("DODO_WEBHOOK_SECRET")
        
        # Determine environment (test or live)
        env = os.environ.get("DODO_ENVIRONMENT", "test_mode")
        self.environment: Literal["test_mode", "live_mode"] = (
            "live_mode" if env == "live_mode" else "test_mode"
        )
        
        # Initialize Dodo client
        if self.api_key:
            self.client = AsyncDodoPayments(
                bearer_token=self.api_key,
                environment=self.environment
            )
        else:
            self.client = None
            logger.warning("DODO_API_KEY not set - payment features disabled")

    async def _invalidate_user_payment_caches(self, user_id: str) -> None:
        """Invalidate Redis keys that reflect plan/subscription/credits state."""
        try:
            from src.database.redis import redis_client

            await redis_client.delete(f"user:{user_id}:auth")
            await redis_client.delete(f"user:{user_id}:subscription")
            await redis_client.delete(f"user:{user_id}:billing")
        except Exception as e:
            # Never fail payments/webhooks due to cache issues.
            logger.warning("Failed to invalidate user payment caches for user %s: %s", user_id, e)
            return
    
    def _get_base_url(self) -> str:
        """Get the base URL for return URLs"""
        return os.environ.get("APP_URL", "http://localhost:5173")
    
    async def create_pro_checkout(
        self,
        user_id: str,
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None
    ) -> dict:
        """
        Create a checkout session for Pro subscription
        
        Args:
            user_id: The user's ID
            success_url: URL to redirect after successful payment
            cancel_url: URL to redirect if payment is cancelled
            
        Returns:
            dict with checkout_url and session_id
        """
        if not self.client:
            raise ValueError("Payment service not configured - missing API key")
        
        # Get user to check current plan
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User not found: {user_id}")
        
        if user.plan == Plan.PRO:
            raise ValueError("User is already on Pro plan")
        
        base_url = self._get_base_url()
        
        # Get Pro plan config from env-based pricing
        plans = get_plans()
        pro_plan = plans[Plan.PRO]
        
        # Get product ID from env
        product_id = os.environ.get("DODO_PRO_PRODUCT_ID", "prod_pro_subscription")
        
        # Create checkout session with Dodo
        # Using subscription product for recurring billing
        session = await self.client.subscriptions.create(
            billing={
                "city": "",
                "country": "US",  # Default, user can update
                "state": "",
                "street": "",
                "zipcode": ""
            },
            customer={
                "email": user.email,
                "name": user.name or user.email,
            },
            product_id=product_id,
            quantity=1,
            payment_link=True,  # Request a payment link URL
            allowed_payment_method_types=["credit", "debit", "upi_collect", "upi_intent", "apple_pay", "google_pay", "paypal"],
            return_url=success_url or f"{base_url}/settings?payment=success",
            metadata={
                "user_id": user_id,
                "type": "pro_subscription",
                "plan": "PRO",
                "credits": str(pro_plan.credits)
            }
        )
        
        logger.info(f"Created Pro subscription checkout for user {user_id}: {session.subscription_id}")
        
        return {
            "checkout_url": session.payment_link,  # The hosted checkout URL
            "subscription_id": session.subscription_id,
            "plan": "PRO",
            "price": pro_plan.price_cents / 100,
            "credits": pro_plan.credits,
            "points": pro_plan.credits  # Legacy alias
        }
    
    async def create_topup_checkout(
        self,
        user_id: str,
        topup_id: str = "addon",
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None
    ) -> dict:
        """
        Create a checkout session for credits add-on (one-time payment)
        
        Args:
            user_id: The user's ID
            topup_id: ID of the add-on package (default: "addon")
            success_url: URL to redirect after successful payment
            cancel_url: URL to redirect if payment is cancelled
            
        Returns:
            dict with checkout_url and session_id
        """
        if not self.client:
            raise ValueError("Payment service not configured - missing API key")
        
        # Get add-ons from env-based config
        topups = get_topups()
        
        # Validate add-on package
        if topup_id not in topups:
            raise ValueError(f"Invalid add-on package: {topup_id}. Available: {list(topups.keys())}")
        
        topup = topups[topup_id]
        
        # Get user
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User not found: {user_id}")
        
        # Only Pro users can buy add-ons
        plan_value = user.plan.value if hasattr(user.plan, 'value') else str(user.plan)
        if plan_value != "PRO":
            raise ValueError("Only Pro users can purchase credit add-ons")
        
        base_url = self._get_base_url()
        
        # Get product ID from env
        product_id = os.environ.get("DODO_ADDON_PRODUCT_ID", "prod_addon")
        
        # Create one-time payment session
        payment = await self.client.payments.create(
            billing={
                "city": "",
                "country": "US",
                "state": "",
                "street": "",
                "zipcode": ""
            },
            customer={
                "email": user.email,
                "name": user.name or user.email,
            },
            product_cart=[{
                "product_id": product_id,
                "quantity": 1
            }],
            payment_link=True,
            allowed_payment_method_types=["credit", "debit", "upi_collect", "upi_intent", "apple_pay", "google_pay", "paypal"],
            return_url=success_url or f"{base_url}/settings?addon=success",
            metadata={
                "user_id": user_id,
                "type": "credits_addon",
                "addon_id": topup_id,
                "credits": str(topup.credits)
            }
        )
        
        logger.info(f"Created add-on checkout for user {user_id}: {payment.payment_id}")
        
        return {
            "checkout_url": payment.payment_link,
            "payment_id": payment.payment_id,
            "addon_id": topup_id,
            "price": topup.price_cents / 100,
            "credits": topup.credits,
            "points": topup.credits  # Legacy alias
        }
    
    async def handle_webhook(self, payload: bytes, headers: dict) -> dict:
        """
        Handle incoming webhook from Dodo Payments
        
        Args:
            payload: Raw request body
            headers: Request headers dict
            
        Returns:
            dict with processing result
        """
        if not self.client:
            raise ValueError("Payment service not configured")
        
        if not self.webhook_secret:
            raise ValueError("Webhook secret not configured")
        
        try:
            # Verify and parse webhook using Dodo SDK
            event = self.client.webhooks.unwrap(
                payload.decode(),
                headers={
                    "webhook-id": headers.get("webhook-id", ""),
                    "webhook-signature": headers.get("webhook-signature", ""),
                    "webhook-timestamp": headers.get("webhook-timestamp", "")
                },
                key=self.webhook_secret
            )
            
            # Event can be a Pydantic model or dict-like object
            # Try to access as attribute first, then as dict
            if hasattr(event, 'type'):
                event_type = event.type
                data = event.data if hasattr(event, 'data') else {}
            else:
                event_type = event.get("type", "")
                data = event.get("data", {})
            
            # Convert data to dict if it's a Pydantic model
            if hasattr(data, 'model_dump'):
                data = data.model_dump()
            elif hasattr(data, 'dict'):
                data = data.dict()
            
            logger.info(f"Processing webhook event: {event_type}")
            logger.info(f"Event data: {data}")
            
            # Route to appropriate handler
            if event_type == "payment.succeeded":
                return await self._handle_payment_success(data)
            elif event_type == "subscription.active":
                return await self._handle_subscription_active(data)
            elif event_type == "subscription.cancelled":
                return await self._handle_subscription_cancelled(data)
            elif event_type == "subscription.renewed":
                return await self._handle_subscription_renewed(data)
            else:
                logger.info(f"Unhandled webhook event type: {event_type}")
                return {"status": "ignored", "event_type": event_type}
                
        except Exception as e:
            logger.error(f"Webhook processing error: {e}")
            raise
    
    async def _handle_payment_success(self, data: dict) -> dict:
        """Handle successful one-time payment (add-on)"""
        metadata = data.get("metadata", {})
        payment_type = metadata.get("type")
        user_id = metadata.get("user_id")
        
        if not user_id:
            logger.warning("Payment succeeded but no user_id in metadata")
            return {"status": "error", "message": "No user_id in metadata"}
        
        # Handle credits add-on (supports old "points_topup", "credits_topup", and new "credits_addon")
        if payment_type in ("points_topup", "credits_topup", "credits_addon"):
            # Get credits from metadata (try "credits" first, fall back to "points")
            credits = float(metadata.get("credits", metadata.get("points", 0)))
            payment_id = data.get("payment_id", "")
            
            if credits > 0:
                # Check if payment already processed (prevent duplicate webhooks)
                existing_payment = await self.db.payment.find_unique(
                    where={"dodoPaymentId": payment_id}
                )
                if existing_payment:
                    logger.info(f"Payment {payment_id} already processed, skipping")
                    return {"status": "already_processed", "payment_id": payment_id}
                
                # Create payment record first (acts as a lock)
                await self.db.payment.create(
                    data={
                        "userId": user_id,
                        "dodoPaymentId": payment_id,
                        "amount": data.get("total_amount", 0),
                        "currency": data.get("currency", "USD"),
                        "status": "succeeded",
                        "productType": "addon",
                        "creditsGranted": credits,
                        "metadata": Json(metadata)
                    }
                )
                
                # Add credits using PointsService
                from .points import PointsService
                points_service = PointsService(self.db)
                await points_service.add_credits(
                    user_id=user_id,
                    credits=credits,
                    transaction_type="TOP_UP",
                    description=f"Add-on: {credits:.2f} credits",
                    payment_id=payment_id
                )
                
                logger.info(f"Added {credits:.2f} credits to user {user_id} from add-on")
                return {
                    "status": "success",
                    "type": "addon",
                    "credits_added": credits,
                    "user_id": user_id
                }
        
        elif payment_type == "pro_subscription":
            # Handle Pro subscription payment
            subscription_id = data.get("subscription_id") or metadata.get("subscription_id")
            
            if not subscription_id:
                logger.warning("Pro subscription payment but no subscription_id")
                return {"status": "error", "message": "No subscription_id"}
            
            # Check if this subscription has already been processed
            # Use subscription_id as the unique key since it's stable across all webhook events
            existing_payment = await self.db.payment.find_first(
                where={
                    "metadata": {
                        "path": ["subscription_id"],
                        "equals": subscription_id
                    }
                }
            )
            if existing_payment:
                logger.info(f"Subscription {subscription_id} already processed, skipping duplicate webhook")
                return {"status": "already_processed", "subscription_id": subscription_id}
            
            # Get Pro plan config from env
            plans = get_plans()
            pro_plan = plans[Plan.PRO]
            
            # Update user to Pro plan with subscription ID
            await self.db.user.update(
                where={"id": user_id},
                data={
                    "plan": Plan.PRO,
                    "subscriptionId": subscription_id,
                    "freePointsResetAt": datetime.now(timezone.utc)
                }
            )
            
            # Create payment record
            await self.db.payment.create(
                data={
                    "userId": user_id,
                    "dodoPaymentId": subscription_id,  # Use subscription_id as the unique key
                    "amount": pro_plan.price_cents,
                    "currency": "USD",
                    "status": "succeeded",
                    "productType": "pro_subscription",
                    "creditsGranted": pro_plan.credits,
                    "metadata": Json({
                        "subscription_id": subscription_id,
                        "plan": "PRO"
                    })
                }
            )
            
            # Add credits using PointsService
            from .points import PointsService
            points_service = PointsService(self.db)
            await points_service.add_credits(
                user_id=user_id,
                credits=pro_plan.credits,
                transaction_type="SUBSCRIPTION",
                description="Pro subscription activated",
                payment_id=subscription_id  # Use subscription_id for consistency
            )

            # Invalidate caches so user gets Pro features immediately
            await self._invalidate_user_payment_caches(user_id)
            
            logger.info(f"User {user_id} upgraded to Pro with subscription {subscription_id}")
            return {
                "status": "success",
                "type": "pro_subscription",
                "plan": "PRO",
                "credits_added": pro_plan.credits,
                "user_id": user_id
            }
        
        return {"status": "ignored", "type": payment_type}
    
    async def _handle_subscription_active(self, data: dict) -> dict:
        """Handle new subscription activation"""
        metadata = data.get("metadata", {})
        user_id = metadata.get("user_id")
        subscription_id = data.get("subscription_id")
        
        if not user_id:
            logger.warning("Subscription active but no user_id in metadata")
            return {"status": "error", "message": "No user_id in metadata"}
        
        if not subscription_id:
            logger.warning("Subscription active but no subscription_id")
            return {"status": "error", "message": "No subscription_id"}
        
        # Get Pro plan config from env
        plans = get_plans()
        pro_plan = plans[Plan.PRO]
        
        # Check if this subscription has already been processed
        # Use subscription_id as the unique key since it's stable across all webhook events
        existing_payment = await self.db.payment.find_first(
            where={
                "metadata": {
                    "path": ["subscription_id"],
                    "equals": subscription_id
                }
            }
        )
        if existing_payment:
            logger.info(f"Subscription {subscription_id} already processed, skipping duplicate webhook")
            return {"status": "already_processed", "subscription_id": subscription_id}
        
        # Update user to Pro plan
        await self.db.user.update(
            where={"id": user_id},
            data={
                "plan": Plan.PRO,
                "subscriptionId": subscription_id,
                "freePointsResetAt": datetime.now(timezone.utc)
            }
        )
        
        # Create payment record first (acts as a lock)
        await self.db.payment.create(
            data={
                "userId": user_id,
                "dodoPaymentId": subscription_id,  # Use subscription_id as the unique key
                "amount": pro_plan.price_cents,
                "currency": "USD",
                "status": "succeeded",
                "productType": "pro_subscription",
                "creditsGranted": pro_plan.credits,
                "metadata": Json({
                    "subscription_id": subscription_id,
                    "plan": "PRO"
                })
            }
        )
        
        # Add credits using PointsService
        from .points import PointsService
        points_service = PointsService(self.db)
        await points_service.add_credits(
            user_id=user_id,
            credits=pro_plan.credits,
            transaction_type="SUBSCRIPTION",
            description="Pro subscription activated",
            payment_id=subscription_id
        )

        # Invalidate caches so user gets Pro features immediately
        await self._invalidate_user_payment_caches(user_id)
        
        logger.info(f"User {user_id} upgraded to Pro plan with subscription {subscription_id}")
        return {
            "status": "success",
            "type": "subscription_active",
            "plan": "PRO",
            "credits_added": pro_plan.credits,
            "user_id": user_id
        }
    
    async def _handle_subscription_cancelled(self, data: dict) -> dict:
        """Handle subscription cancellation"""
        subscription_id = data.get("subscription_id")
        
        if not subscription_id:
            return {"status": "error", "message": "No subscription_id"}
        
        # Find user by subscription ID
        user = await self.db.user.find_first(
            where={"subscriptionId": subscription_id}
        )
        
        if not user:
            logger.warning(f"No user found for subscription {subscription_id}")
            return {"status": "error", "message": "User not found"}
        
        # Downgrade to Free plan
        # Keep existing points, just change plan
        # Set freePointsResetAt so free tier reset works properly
        await self.db.user.update(
            where={"id": user.id},
            data={
                "plan": Plan.FREE,
                "subscriptionId": None,
                "freePointsResetAt": datetime.now(timezone.utc)
            }
        )

        # Invalidate caches so user loses Pro features immediately
        await self._invalidate_user_payment_caches(user.id)
        
        logger.info(f"User {user.id} downgraded to Free plan (subscription cancelled)")
        return {
            "status": "success",
            "type": "subscription_cancelled",
            "user_id": user.id
        }
    
    async def _handle_subscription_renewed(self, data: dict) -> dict:
        """Handle subscription renewal (monthly billing)"""
        subscription_id = data.get("subscription_id")
        
        if not subscription_id:
            return {"status": "error", "message": "No subscription_id"}
        
        # Find user by subscription ID
        user = await self.db.user.find_first(
            where={"subscriptionId": subscription_id}
        )
        
        if not user:
            logger.warning(f"No user found for subscription {subscription_id}")
            return {"status": "error", "message": "User not found"}
        
        # Get Pro plan config from env
        plans = get_plans()
        pro_plan = plans[Plan.PRO]
        payment_id = data.get("payment_id", subscription_id)
        
        # Check if already processed (prevent duplicate webhooks)
        existing_payment = await self.db.payment.find_unique(
            where={"dodoPaymentId": payment_id}
        )
        if existing_payment:
            logger.info(f"Renewal payment {payment_id} already processed, skipping")
            return {"status": "already_processed", "payment_id": payment_id}
        
        # Create payment record first (acts as a lock)
        await self.db.payment.create(
            data={
                "userId": user.id,
                "dodoPaymentId": payment_id,
                "amount": pro_plan.price_cents,
                "currency": "USD",
                "status": "succeeded",
                "productType": "pro_subscription",
                "creditsGranted": pro_plan.credits,
                "metadata": Json({
                    "subscription_id": subscription_id,
                    "plan": "PRO",
                    "renewal": True
                })
            }
        )
        
        # Reset credits for new billing period - set directly to monthly allocation
        await self.db.user.update(
            where={"id": user.id},
            data={
                "points": pro_plan.credits,  # Reset to monthly allocation
                "freePointsResetAt": datetime.now(timezone.utc)
            }
        )
        
        # Create transaction record for the renewal
        await self.db.pointtransaction.create(
            data={
                "userId": user.id,
                "type": "SUBSCRIPTION",
                "amount": pro_plan.credits,
                "balance": pro_plan.credits,
                "paymentId": payment_id,
                "description": f"Pro subscription renewed - credits reset to {pro_plan.credits:.2f}",
            }
        )

        # Invalidate caches so credits/plan are immediately reflected
        await self._invalidate_user_payment_caches(user.id)
        
        logger.info(f"User {user.id} subscription renewed - credits reset to {pro_plan.credits:.2f}")
        return {
            "status": "success",
            "type": "subscription_renewed",
            "credits_reset": pro_plan.credits,
            "user_id": user.id
        }
    
    async def get_subscription_status(self, user_id: str) -> dict:
        """Get user's current subscription status"""
        try:
            from src.database.redis import redis_client
            cache_key = f"user:{user_id}:subscription"
            cached = await redis_client.get(cache_key)
            if cached is not None:
                return cached
        except Exception:
            cache_key = None

        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User not found: {user_id}")
        
        # Handle both enum and string plan types
        plan_value = user.plan.value if hasattr(user.plan, 'value') else str(user.plan)
        is_pro = plan_value == "PRO"
        
        result = {
            "plan": plan_value,
            "subscription_id": user.subscriptionId,
            "is_active": is_pro and user.subscriptionId is not None,
            "credits": round(float(user.points), 2),  # Float with 2 decimals
            "credits_reset_at": user.freePointsResetAt.isoformat() if user.freePointsResetAt else None,
            # Legacy aliases for backwards compatibility
            "points": round(float(user.points), 2),
            "points_reset_at": user.freePointsResetAt.isoformat() if user.freePointsResetAt else None
        }

        if cache_key:
            try:
                    await redis_client.set(cache_key, result, ex=Config.REDIS_SHORT_TTL_SECONDS)
            except Exception as e:
                logger.warning(
                    "Failed to set subscription status in cache for user %s: %s",
                    user_id,
                    e,
                )

        return result
    
    async def cancel_subscription(self, user_id: str) -> dict:
        """Cancel a user's subscription"""
        if not self.client:
            raise ValueError("Payment service not configured")
        
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User not found: {user_id}")
        
        if not user.subscriptionId:
            raise ValueError("User has no active subscription")
        
        # Cancel via Dodo API
        await self.client.subscriptions.update(
            subscription_id=user.subscriptionId,
            status="cancelled"
        )
        
        logger.info(f"Cancelled subscription {user.subscriptionId} for user {user_id}")
        
        # Note: Actual downgrade happens via webhook when Dodo confirms cancellation
        await self._invalidate_user_payment_caches(user_id)
        return {
            "status": "cancellation_requested",
            "subscription_id": user.subscriptionId
        }
