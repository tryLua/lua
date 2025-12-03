"""
Points Service for Lua AI Web Builder

Handles all point-related operations:
- Reserve points before AI generation
- Finalize points after generation (charge actual usage)
- Refund points on our-side failures
- Reset free tier points
"""

from datetime import datetime, timezone
from typing import Optional, Tuple
from prisma import Prisma
from prisma.models import User, PointTransaction

from src.config.pricing import (
    Plan, ResetPeriod, PLANS,
    calculate_points, should_reset_points
)
from src.config.models import get_model_for_user


class InsufficientPointsError(Exception):
    """Raised when user doesn't have enough points."""
    def __init__(self, required: int, available: int):
        self.required = required
        self.available = available
        super().__init__(f"Insufficient points: need {required}, have {available}")


class PointsService:
    """
    Service for managing user points.
    
    Usage:
        async with PointsService(db) as ps:
            reservation = await ps.reserve_points(user_id, estimated_points)
            try:
                # ... call AI ...
                await ps.finalize_points(reservation, actual_input, actual_output, model_id)
            except OurFaultError:
                await ps.refund_points(reservation, "Server error")
    """
    
    def __init__(self, db: Prisma):
        self.db = db
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
    
    # =========================================================================
    # CORE OPERATIONS
    # =========================================================================
    
    async def check_points(self, user_id: str, required_points: int) -> Tuple[bool, int]:
        """
        Check if user has enough points.
        Also handles free tier reset if needed.
        
        Returns: (has_enough, current_balance)
        """
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            return False, 0
        
        # Check and reset free tier if needed
        await self._maybe_reset_free_points(user)
        
        # Re-fetch after potential reset
        user = await self.db.user.find_unique(where={"id": user_id})
        
        return user.points >= required_points, user.points
    
    async def reserve_points(
        self,
        user_id: str,
        estimated_points: int,
        project_id: Optional[str] = None,
    ) -> dict:
        """
        Reserve points before AI generation.
        
        This creates a "pending" state - points are deducted but can be
        refunded if the operation fails on our side.
        
        Returns a reservation dict to pass to finalize_points or refund_points.
        """
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        # Check and reset free tier if needed
        await self._maybe_reset_free_points(user)
        user = await self.db.user.find_unique(where={"id": user_id})
        
        # Check sufficient points
        if user.points < estimated_points:
            raise InsufficientPointsError(estimated_points, user.points)
        
        # Deduct estimated points
        new_balance = user.points - estimated_points
        
        await self.db.user.update(
            where={"id": user_id},
            data={"points": new_balance}
        )
        
        # Create transaction record (marked as pending via description)
        transaction = await self.db.pointtransaction.create(
            data={
                "userId": user_id,
                "type": "USAGE",
                "amount": -estimated_points,
                "balance": new_balance,
                "projectId": project_id,
                "description": "PENDING: AI generation reserved",
            }
        )
        
        return {
            "transaction_id": transaction.id,
            "user_id": user_id,
            "estimated_points": estimated_points,
            "project_id": project_id,
            "reserved_at": datetime.now(timezone.utc),
        }
    
    async def finalize_points(
        self,
        reservation: dict,
        input_tokens: int,
        output_tokens: int,
        model_id: str,
        project_id: Optional[str] = None,
    ) -> int:
        """
        Finalize points after AI generation completes.
        
        Calculates actual points used and adjusts if different from estimate.
        
        Returns: actual points charged
        """
        user_id = reservation["user_id"]
        estimated = reservation["estimated_points"]
        transaction_id = reservation["transaction_id"]
        
        # Calculate actual points
        actual_points = calculate_points(input_tokens, output_tokens)
        
        # Get current user
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        # Calculate adjustment
        # If actual < estimated: refund the difference
        # If actual > estimated: charge the difference (rare, but possible)
        difference = estimated - actual_points
        new_balance = user.points + difference
        
        # Update user points and stats
        await self.db.user.update(
            where={"id": user_id},
            data={
                "points": new_balance,
                "totalPointsUsed": {"increment": actual_points},
                "totalTokensUsed": {"increment": input_tokens + output_tokens},
            }
        )
        
        # Update the transaction record
        await self.db.pointtransaction.update(
            where={"id": transaction_id},
            data={
                "amount": -actual_points,
                "balance": new_balance,
                "inputTokens": input_tokens,
                "outputTokens": output_tokens,
                "modelUsed": model_id,
                "projectId": project_id or reservation.get("project_id"),
                "description": f"AI generation: {input_tokens:,} input + {output_tokens:,} output tokens",
            }
        )
        
        return actual_points
    
    async def refund_points(
        self,
        reservation: dict,
        reason: str = "Operation failed on server side",
    ) -> int:
        """
        Refund reserved points when operation fails on OUR side.
        
        Only call this when:
        - AI API was never called
        - AI API returned 0 tokens
        - Server error before/during AI call
        
        Do NOT call this when:
        - AI returned tokens (even partial)
        - User cancelled (charge what was used)
        
        Returns: points refunded
        """
        user_id = reservation["user_id"]
        estimated = reservation["estimated_points"]
        transaction_id = reservation["transaction_id"]
        
        # Get current user
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        # Refund points
        new_balance = user.points + estimated
        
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
                "amount": estimated,
                "balance": new_balance,
                "description": reason,
            }
        )
        
        return estimated
    
    async def charge_partial(
        self,
        reservation: dict,
        input_tokens: int,
        output_tokens: int,
        model_id: str,
        reason: str = "Partial generation",
    ) -> int:
        """
        Charge for partial usage (e.g., user cancelled, network error after partial response).
        
        Use this when AI returned SOME tokens but didn't complete.
        """
        # This is essentially the same as finalize, just with a different description
        user_id = reservation["user_id"]
        estimated = reservation["estimated_points"]
        transaction_id = reservation["transaction_id"]
        
        actual_points = calculate_points(input_tokens, output_tokens)
        
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        difference = estimated - actual_points
        new_balance = user.points + difference
        
        await self.db.user.update(
            where={"id": user_id},
            data={
                "points": new_balance,
                "totalPointsUsed": {"increment": actual_points},
                "totalTokensUsed": {"increment": input_tokens + output_tokens},
            }
        )
        
        await self.db.pointtransaction.update(
            where={"id": transaction_id},
            data={
                "amount": -actual_points,
                "balance": new_balance,
                "inputTokens": input_tokens,
                "outputTokens": output_tokens,
                "modelUsed": model_id,
                "description": f"{reason}: {input_tokens:,} input + {output_tokens:,} output tokens",
            }
        )
        
        return actual_points
    
    # =========================================================================
    # FREE TIER RESET
    # =========================================================================
    
    async def _maybe_reset_free_points(self, user: User) -> bool:
        """
        Check if free tier points should be reset and do it if needed.
        
        Returns: True if points were reset
        """
        if user.plan != "FREE":
            return False
        
        # Check if reset is due
        if not should_reset_points(Plan.FREE, user.freePointsResetAt):
            return False
        
        # Reset points
        free_plan = PLANS[Plan.FREE]
        now = datetime.now(timezone.utc)
        
        await self.db.user.update(
            where={"id": user.id},
            data={
                "points": free_plan.points,
                "freePointsResetAt": now,
            }
        )
        
        # Log the reset
        await self.db.pointtransaction.create(
            data={
                "userId": user.id,
                "type": "FREE_GRANT",
                "amount": free_plan.points,
                "balance": free_plan.points,
                "description": f"Free tier points reset ({free_plan.reset_period.value})",
            }
        )
        
        return True
    
    # =========================================================================
    # UTILITY METHODS
    # =========================================================================
    
    async def get_user_points(self, user_id: str) -> dict:
        """Get user's current points and plan info."""
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            return None
        
        # Maybe reset free points
        await self._maybe_reset_free_points(user)
        user = await self.db.user.find_unique(where={"id": user_id})
        
        plan_config = PLANS.get(Plan(user.plan), PLANS[Plan.FREE])
        model = get_model_for_user(user.plan)
        
        return {
            "points": user.points,
            "plan": user.plan,
            "plan_name": plan_config.name,
            "total_points_used": user.totalPointsUsed,
            "total_tokens_used": user.totalTokensUsed,
            "model_tier": model.tier,
            "reset_period": plan_config.reset_period.value if user.plan == "FREE" else None,
            "next_reset": user.freePointsResetAt if user.plan == "FREE" else None,
        }
    
    async def add_points(
        self,
        user_id: str,
        points: int,
        transaction_type: str,  # "SUBSCRIPTION", "TOP_UP", "ADMIN_ADJUSTMENT"
        payment_id: Optional[str] = None,
        description: Optional[str] = None,
    ) -> int:
        """
        Add points to user account (from subscription, top-up, or admin).
        
        Returns: new balance
        """
        user = await self.db.user.find_unique(where={"id": user_id})
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        new_balance = user.points + points
        
        await self.db.user.update(
            where={"id": user_id},
            data={"points": new_balance}
        )
        
        await self.db.pointtransaction.create(
            data={
                "userId": user_id,
                "type": transaction_type,
                "amount": points,
                "balance": new_balance,
                "paymentId": payment_id,
                "description": description or f"Added {points} points",
            }
        )
        
        return new_balance
    
    async def get_transaction_history(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list:
        """Get user's point transaction history."""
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
                "amount": t.amount,
                "balance": t.balance,
                "description": t.description,
                "input_tokens": t.inputTokens,
                "output_tokens": t.outputTokens,
                "model": t.modelUsed,
                "created_at": t.createdAt.isoformat(),
            }
            for t in transactions
        ]


# =========================================================================
# HELPER FUNCTIONS (for use without service instance)
# =========================================================================

async def estimate_points_for_prompt(prompt: str, context_tokens: int = 0) -> int:
    """
    Estimate points for a prompt before generation.
    
    This is a rough estimate - actual may vary.
    """
    # Rough token estimation: 1 token ≈ 4 characters
    prompt_tokens = len(prompt) // 4
    input_tokens = prompt_tokens + context_tokens
    
    # Estimate output tokens (typically 2-4x input for code generation)
    estimated_output = input_tokens * 3
    
    # Add buffer for safety (20%)
    estimated_output = int(estimated_output * 1.2)
    
    return calculate_points(input_tokens, estimated_output)
