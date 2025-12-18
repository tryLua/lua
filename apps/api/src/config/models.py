"""
AI Model Configuration for Lua AI Web Builder

This file defines available AI models, their costs, and which plans can use them.
The model selection is HIDDEN from users - they just see "Free" or "Pro" quality.
"""

from dataclasses import dataclass
from typing import Optional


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


# =====================================================
# MODEL REGISTRY - All available models
# =====================================================

MODELS: dict[str, ModelConfig] = {
    # Fast model - good balance of speed and quality
    "gemini-2.0-flash": ModelConfig(
        id="gemini-2.0-flash",
        provider="google",
        model_name="gemini-2.0-flash",  # Actual API model name
        display_name="Gemini 2.0 Flash",
        tier="free",
        cost_per_1m_input=0.10,
        cost_per_1m_output=0.40,
        max_tokens=8192,
        supports_streaming=True,
        supports_vision=True,
        rpm_limit=60,
    ),
    
    # Free tier model - cost-effective, good for simple tasks
    "gemini-2.5-flash": ModelConfig(
        id="gemini-2.5-flash",
        provider="google",
        model_name="gemini-2.5-flash",  # Actual API model name (corrected)
        display_name="Gemini 2.5 Flash",
        tier="free",
        cost_per_1m_input=0.10,
        cost_per_1m_output=0.40,
        max_tokens=8192,
        supports_streaming=True,
        supports_vision=True,
        rpm_limit=60,
    ),
    
    # Pro tier model - powerful, better code generation
    "gemini-2.5-pro": ModelConfig(
        id="gemini-2.5-pro",
        provider="google",
        model_name="gemini-3-flash-preview",  # Actual API model name
        display_name="Gemini 2.5 Pro",
        tier="pro",
        cost_per_1m_input=2.00,
        cost_per_1m_output=12.00,
        max_tokens=16384,
        supports_streaming=True,
        supports_vision=True,
        rpm_limit=30,
    ),
}

# Default models for each tier
DEFAULT_MODELS = {
    "free": "gemini-2.5-flash",
    "pro": "gemini-2.5-pro",
}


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
    import os
    
    if model_config.provider == "google":
        return ChatGoogleGenerativeAI(
            model=model_config.model_name,
            google_api_key=os.getenv("GOOGLE_API_KEY"),
            max_output_tokens=model_config.max_tokens,
            streaming=model_config.supports_streaming,
        )
    
    # Add other providers here as needed
    raise ValueError(f"Unknown provider: {model_config.provider}")
