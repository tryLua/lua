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
    calculate_points,
    estimate_points,
    should_reset_points,
    TOKENS_PER_POINT_INPUT,
    TOKENS_PER_POINT_OUTPUT,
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
    "calculate_points",
    "estimate_points",
    "should_reset_points",
    "TOKENS_PER_POINT_INPUT",
    "TOKENS_PER_POINT_OUTPUT",
    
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
