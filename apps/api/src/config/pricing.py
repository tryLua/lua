"""
Pricing Configuration for Lua AI Web Builder

This file defines all pricing tiers, point calculations, and reset policies.
Update this file to change pricing without touching business logic.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional
from datetime import timedelta


class Plan(str, Enum):
    FREE = "FREE"
    PRO = "PRO"


class ResetPeriod(str, Enum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"
    LIFETIME = "LIFETIME"  # One-time, never resets


@dataclass
class PlanConfig:
    """Configuration for a pricing plan."""
    name: str
    points: int
    price_cents: int  # Price in cents (4000 = $40)
    reset_period: ResetPeriod
    model_tier: str  # "free" or "pro" - determines which AI model
    features: list[str]


@dataclass
class TopUpConfig:
    """Configuration for point top-ups (Pro users only)."""
    name: str
    points: int
    price_cents: int


# =====================================================
# PRICING TIERS - Update these values to change pricing
# =====================================================

PLANS: dict[Plan, PlanConfig] = {
    Plan.FREE: PlanConfig(
        name="Free",
        points=100,
        price_cents=0,
        reset_period=ResetPeriod.MONTHLY,  # ← Change this for different reset periods
        model_tier="free",
        features=[
            "100 points/month",
            "Basic AI model (Gemini Flash-Lite)",
            "1 project",
            "Community support",
        ]
    ),
    Plan.PRO: PlanConfig(
        name="Pro",
        points=1000,
        price_cents=4000,  # $40/month
        reset_period=ResetPeriod.MONTHLY,
        model_tier="pro",
        features=[
            "1,000 points/month",
            "Premium AI model (Gemini 3 Pro)",
            "Unlimited projects",
            "Priority support",
            "Export to GitHub",
            "Custom domains",
            "Point top-ups available",
        ]
    ),
}

TOP_UPS: dict[str, TopUpConfig] = {
    "standard": TopUpConfig(
        name="400 Points",
        points=400,
        price_cents=1500,  # $15
    ),
    # Add more top-up options here if needed
    # "large": TopUpConfig(name="1000 Points", points=1000, price_cents=3500),
}


# =====================================================
# POINT CALCULATION - Core formula
# =====================================================
# 1 point = 10,000 input tokens OR 1,000 output tokens
# Output costs 10x more because AI output is 10-60x more expensive

TOKENS_PER_POINT_INPUT = 10_000   # 10K input tokens = 1 point
TOKENS_PER_POINT_OUTPUT = 1_000   # 1K output tokens = 1 point


def calculate_points(input_tokens: int, output_tokens: int) -> int:
    """
    Calculate points required for a generation.
    
    Formula:
    - Input: 1 point per 10,000 tokens (rounded up)
    - Output: 1 point per 1,000 tokens (rounded up)
    
    Example: 50K input + 20K output
    - Input points: ceil(50,000 / 10,000) = 5 points
    - Output points: ceil(20,000 / 1,000) = 20 points
    - Total: 25 points
    """
    import math
    
    input_points = math.ceil(input_tokens / TOKENS_PER_POINT_INPUT) if input_tokens > 0 else 0
    output_points = math.ceil(output_tokens / TOKENS_PER_POINT_OUTPUT) if output_tokens > 0 else 0
    
    return input_points + output_points


def estimate_points(estimated_input: int, estimated_output: int) -> int:
    """
    Estimate points for UI display before generation starts.
    Same calculation, just for estimation purposes.
    """
    return calculate_points(estimated_input, estimated_output)


# =====================================================
# RESET PERIOD HELPERS
# =====================================================

def get_reset_delta(period: ResetPeriod) -> Optional[timedelta]:
    """Get timedelta for a reset period. None for LIFETIME."""
    deltas = {
        ResetPeriod.DAILY: timedelta(days=1),
        ResetPeriod.WEEKLY: timedelta(weeks=1),
        ResetPeriod.MONTHLY: timedelta(days=30),  # Approximate month
        ResetPeriod.LIFETIME: None,
    }
    return deltas.get(period)


def should_reset_points(plan: Plan, last_reset: Optional["datetime"]) -> bool:
    """Check if a user's free points should be reset."""
    from datetime import datetime, timezone
    
    if plan != Plan.FREE:
        return False
    
    if last_reset is None:
        return False  # Never reset before, so no reset needed (they got initial points)
    
    reset_period = PLANS[Plan.FREE].reset_period
    if reset_period == ResetPeriod.LIFETIME:
        return False
    
    delta = get_reset_delta(reset_period)
    if delta is None:
        return False
    
    now = datetime.now(timezone.utc)
    return (now - last_reset) >= delta


# =====================================================
# DODO PAYMENTS PRODUCT IDS
# =====================================================
# These will be set after you create products in Dodo dashboard

DODO_PRODUCT_IDS = {
    "pro_subscription": None,  # Set this after creating in Dodo
    "top_up_400": None,        # Set this after creating in Dodo
}


# =====================================================
# BUSINESS METRICS (for your reference)
# =====================================================
"""
Cost Analysis (per 1M tokens):
- Gemini Flash-Lite: $0.10 input, $0.40 output
- Gemini 3 Pro: $2.00 input, $12.00 output

Profit Margins:
- Free tier: Cost ~$0.05/user/month, subsidized by Pro users
- Pro tier ($40): Cost ~$7-14/month, profit ~65-82%
- Top-up ($15/400pts): Similar margins

Break-even: ~1 Pro user subsidizes ~30 Free users
"""
