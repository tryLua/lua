"""
AI Model Configuration for Lua AI Web Builder

This file defines available AI models, their costs, and which plans can use them.
The model selection is HIDDEN from users - they just see "Free" or "Pro" quality.

All model parameters are configurable via environment variables.
"""

import os
from dataclasses import dataclass
from typing import Optional


def _get_float(key: str, default: float) -> float:
    """Get float from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return float(val)
        except ValueError:
            pass
    return default


def _get_int(key: str, default: int) -> int:
    """Get int from env with default."""
    val = os.environ.get(key)
    if val:
        try:
            return int(val)
        except ValueError:
            pass
    return default


def _get_str(key: str, default: str) -> str:
    """Get string from env with default."""
    return os.environ.get(key, default)


@dataclass
class ModelConfig:
    """Configuration for an AI model."""
    id: str                    # Internal model ID
    provider: str              # "google", "openai", "anthropic"
    model_name: str            # Actual model name for API calls
    display_name: str          # Never shown to users, just for admin
    tier: str                  # "free" or "pro"
    
    # Cost per 1M tokens (for internal tracking)
    cost_per_1m_input: float   # USD
    cost_per_1m_output: float  # USD
    
    # Model capabilities
    max_tokens: int            # Maximum output tokens
    supports_streaming: bool
    supports_vision: bool
    # Rate limits (requests per minute)
    rpm_limit: int
    
    supports_thinking: bool = False  # Default to False


# =====================================================
# MODEL REGISTRY - All available models (env-configurable)
# =====================================================

def _build_models() -> dict[str, ModelConfig]:
    """Build model registry from environment variables."""
    return {
        # Fast model - good balance of speed and quality
        "gemini-2.0-flash": ModelConfig(
            id="gemini-2.0-flash",
            provider="google",
            model_name=_get_str("AI_GEMINI_2_0_FLASH_MODEL_NAME", "gemini-2.0-flash"),
            display_name="Gemini 2.0 Flash",
            tier="free",
            cost_per_1m_input=_get_float("AI_GEMINI_2_0_FLASH_COST_INPUT", 0.10),
            cost_per_1m_output=_get_float("AI_GEMINI_2_0_FLASH_COST_OUTPUT", 0.40),
            max_tokens=_get_int("AI_GEMINI_2_0_FLASH_MAX_TOKENS", 8192),
            supports_streaming=True,
            supports_vision=True,
            supports_thinking=True,
            rpm_limit=_get_int("AI_GEMINI_2_0_FLASH_RPM_LIMIT", 60),
        ),
        
        # Free tier model - cost-effective, good for simple tasks
        "gemini-2.5-flash": ModelConfig(
            id="gemini-2.5-flash",
            provider="google",
            model_name=_get_str("AI_FREE_MODEL_NAME", "gemini-2.5-flash"),
            display_name="Gemini 2.5 Flash",
            tier="free",
            cost_per_1m_input=_get_float("AI_FREE_COST_INPUT_PER_1M", 0.10),
            cost_per_1m_output=_get_float("AI_FREE_COST_OUTPUT_PER_1M", 0.40),
            max_tokens=_get_int("AI_FREE_MAX_TOKENS", 8192),
            supports_streaming=True,
            supports_vision=True,
            supports_thinking=True,
            rpm_limit=_get_int("AI_FREE_RPM_LIMIT", 60),
        ),
        
        # Pro tier model - powerful, better code generation
        "gemini-2.5-pro": ModelConfig(
            id="gemini-2.5-pro",
            provider="google",
            model_name=_get_str("AI_PRO_MODEL_NAME", "gemini-2.5-pro"),
            display_name="Gemini 2.5 Pro",
            tier="pro",
            cost_per_1m_input=_get_float("AI_PRO_COST_INPUT_PER_1M", 2.00),
            cost_per_1m_output=_get_float("AI_PRO_COST_OUTPUT_PER_1M", 12.00),
            max_tokens=_get_int("AI_PRO_MAX_TOKENS", 16384),
            supports_streaming=True,
            supports_vision=True,
            supports_thinking=True,
            rpm_limit=_get_int("AI_PRO_RPM_LIMIT", 30),
        ),
    }


# Build models at module load (cached, refreshed on restart)
MODELS: dict[str, ModelConfig] = _build_models()


# Default models for each tier (env-configurable)
def _get_default_models() -> dict[str, str]:
    """Get default model IDs for each tier from environment."""
    return {
        "free": _get_str("AI_DEFAULT_MODEL_FREE", "gemini-2.5-flash"),
        "pro": _get_str("AI_DEFAULT_MODEL_PRO", "gemini-2.5-pro"),
    }


DEFAULT_MODELS = _get_default_models()


def get_model_for_tier(tier: str) -> ModelConfig:
    """Get the default model for a tier."""
    model_id = DEFAULT_MODELS.get(tier, DEFAULT_MODELS["free"])
    return MODELS[model_id]


def get_model_for_user(plan: str) -> ModelConfig:
    """
    Get the appropriate model for a user's plan.
    
    This is the key function that hides model selection from users.
    Users just have a "plan", we decide which model to use.
    """
    tier = "pro" if plan == "PRO" else "free"
    return get_model_for_tier(tier)


def get_model_by_id(model_id: str) -> Optional[ModelConfig]:
    """Get a specific model by ID."""
    return MODELS.get(model_id)


def calculate_cost(model_id: str, input_tokens: int, output_tokens: int) -> float:
    """
    Calculate actual USD cost for a generation.
    Used for internal analytics, not shown to users.
    """
    model = MODELS.get(model_id)
    if not model:
        return 0.0
    
    input_cost = (input_tokens / 1_000_000) * model.cost_per_1m_input
    output_cost = (output_tokens / 1_000_000) * model.cost_per_1m_output
    
    return input_cost + output_cost


# =====================================================
# MODEL SELECTION LOGIC
# =====================================================

def select_model(
    user_plan: str,
    task_type: Optional[str] = None,
    complexity: Optional[str] = None,
) -> ModelConfig:
    """
    Smart model selection based on user plan and task.
    
    For now, it's simple:
    - FREE users → gemini-flash-lite
    - PRO users → gemini-3-pro
    
    Future: Could route based on task complexity, time of day, etc.
    """
    # Simple routing for now
    return get_model_for_user(user_plan)


# =====================================================
# LANGCHAIN INTEGRATION HELPERS
# =====================================================

def get_langchain_model(model_config: ModelConfig):
    """
    Create a LangChain model instance from config.
    Import here to avoid circular imports.
    """
    from langchain_google_genai import ChatGoogleGenerativeAI
    
    if model_config.provider == "google":
        return ChatGoogleGenerativeAI(
            model=model_config.model_name,
            google_api_key=os.getenv("GEMINI_API_KEY"),
            max_output_tokens=model_config.max_tokens,
            streaming=model_config.supports_streaming,
        )
    
    # Add other providers here as needed
    raise ValueError(f"Unknown provider: {model_config.provider}")
