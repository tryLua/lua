"""
Credits Service for Lua AI Web Builder

CREDITS-BASED BILLING (Token-Based):
- Credits calculated from actual AI token costs
- 1 credit = $0.35 worth of AI tokens (configurable)
- Credits displayed with 2 decimal places

Operations:
- Reserve credits before AI generation (estimated)
- Finalize credits after generation (actual cost)
- Refund credits on our-side failures
- Reset free tier credits
"""

from datetime import datetime, timezone
from typing import Optional, Tuple
from prisma import Prisma
from prisma.models import User

from src.config.pricing import (
    Plan, PLANS, get_plans,
    calculate_credits, should_reset_credits
)
from src.config.models import get_model_for_user
from src.database.redis import redis_client
from src.config.settings import Config


class InsufficientCreditsError(Exception):
    """Raised when user doesn't have enough credits."""
    def __init__(self, required: float, available: float):
        self.required = required
        self.available = available
        super().__init__(f"Insufficient credits: need {required:.2f}, have {available:.2f}")



# Legacy alias
InsufficientPointsError = InsufficientCreditsError


class PointsService:
    """
    Service for managing user credits.
    
    Note: Still called "PointsService" for backwards compatibility.
    Credits are calculated based on actual AI token costs.
    1 credit = $0.35 worth of AI (configurable via DOLLARS_PER_CREDIT)
    
    Usage:
        async with PointsService(db) as ps:
            reservation = await ps.reserve_credits(user_id, estimated_input, estimated_output, model_id)
            try:
                # ... call AI ...
                await ps.finalize_credits(reservation, actual_input, actual_output, model_id)
            except OurFaultError:
                await ps.refund_credits(reservation, "Server error")
    """
    
    def __init__(self, db: Prisma):
        self.db = db

    @staticmethod
    def _update_many_count(result) -> int:
        """Normalize Prisma `update_many` results to an integer count.

        prisma-client-py has returned different shapes across versions:
        - an object with `.count`
        - a dict-like payload with `{"count": N}`
        - an int (already the count)
        """
        if result is None:
            return 0
        if isinstance(result, int):
            return result
        if isinstance(result, dict):
            try:
                return int(result.get("count", 0) or 0)
            except Exception:
                return 0
        return int(getattr(result, "count", 0) or 0)
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
    
    # =========================================================================
    # CORE OPERATIONS
    # =========================================================================
    
    async def check_credits(self, user_id: str, required_credits: float = 0.01) -> Tuple[bool, float]:
        """
        Check if user has enough credits.
        Also handles free tier reset if needed.
        
        Returns: (has_enough, current_balance)
        """
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            return False, 0.0
        
        # Check and reset free tier if needed
        await self._maybe_reset_free_credits(user)
        
        # Re-fetch after potential reset
        user = await self.db.user.find_unique(where={"id": user_id})
        
        return user.points >= required_credits, float(user.points)
    
    # Legacy alias
    async def check_points(self, user_id: str, required_points: float) -> Tuple[bool, float]:
        return await self.check_credits(user_id, required_points)
    
    async def reserve_credits(
        self,
        user_id: str,
        estimated_input_tokens: int = 50000,
        estimated_output_tokens: int = 10000,
        model_id: str = "gemini-2.5-flash",
        project_id: Optional[str] = None,
    ) -> dict:
        """
        Reserve credits before AI generation based on estimated token usage.
        
        Estimates credits based on expected token count and model costs.
        Actual credits will be calculated in finalize_credits.
        
        Returns a reservation dict to pass to finalize_credits or refund_credits.
        """
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        # Check and reset free tier if needed
        await self._maybe_reset_free_credits(user)
        user = await self.db.user.find_unique(where={"id": user_id})
        
        # Estimate credits based on token estimates
        estimated_credits = calculate_credits(model_id, estimated_input_tokens, estimated_output_tokens)
        # Safety buffer so "actual > reserved" is rare (prevents edge-case negative balances).
        estimated_credits = max(0.05, round(estimated_credits * 1.25, 2))
        
        # Atomically reserve credits (prevents negative balances under concurrency).
        # NOTE: Prisma's `update()` only supports unique filters, so we use `update_many`
        # with a conditional (points >= estimated_credits).
        updated = await self.db.user.update_many(
            where={"id": user_id, "points": {"gte": estimated_credits}},
            data={"points": {"decrement": estimated_credits}},
        )

        if self._update_many_count(updated) == 0:
            # Re-fetch to report accurate current balance.
            latest = await self.db.user.find_unique(where={"id": user_id})
            raise InsufficientCreditsError(estimated_credits, float(latest.points) if latest else 0.0)

        # Re-fetch to get the new balance (for transaction record + UI).
        user = await self.db.user.find_unique(where={"id": user_id})
        new_balance = round(float(user.points) if user else 0.0, 2)
        
        # Create transaction record (marked as pending)
        transaction = await self.db.pointtransaction.create(
            data={
                "userId": user_id,
                "type": "USAGE",
                "amount": -estimated_credits,
                "balance": new_balance,
                "projectId": project_id,
                "description": "PENDING: AI generation reserved",
            }
        )
        
        # Invalidate cache
        await redis_client.delete(f"user:{user_id}:billing")
        await redis_client.delete(f"user:{user_id}:subscription")
        
        return {
            "transaction_id": transaction.id,
            "user_id": user_id,
            "credits": estimated_credits,
            "estimated_credits": estimated_credits,
            "balance_after": new_balance,
            "model_id": model_id,
            "project_id": project_id,
            "reserved_at": datetime.now(timezone.utc),
        }

    async def reserve_additional_credits(
        self,
        *,
        user_id: str,
        transaction_id: str,
        additional_credits: float,
        reason: str = "PENDING: AI generation reserved (top-up)",
    ) -> dict:
        """Atomically reserve additional credits for an in-progress job.

        This is used when the initial estimate was too small but the user still has
        more balance available. It prevents negative balances under concurrency.

        Returns: {"credits": additional_credits, "balance_after": new_balance}
        """
        additional_credits = max(0.01, round(float(additional_credits), 2))

        updated = await self.db.user.update_many(
            where={"id": user_id, "points": {"gte": additional_credits}},
            data={"points": {"decrement": additional_credits}},
        )

        if self._update_many_count(updated) == 0:
            latest = await self.db.user.find_unique(where={"id": user_id})
            raise InsufficientCreditsError(additional_credits, float(latest.points) if latest else 0.0)

        # Keep the original pending transaction in sync (amount becomes more negative).
        try:
            await self.db.pointtransaction.update(
                where={"id": transaction_id},
                data={
                    "amount": {"decrement": additional_credits},
                    "description": reason,
                },
            )
        except Exception:
            # Non-fatal: wallet correctness comes from user.points, not the log row.
            pass

        user = await self.db.user.find_unique(where={"id": user_id})
        new_balance = round(float(user.points) if user else 0.0, 2)

        # Invalidate cache
        await redis_client.delete(f"user:{user_id}:billing")
        await redis_client.delete(f"user:{user_id}:subscription")

        return {"credits": additional_credits, "balance_after": new_balance}
    
    # Legacy alias
    async def reserve_points(
        self,
        user_id: str,
        estimated_points: int,
        project_id: Optional[str] = None,
    ) -> dict:
        # For backwards compatibility, use default estimates
        return await self.reserve_credits(user_id, project_id=project_id)
    
    async def finalize_credits(
        self,
        reservation: dict,
        input_tokens: int,
        output_tokens: int,
        model_id: str,
        project_id: Optional[str] = None,
    ) -> float:
        """
        Finalize credits after AI generation completes.
        
        Calculates actual credits based on real token usage.
        If actual < reserved, refunds the difference.
        If actual > reserved (rare), charges the difference.
        
        Returns: actual credits charged
        """
        user_id = reservation["user_id"]
        reserved = reservation.get("credits", reservation.get("estimated_credits", 1.0))
        transaction_id = reservation["transaction_id"]
        
        # Calculate actual credits from real token usage
        actual_credits = calculate_credits(model_id, input_tokens, output_tokens)

        # Most of the time: refund the unused portion (reserved - actual)
        # Rarely: actual > reserved, attempt to charge the extra, but never allow negative balances.
        credits_charged = actual_credits
        extra_to_charge = max(0.0, actual_credits - reserved)

        if extra_to_charge > 0:
            updated = await self.db.user.update_many(
                where={"id": user_id, "points": {"gte": extra_to_charge}},
                data={"points": {"decrement": extra_to_charge}},
            )
            if self._update_many_count(updated) == 0:
                # Can't charge extra without going negative; cap charge to reserved amount.
                credits_charged = reserved
                extra_to_charge = 0.0

        refund = max(0.0, reserved - credits_charged)

        # Apply refund (if any) and update analytics counters.
        await self.db.user.update(
            where={"id": user_id},
            data={
                "points": {"increment": refund},
                "totalPointsUsed": {"increment": credits_charged},
                "totalTokensUsed": {"increment": input_tokens + output_tokens},
            },
        )

        # Fetch current balance for transaction log/UI.
        user = await self.db.user.find_unique(where={"id": user_id})
        new_balance = round(float(user.points) if user else 0.0, 2)

        # Update the transaction record
        description = (
            f"AI generation: {input_tokens:,} in + {output_tokens:,} out = {credits_charged:.2f} credits"
        )
        if credits_charged != actual_credits:
            description += " (capped: insufficient balance to charge extra)"

        await self.db.pointtransaction.update(
            where={"id": transaction_id},
            data={
                "amount": -credits_charged,
                "balance": new_balance,
                "inputTokens": input_tokens,
                "outputTokens": output_tokens,
                "modelUsed": model_id,
                "projectId": project_id or reservation.get("project_id"),
                "description": description,
            },
        )
        
        # Invalidate cache
        await redis_client.delete(f"user:{user_id}:billing")
        await redis_client.delete(f"user:{user_id}:subscription")
        
        return credits_charged
    
    # Legacy alias
    async def finalize_points(
        self,
        reservation: dict,
        input_tokens: int,
        output_tokens: int,
        model_id: str,
        project_id: Optional[str] = None,
    ) -> float:
        return await self.finalize_credits(reservation, input_tokens, output_tokens, model_id, project_id)
    
    async def refund_credits(
        self,
        reservation: dict,
        reason: str = "Operation failed on server side",
    ) -> float:
        """
        Refund reserved credits when operation fails on OUR side.
        
        Only call this when:
        - AI API was never called
        - AI API returned 0 tokens
        - Server error before/during AI call
        
        Do NOT call this when:
        - AI returned tokens (even partial) - charge actual credits
        - User cancelled after AI started - charge actual credits
        
        Returns: credits refunded
        """
        user_id = reservation["user_id"]
        reserved = reservation.get("credits", reservation.get("estimated_credits", 1.0))
        transaction_id = reservation["transaction_id"]
        
        # Get current user
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        # Refund credits
        new_balance = round(user.points + reserved, 2)
        
        await self.db.user.update(
            where={"id": user_id},
            data={"points": new_balance}
        )
        
        # Update transaction to show refund
        await self.db.pointtransaction.update(
            where={"id": transaction_id},
            data={
                "amount": 0,  # Net zero - reserved then refunded
                "balance": new_balance,
                "description": f"REFUNDED: {reason}",
            }
        )
        
        # Create a separate refund transaction for clarity
        await self.db.pointtransaction.create(
            data={
                "userId": user_id,
                "type": "REFUND",
                "amount": reserved,
                "balance": new_balance,
                "description": reason,
            }
        )
        
        # Invalidate cache
        await redis_client.delete(f"user:{user_id}:billing")
        await redis_client.delete(f"user:{user_id}:subscription")
        
        return reserved
    
    # Legacy alias
    async def refund_points(
        self,
        reservation: dict,
        reason: str = "Operation failed on server side",
    ) -> float:
        return await self.refund_credits(reservation, reason)
    
    async def charge_partial(
        self,
        reservation: dict,
        input_tokens: int,
        output_tokens: int,
        model_id: str,
        reason: str = "Partial generation",
    ) -> float:
        """
        Charge for partial usage (e.g., user cancelled, network error after partial response).
        
        Calculates actual credits from tokens received, minimum 0.01.
        """
        # If we got any tokens, charge based on actual usage
        return await self.finalize_credits(reservation, input_tokens, output_tokens, model_id)
    
    # =========================================================================
    # FREE TIER RESET
    # =========================================================================
    
    async def _maybe_reset_free_credits(self, user: User) -> bool:
        """
        Check if free tier credits should be reset and do it if needed.
        
        Returns: True if credits were reset
        """
        if user.plan != "FREE":
            return False
        
        # Check if reset is due
        if not should_reset_credits(Plan.FREE, user.freePointsResetAt):
            return False
        
        # Reset credits
        plans = get_plans()
        free_plan = plans[Plan.FREE]
        now = datetime.now(timezone.utc)
        
        await self.db.user.update(
            where={"id": user.id},
            data={
                "points": free_plan.credits,
                "freePointsResetAt": now,
            }
        )
        
        # Log the reset
        await self.db.pointtransaction.create(
            data={
                "userId": user.id,
                "type": "FREE_GRANT",
                "amount": free_plan.credits,
                "balance": free_plan.credits,
                "description": f"Free tier credits reset ({free_plan.reset_period.value})",
            }
        )
        
        return True
    
    # Legacy alias
    async def _maybe_reset_free_points(self, user: User) -> bool:
        return await self._maybe_reset_free_credits(user)
    
    # =========================================================================
    # UTILITY METHODS
    # =========================================================================
    
    async def get_user_credits(self, user_id: str) -> dict:
        """Get user's current credits and plan info."""
        # 1. Check Cache
        cache_key = f"user:{user_id}:billing"
        cached_info = await redis_client.get(cache_key)
        if cached_info:
            return cached_info

        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            return None
        
        # Maybe reset free credits
        await self._maybe_reset_free_credits(user)
        user = await self.db.user.find_unique(where={"id": user_id})
        
        plans = get_plans()
        plan_config = plans.get(Plan(user.plan), plans[Plan.FREE])
        model = get_model_for_user(user.plan)
        
        info = {
            "credits": max(0.0, round(float(user.points), 2)),
            "points": max(0.0, round(float(user.points), 2)),  # Legacy alias
            "plan": user.plan,
            "plan_name": plan_config.name,
            "plan_credits": plan_config.credits,
            "total_credits_used": round(float(user.totalPointsUsed or 0), 2),
            "total_points_used": round(float(user.totalPointsUsed or 0), 2),  # Legacy
            "total_tokens_used": user.totalTokensUsed or 0,
            "model_tier": model.tier,
            "reset_period": plan_config.reset_period.value if user.plan == "FREE" else None,
            "next_reset": user.freePointsResetAt if user.plan == "FREE" else None,
        }
        
        # 2. Set Cache (default TTL class; configurable)
        await redis_client.set(cache_key, info, ex=Config.REDIS_DEFAULT_TTL_SECONDS)
        
        return info
    
    # Legacy alias
    async def get_user_points(self, user_id: str) -> dict:
        return await self.get_user_credits(user_id)
    
    async def add_credits(
        self,
        user_id: str,
        credits: float,
        transaction_type: str,  # "SUBSCRIPTION", "TOP_UP", "ADMIN_ADJUSTMENT"
        payment_id: Optional[str] = None,
        description: Optional[str] = None,
    ) -> float:
        """
        Add credits to user account (from subscription, add-on, or admin).
        
        Returns: new balance
        """
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        new_balance = round(user.points + credits, 2)
        
        await self.db.user.update(
            where={"id": user_id},
            data={"points": new_balance}
        )
        
        await self.db.pointtransaction.create(
            data={
                "userId": user_id,
                "type": transaction_type,
                "amount": credits,
                "balance": new_balance,
                "paymentId": payment_id,
                "description": description or f"Added {credits:.2f} credits",
            }
        )
        
        # Invalidate cache
        await redis_client.delete(f"user:{user_id}:billing")
        await redis_client.delete(f"user:{user_id}:subscription")
        # Also invalidate auth cache in case plan changed (though add_credits doesn't change plan directly, 
        # it's often called alongside plan changes)
        await redis_client.delete(f"user:{user_id}:auth")
        await redis_client.delete(f"user:{user_id}:subscription")
        
        return new_balance
    
    # Legacy alias
    async def add_points(
        self,
        user_id: str,
        points: float,
        transaction_type: str,
        payment_id: Optional[str] = None,
        description: Optional[str] = None,
    ) -> float:
        return await self.add_credits(user_id, points, transaction_type, payment_id, description)
    
    async def get_transaction_history(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list:
        """Get user's credit transaction history."""
        transactions = await self.db.pointtransaction.find_many(
            where={"userId": user_id},
            order={"createdAt": "desc"},
            take=limit,
            skip=offset,
        )
        
        return [
            {
                "id": t.id,
                "type": t.type,
                "amount": round(float(t.amount), 2),
                "balance": round(float(t.balance), 2),
                "description": t.description,
                "inputTokens": t.inputTokens,
                "outputTokens": t.outputTokens,
                "modelUsed": t.modelUsed,
                "createdAt": t.createdAt.isoformat(),
            }
            for t in transactions
        ]


# =========================================================================
# HELPER FUNCTIONS (for use without service instance)
# =========================================================================

async def estimate_credits_for_prompt(
    prompt: str,
    model_id: str = "gemini-2.5-flash",
    context_tokens: int = 0
) -> float:
    """
    Estimate credits for a prompt.
    
    Rough estimate based on character count (4 chars ≈ 1 token).
    Returns minimum 0.01 credits.
    """
    estimated_input = len(prompt) // 4 + context_tokens
    estimated_output = min(estimated_input * 2, 50000)  # Assume output ~2x input, max 50k
    
    return calculate_credits(model_id, estimated_input, estimated_output)


# Legacy alias
async def estimate_points_for_prompt(prompt: str, context_tokens: int = 0) -> float:
    """Legacy alias"""
    return await estimate_credits_for_prompt(prompt, "gemini-2.5-pro", context_tokens)
