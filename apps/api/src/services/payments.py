"""
Dodo Payments Service for Lua
Handles checkout sessions, subscriptions, and webhooks
"""
import os
import logging
from typing import Optional, Literal
from datetime import datetime, timezone

from dodopayments import AsyncDodoPayments
from prisma import Prisma, Json
from prisma.enums import Plan

from src.config.pricing import PLANS, TOP_UPS, PlanConfig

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
        
        # Get Pro plan config
        pro_plan = PLANS["PRO"]
        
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
            product_id=os.environ.get("DODO_PRO_PRODUCT_ID", "prod_pro_subscription"),
            quantity=1,
            payment_link=True,  # Request a payment link URL
            allowed_payment_method_types=["credit", "debit", "upi_collect", "upi_intent", "apple_pay", "google_pay", "paypal"],
            return_url=success_url or f"{base_url}/settings?payment=success",
            metadata={
                "user_id": user_id,
                "type": "pro_subscription",
                "plan": "PRO"
            }
        )
        
        logger.info(f"Created Pro subscription checkout for user {user_id}: {session.subscription_id}")
        
        return {
            "checkout_url": session.payment_link,  # The hosted checkout URL
            "subscription_id": session.subscription_id,
            "plan": "PRO",
            "price": pro_plan.price_cents / 100,
            "points": pro_plan.points
        }
    
    async def create_topup_checkout(
        self,
        user_id: str,
        topup_id: str = "standard",
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None
    ) -> dict:
        """
        Create a checkout session for points top-up (one-time payment)
        
        Args:
            user_id: The user's ID
            topup_id: ID of the top-up package (default: "standard")
            success_url: URL to redirect after successful payment
            cancel_url: URL to redirect if payment is cancelled
            
        Returns:
            dict with checkout_url and session_id
        """
        if not self.client:
            raise ValueError("Payment service not configured - missing API key")
        
        # Validate top-up package
        if topup_id not in TOP_UPS:
            raise ValueError(f"Invalid top-up package: {topup_id}")
        
        topup = TOP_UPS[topup_id]
        
        # Get user
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User not found: {user_id}")
        
        base_url = self._get_base_url()
        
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
                "product_id": os.environ.get("DODO_TOPUP_PRODUCT_ID", "prod_points_topup"),
                "quantity": 1
            }],
            payment_link=True,  # Request a payment link URL
            allowed_payment_method_types=["credit", "debit", "upi_collect", "upi_intent", "apple_pay", "google_pay", "paypal"],
            return_url=success_url or f"{base_url}/settings?topup=success",
            metadata={
                "user_id": user_id,
                "type": "points_topup",
                "topup_id": topup_id,
                "points": str(topup.points)
            }
        )
        
        logger.info(f"Created top-up checkout for user {user_id}: {payment.payment_id}")
        
        return {
            "checkout_url": payment.payment_link,  # The hosted checkout URL
            "payment_id": payment.payment_id,
            "topup_id": topup_id,
            "price": topup.price_cents / 100,
            "points": topup.points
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
        """Handle successful one-time payment (top-up)"""
        metadata = data.get("metadata", {})
        payment_type = metadata.get("type")
        user_id = metadata.get("user_id")
        
        if not user_id:
            logger.warning("Payment succeeded but no user_id in metadata")
            return {"status": "error", "message": "No user_id in metadata"}
        
        if payment_type == "points_topup":
            # Add points to user
            points = int(metadata.get("points", 0))
            topup_id = metadata.get("topup_id", "standard")
            payment_id = data.get("payment_id", "")
            
            if points > 0:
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
                        "productType": "top_up",
                        "pointsGranted": points,
                        "metadata": Json(metadata)
                    }
                )
                
                # Add points using PointsService (this handles user update + transaction)
                from .points import PointsService
                points_service = PointsService(self.db)
                await points_service.add_points(
                    user_id=user_id,
                    points=points,
                    transaction_type="TOP_UP",
                    description=f"Top-up: {topup_id}",
                    payment_id=payment_id
                )
                
                logger.info(f"Added {points} points to user {user_id} from top-up")
                return {
                    "status": "success",
                    "type": "topup",
                    "points_added": points,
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
        
        # Get Pro plan config
        pro_plan = PLANS["PRO"]
        payment_id = data.get("payment_id", subscription_id or "")
        
        # Check if already processed (prevent duplicate webhooks)
        existing_payment = await self.db.payment.find_unique(
            where={"dodoPaymentId": payment_id}
        )
        if existing_payment:
            logger.info(f"Subscription payment {payment_id} already processed, skipping")
            return {"status": "already_processed", "payment_id": payment_id}
        
        # Update user to Pro plan (without adding points here - PointsService will do that)
        user = await self.db.user.update(
            where={"id": user_id},
            data={
                "plan": Plan.PRO,
                "subscriptionId": subscription_id,
                "freePointsResetAt": datetime.now(timezone.utc)  # Reset tracking
            }
        )
        
        # Create payment record first (acts as a lock)
        await self.db.payment.create(
            data={
                "userId": user_id,
                "dodoPaymentId": payment_id,
                "amount": pro_plan.price_cents,
                "currency": "USD",
                "status": "succeeded",
                "productType": "pro_subscription",
                "pointsGranted": pro_plan.points,
                "metadata": Json({
                    "subscription_id": subscription_id,
                    "plan": "PRO"
                })
            }
        )
        
        # Add points using PointsService (this handles user update + transaction)
        from .points import PointsService
        points_service = PointsService(self.db)
        await points_service.add_points(
            user_id=user_id,
            points=pro_plan.points,
            transaction_type="SUBSCRIPTION",
            description="Pro subscription activated",
            payment_id=subscription_id
        )
        
        logger.info(f"User {user_id} upgraded to Pro plan with subscription {subscription_id}")
        return {
            "status": "success",
            "type": "subscription_active",
            "plan": "PRO",
            "points_added": pro_plan.points,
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
        await self.db.user.update(
            where={"id": user.id},
            data={
                "plan": Plan.FREE,
                "subscriptionId": None
            }
        )
        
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
        
        # Get Pro plan config
        pro_plan = PLANS["PRO"]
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
                "pointsGranted": pro_plan.points,
                "metadata": Json({
                    "subscription_id": subscription_id,
                    "plan": "PRO",
                    "renewal": True
                })
            }
        )
        
        # Reset points for new billing period using PointsService
        # First set to 0, then add monthly allocation
        await self.db.user.update(
            where={"id": user.id},
            data={
                "points": 0,  # Reset to 0 first
                "freePointsResetAt": datetime.now(timezone.utc)
            }
        )
        
        # Add monthly points using PointsService
        from .points import PointsService
        points_service = PointsService(self.db)
        await points_service.add_points(
            user_id=user.id,
            points=pro_plan.points,
            transaction_type="SUBSCRIPTION",
            description="Pro subscription renewed",
            payment_id=subscription_id
        )
        
        logger.info(f"User {user.id} subscription renewed - points reset to {pro_plan.points}")
        return {
            "status": "success",
            "type": "subscription_renewed",
            "points_reset": pro_plan.points,
            "user_id": user.id
        }
    
    async def get_subscription_status(self, user_id: str) -> dict:
        """Get user's current subscription status"""
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User not found: {user_id}")
        
        # Handle both enum and string plan types
        plan_value = user.plan.value if hasattr(user.plan, 'value') else str(user.plan)
        is_pro = plan_value == "PRO"
        
        return {
            "plan": plan_value,
            "subscription_id": user.subscriptionId,
            "is_active": is_pro and user.subscriptionId is not None,
            "points": user.points,
            "points_reset_at": user.freePointsResetAt.isoformat() if user.freePointsResetAt else None
        }
    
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
        return {
            "status": "cancellation_requested",
            "subscription_id": user.subscriptionId
        }
