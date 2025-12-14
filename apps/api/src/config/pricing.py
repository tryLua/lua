"""
Pricing Configuration for Lua AI Web Builder

CREDITS-BASED SYSTEM (Token-Based Calculation):
- Credits are calculated based on actual AI token costs
- 1 credit = $DOLLARS_PER_CREDIT worth of AI tokens
- Credits displayed with 2 decimal places (e.g., 1.45 credits)
- FREE: 2 credits/week (configurable)
- PRO: 50 credits/month for $40 (configurable)
- Add-on: 10 credits for $10 (configurable)

All values are configurable via environment variables.
No code changes needed - just update .env file.
"""

import os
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
    credits: float  # Now supports decimals (e.g., 2.00, 50.00)
    price_cents: int  # Price in cents (4000 = $40)
    reset_period: ResetPeriod
    model_tier: str  # "free" or "pro" - determines which AI model
    features: list[str]
    
    # Legacy alias for backwards compatibility with existing code
    @property
    def points(self) -> float:
        return self.credits


@dataclass
class TopUpConfig:
    """Configuration for credit add-ons (Pro users only)."""
    id: str
    name: str
    credits: float  # Now supports decimals
    price_cents: int
    
    # Legacy alias
    @property
    def points(self) -> float:
        return self.credits


# =====================================================
# ENVIRONMENT CONFIG HELPERS
# =====================================================

def _get_int(key: str, default: int) -> int:
    """Get integer from env with default"""
    val = os.environ.get(key)
    if val:
        try:
            return int(val)
        except ValueError:
            pass
    return default


def _get_reset_period(key: str, default: str) -> ResetPeriod:
    """Get reset period from env with default"""
    val = os.environ.get(key, default).upper()
    try:
        return ResetPeriod(val)
    except ValueError:
        return ResetPeriod(default.upper())


def _get_features(key: str, default: list[str]) -> list[str]:
    """Get features list from env (comma-separated) with default"""
    val = os.environ.get(key)
    if val:
        return [f.strip() for f in val.split(",") if f.strip()]
    return default


# =====================================================
# PRICING TIERS - All configurable via ENV
# =====================================================

def get_plans() -> dict[Plan, PlanConfig]:
    """Get plans configuration from environment variables"""
    return {
        Plan.FREE: PlanConfig(
            name="Free",
            credits=float(os.environ.get("FREE_CREDITS", "2.00")),
            price_cents=0,
            reset_period=_get_reset_period("FREE_RESET_PERIOD", "WEEKLY"),
            model_tier="free",
            features=_get_features("FREE_FEATURES", [
                "2 credits/week",
                "Basic AI model",
                "1 project",
                "Community support",
            ])
        ),
        Plan.PRO: PlanConfig(
            name="Pro",
            credits=float(os.environ.get("PRO_CREDITS", "50.00")),
            price_cents=_get_int("PRO_PRICE_CENTS", 4000),  # $40
            reset_period=_get_reset_period("PRO_RESET_PERIOD", "MONTHLY"),
            model_tier="pro",
            features=_get_features("PRO_FEATURES", [
                "50 credits/month",
                "Premium AI model",
                "Unlimited projects",
                "Priority support",
                "Export to GitHub",
                "Custom domains",
                "Buy more credits",
            ])
        ),
    }


def get_topups() -> dict[str, TopUpConfig]:
    """Get add-on package from environment variables"""
    # Single add-on option
    return {
        "addon": TopUpConfig(
            id="addon",
            name=os.environ.get("ADDON_NAME", "10 Credits"),
            credits=float(os.environ.get("ADDON_CREDITS", "10.00")),
            price_cents=_get_int("ADDON_PRICE_CENTS", 1000),
        )
    }


# Load at module level (cached, refreshed on restart)
PLANS = get_plans()
TOP_UPS = get_topups()


# =====================================================
# CREDIT CALCULATION - Based on actual token costs
# =====================================================
# Credits use 2 decimal places (e.g., 1.25 credits)
# 1 credit = $DOLLARS_PER_CREDIT worth of AI tokens

def _get_dollars_per_credit() -> float:
    """Get how much AI cost 1 credit represents."""
    return float(os.environ.get("DOLLARS_PER_CREDIT", "0.35"))


def calculate_credits_from_cost(cost_dollars: float) -> float:
    """
    Convert AI cost to credits.
    Returns float with 2 decimal places, minimum 0.01
    """
    dollars_per_credit = _get_dollars_per_credit()
    credits = cost_dollars / dollars_per_credit
    return max(0.01, round(credits, 2))


def calculate_credits(model_id: str, input_tokens: int, output_tokens: int) -> float:
    """
    Calculate credits used based on model and tokens.
    
    Uses actual model costs to determine credits.
    Returns float with 2 decimal places.
    """
    from src.config.models import MODELS
    
    model = MODELS.get(model_id)
    if not model:
        # Fallback: use Pro model costs
        model = MODELS.get("gemini-2.5-flash")
    
    # Calculate actual cost in dollars
    input_cost = (input_tokens / 1_000_000) * model.cost_per_1m_input
    output_cost = (output_tokens / 1_000_000) * model.cost_per_1m_output
    total_cost = input_cost + output_cost
    
    return calculate_credits_from_cost(total_cost)


# Legacy alias for backwards compatibility
def calculate_points(input_tokens: int, output_tokens: int) -> float:
    """Legacy alias - uses Pro model for calculation."""
    return calculate_credits("gemini-2.5-flash", input_tokens, output_tokens)


def estimate_credits(model_id: str, estimated_input: int, estimated_output: int) -> float:
    """Estimate credits before generation."""
    return calculate_credits(model_id, estimated_input, estimated_output)


def estimate_points(estimated_input: int, estimated_output: int) -> float:
    """Legacy alias."""
    return calculate_credits("gemini-2.5-flash", estimated_input, estimated_output)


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


def should_reset_credits(plan: Plan, last_reset: Optional["datetime"]) -> bool:
    """Check if a user's free credits should be reset."""
    from datetime import datetime, timezone
    
    if plan != Plan.FREE:
        return False
    
    if last_reset is None:
        return False  # Never reset before, they got initial credits
    
    plans = get_plans()
    reset_period = plans[Plan.FREE].reset_period
    if reset_period == ResetPeriod.LIFETIME:
        return False
    
    delta = get_reset_delta(reset_period)
    if delta is None:
        return False
    
    now = datetime.now(timezone.utc)
    return (now - last_reset) >= delta


# Legacy alias for backwards compatibility
def should_reset_points(plan: Plan, last_reset: Optional["datetime"]) -> bool:
    """Legacy alias - calls should_reset_credits"""
    return should_reset_credits(plan, last_reset)


# =====================================================
# DODO PAYMENTS PRODUCT IDS (from ENV)
# =====================================================

def get_dodo_product_id(product_type: str) -> str:
    """Get Dodo product ID from environment"""
    env_key = f"DODO_{product_type.upper()}_PRODUCT_ID"
    return os.environ.get(env_key, f"prod_{product_type}")


DODO_PRODUCT_IDS = {
    "pro_subscription": None,  # Loaded from env: DODO_PRO_SUBSCRIPTION_PRODUCT_ID
    "top_up_small": None,      # Loaded from env: DODO_TOP_UP_SMALL_PRODUCT_ID
    "top_up_medium": None,
    "top_up_large": None,
}


# Load at module level
FREE_COMPONENT_CAPTURE_LIMIT = _get_int("FREE_COMPONENT_CAPTURE_LIMIT", 4)


# =====================================================
# SUMMARY: Environment Variables Reference
# =====================================================
"""
CREDITS CONFIG (all optional, has defaults):
--------------------------------------------
# Plan credits
FREE_CREDITS=2.00           # Credits for free users per period (float)
FREE_RESET_PERIOD=WEEKLY    # DAILY, WEEKLY, MONTHLY, or LIFETIME
FREE_FEATURES=...           # Comma-separated feature list
FREE_COMPONENT_CAPTURE_LIMIT=4 # Max components a free user can capture

PRO_CREDITS=50.00           # Credits for pro users per period (float)
PRO_PRICE_CENTS=4000        # $40.00
PRO_RESET_PERIOD=MONTHLY
PRO_FEATURES=...

# Add-on credits (Pro users only)
ADDON_NAME=10 Credits
ADDON_CREDITS=10.00         # float
ADDON_PRICE_CENTS=1000      # $10.00

# Credit value
DOLLARS_PER_CREDIT=0.35     # 1 credit = $0.35 worth of AI tokens

# Model costs (used for credit calculation)
GEMINI_PRO_INPUT_COST=2.00   # $ per 1M input tokens
GEMINI_PRO_OUTPUT_COST=12.00 # $ per 1M output tokens
GEMINI_LITE_INPUT_COST=0.10  # $ per 1M input tokens
GEMINI_LITE_OUTPUT_COST=0.40 # $ per 1M output tokens

DODO PRODUCT IDS:
-----------------
DODO_PRO_PRODUCT_ID=prod_xxx
DODO_ADDON_PRODUCT_ID=prod_xxx
"""
