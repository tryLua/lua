"""
Configuration module for Lua API.

Contains pricing, model, and other configuration.
"""

from .pricing import (
    Plan,
    ResetPeriod,
    PlanConfig,
    TopUpConfig,
    PLANS,
    TOP_UPS,
    calculate_credits,
    estimate_credits,
    should_reset_credits,
    calculate_credits_from_cost,
    # Legacy aliases
    calculate_points,
    estimate_points,
    should_reset_points,
)

from .models import (
    ModelConfig,
    MODELS,
    DEFAULT_MODELS,
    get_model_for_tier,
    get_model_for_user,
    get_model_by_id,
    calculate_cost,
    select_model,
    get_langchain_model,
)

__all__ = [
    # Pricing
    "Plan",
    "ResetPeriod", 
    "PlanConfig",
    "TopUpConfig",
    "PLANS",
    "TOP_UPS",
    "calculate_credits",
    "estimate_credits",
    "should_reset_credits",
    "calculate_credits_from_cost",
    # Legacy aliases
    "calculate_points",
    "estimate_points",
    "should_reset_points",
    
    # Models
    "ModelConfig",
    "MODELS",
    "DEFAULT_MODELS",
    "get_model_for_tier",
    "get_model_for_user",
    "get_model_by_id",
    "calculate_cost",
    "select_model",
    "get_langchain_model",
]
