"""Agent configuration.

Centralizes model setup and integrates with the app-wide logging configuration.
"""

import logging
import os
import json
from typing import Any, Optional, Tuple

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from src.config.settings import Config
from src.utils.logging import configure_logging


logger = logging.getLogger(__name__)


def setup_logging() -> logging.Logger:
    """
    Configure logging for agent module.
    
    Control verbosity via AGENT_LOG_LEVEL environment variable:
    - DEBUG: Verbose debug information
    - INFO: General information (default)
    - WARNING: Warning messages only
    - ERROR: Error messages only
    
    Returns:
        Configured logger instance
    """
    # Respect the global logging configuration (LOG_LEVEL/LOG_FORMAT/APP_ENV).
    configure_logging()
    logger = logging.getLogger(__name__)
    agent_level = os.getenv("AGENT_LOG_LEVEL")
    if agent_level:
        logger.setLevel(getattr(logging, agent_level.upper(), logging.INFO))
    return logger


def _supports_google_thinking(model: str) -> bool:
    # Heuristic: Gemini 2.0+, 2.5+, 3.x, or specific flash variants.
    # (We keep this conservative; unsupported params are not passed.)
    m = (model or "").lower()
    return any(x in m for x in ["2.0", "2.5", "3-", "3.", "flash-latest", "pro-exp"])


def _resolve_final_model_name(*, provider: str, model_id: Optional[str], model_name: Optional[str]) -> str:
    if model_name:
        logger.info("Using explicit model", extra={"model": model_name, "provider": provider})
        return model_name

    if model_id:
        from src.config.models import get_model_by_id

        model_config = get_model_by_id(model_id)
        if model_config:
            final = model_config.model_name
            # Fallback for hallucinated/unavailable models on API Key
            if provider == "gemini" and "2.5-pro" in final:
                 logger.warning(f"Model {final} not supported on Gemini API key; falling back to gemini-2.0-flash-exp")
                 final = "gemini-2.0-flash-exp"

            logger.info(
                "Using model",
                extra={"model_id": model_id, "display_name": model_config.display_name, "model": final, "provider": provider},
            )
            return final

        logger.warning("Model not found; using default", extra={"model_id": model_id, "provider": provider})

    # Provider-specific model override (optional)
    if provider == "vertexai" and getattr(Config, "VERTEXAI_MODEL_NAME", ""):
        return Config.VERTEXAI_MODEL_NAME
    if provider == "gemini" and getattr(Config, "GEMINI_MODEL_NAME", ""):
        return Config.GEMINI_MODEL_NAME
    if provider == "openai" and getattr(Config, "OPENAI_MODEL_NAME", ""):
        return Config.OPENAI_MODEL_NAME
    if provider == "anthropic" and getattr(Config, "ANTHROPIC_MODEL_NAME", ""):
        return Config.ANTHROPIC_MODEL_NAME
    
    # Fallback for manual env var override
    final = Config.MODEL_NAME
    if provider == "gemini" and "2.5-pro" in final:
         logger.warning(f"Model {final} not supported on Gemini API key; falling back to gemini-2.0-flash-exp")
         final = "gemini-2.0-flash-exp"
         
    return final


def _build_google_genai_llm(
    *,
    provider: str,
    model: str,
    temperature: float,
    thinking_budget: int,
    force_thinking: Optional[bool],
) -> Tuple[BaseChatModel, bool]:
    llm_kwargs: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        # Keep system prompt separate from user messages.
        "convert_system_message_to_human": False,
    }

    supports_thinking = _supports_google_thinking(model)

    if provider != "gemini":
        raise ValueError(f"Unsupported google-genai provider: {provider}")

    llm_kwargs["google_api_key"] = Config.GEMINI_API_KEY

    enable_thinking = supports_thinking if force_thinking is None else bool(force_thinking)
    if enable_thinking and not supports_thinking:
        logger.warning(
            "force_thinking requested but model does not support thinking; ignoring",
            extra={"model": model, "provider": provider},
        )
        enable_thinking = False

    if enable_thinking:
        llm_kwargs["include_thoughts"] = True
        llm_kwargs["thinking_budget"] = thinking_budget
        logger.debug(
            "Thinking enabled",
            extra={"model": model, "thinking_budget": thinking_budget, "provider": provider},
        )

    return ChatGoogleGenerativeAI(**llm_kwargs), supports_thinking


def _build_vertexai_llm(
    *,
    model: str,
    temperature: float,
    thinking_budget: int,
    force_thinking: Optional[bool],
) -> Tuple[BaseChatModel, bool]:
    """Build a Vertex AI chat model.

    IMPORTANT:
    - Vertex AI uses OAuth/ADC or explicit service-account credentials.
    - Do NOT use ChatGoogleGenerativeAI here; that targets the Gemini API (generativelanguage.googleapis.com)
      and will produce auth mismatches when used with Vertex settings.
    """
    try:
        from langchain_google_vertexai import ChatVertexAI  # type: ignore
    except Exception as e:
        raise RuntimeError(
            "AI_PROVIDER=vertexai requires langchain-google-vertexai. "
            "Install it in apps/api/requirements.txt and rebuild the env."
        ) from e

    kwargs: dict[str, Any] = {
        "model_name": model,
        "temperature": float(temperature),
        "project": Config.VERTEXAI_PROJECT,
        "location": Config.VERTEXAI_LOCATION,
        # Set max_tokens high for code generation tasks
        # Gemini 2.5 Pro supports up to 65,536 output tokens
        "max_tokens": 65536,
    }

    supports_thinking = _supports_google_thinking(model)
    enable_thinking = supports_thinking if force_thinking is None else bool(force_thinking)

    if enable_thinking:
        # ChatVertexAI supports thinking via include_thoughts and thinking_budget params
        kwargs["include_thoughts"] = True
        kwargs["thinking_budget"] = thinking_budget
        logger.info(
            "Enabling thinking for Vertex AI", 
            extra={"model": model, "thinking_budget": thinking_budget, "max_tokens": 65536}
        )

    # Optional: service account JSON provided directly or via file.
    # If unset, ChatVertexAI will use ADC (GOOGLE_APPLICATION_CREDENTIALS or gcloud auth).
    credentials_json = (getattr(Config, "VERTEXAI_CREDENTIALS_JSON", "") or "").strip()
    credentials_file = (getattr(Config, "VERTEXAI_CREDENTIALS_FILE", "") or "").strip()
    if credentials_file and not credentials_json:
        try:
            with open(credentials_file, "r", encoding="utf-8") as f:
                credentials_json = f.read().strip()
        except Exception as e:
            logger.warning(
                "Failed reading VERTEXAI_CREDENTIALS_FILE; falling back to ADC",
                extra={"error": str(e)},
            )

    if credentials_json:
        try:
            from google.oauth2 import service_account

            info = json.loads(credentials_json)
            kwargs["credentials"] = service_account.Credentials.from_service_account_info(info)
        except Exception as e:
            logger.warning(
                "Failed parsing VERTEXAI credentials JSON; falling back to ADC",
                extra={"error": str(e)},
            )

    return ChatVertexAI(**kwargs), supports_thinking


def _build_openai_llm(*, model: str, temperature: float) -> Tuple[BaseChatModel, bool]:
    try:
        from langchain_openai import ChatOpenAI  # type: ignore
    except Exception as e:
        raise RuntimeError(
            "AI_PROVIDER=openai requires langchain-openai. Install it in apps/api/requirements.txt and rebuild the env."
        ) from e
    return ChatOpenAI(model=model, temperature=temperature, api_key=Config.OPENAI_API_KEY), False


def _build_anthropic_llm(*, model: str, temperature: float) -> Tuple[BaseChatModel, bool]:
    try:
        from langchain_anthropic import ChatAnthropic  # type: ignore
    except Exception as e:
        raise RuntimeError(
            "AI_PROVIDER=anthropic requires langchain-anthropic. Install it in apps/api/requirements.txt and rebuild the env."
        ) from e
    return ChatAnthropic(model=model, temperature=temperature, api_key=Config.ANTHROPIC_API_KEY), False


_PROVIDER_BUILDERS = {
    # Google consolidated SDK (supports Gemini API + Vertex AI backends)
    "gemini": "google",
    "vertexai": "vertexai",
    # Optional future providers
    "openai": "openai",
    "anthropic": "anthropic",
}


def create_llm(
    model_id: str = None,
    model_name: str = None,
    *,
    temperature: Optional[float] = None,
    thinking_budget: Optional[int] = None,
    force_thinking: Optional[bool] = None,
) -> tuple[BaseChatModel, bool]:
    """
    Create LangChain LLM with appropriate configuration.
    
    Args:
        model_id: Optional model ID from config (e.g., 'gemini-flash-lite', 'gemini-2.5-pro')
        model_name: Optional explicit model name (overrides model_id lookup)
        
    Returns:
        Tuple of (llm_instance, supports_thinking)
    """
    # Only validate what is required for building the LLM client.
    # Full app validation (DB/E2B/etc.) is handled elsewhere (e.g. health checks).
    Config.validate_llm()

    provider = (Config.AI_PROVIDER or "gemini").strip().lower()
    provider_kind = _PROVIDER_BUILDERS.get(provider)
    if not provider_kind:
        raise ValueError(f"Unsupported AI_PROVIDER: {provider}")
    
    final_model_name = _resolve_final_model_name(provider=provider, model_id=model_id, model_name=model_name)
    logger.info("Resolved model", extra={"model": final_model_name, "provider": provider})
    
    # Get configurable parameters from environment (allow per-agent overrides).
    if temperature is None:
        temperature = float(os.getenv("AI_TEMPERATURE", "0.1"))
    if thinking_budget is None:
        thinking_budget = int(os.getenv("AI_THINKING_BUDGET", "2048"))
    try:
        thinking_budget = int(thinking_budget)
    except Exception:
        thinking_budget = 2048
    thinking_budget = max(128, thinking_budget)

    if provider_kind == "google":
        return _build_google_genai_llm(
            provider=provider,
            model=final_model_name,
            temperature=float(temperature),
            thinking_budget=int(thinking_budget),
            force_thinking=force_thinking,
        )
    if provider_kind == "vertexai":
        return _build_vertexai_llm(
            model=final_model_name, 
            temperature=float(temperature),
            thinking_budget=int(thinking_budget),
            force_thinking=force_thinking,
        )
    if provider_kind == "openai":
        return _build_openai_llm(model=final_model_name, temperature=float(temperature))
    if provider_kind == "anthropic":
        return _build_anthropic_llm(model=final_model_name, temperature=float(temperature))

    raise ValueError(f"Unsupported provider kind: {provider_kind}")


def setup_langfuse_tracing(*, trace_id: str | None = None):
    """
    Initialize Langfuse tracing if credentials are configured.
    
    For LangGraph/DeepAgents, we use the langfuse.langchain.CallbackHandler
    which automatically captures all LangChain events.
    
    Returns:
        CallbackHandler instance or None if setup fails
    """
    import os

    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    base_url = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    # If Langfuse isn't configured, don't attempt initialization.
    if not (public_key and secret_key):
        logger.info("Langfuse credentials not found - tracing disabled")
        return None

    try:
        # Langfuse v3 SDK - initialize the client first (required for proper tracing)
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler as LangfuseCallbackHandler

        # Langfuse v3 expects trace_id to be 32 lowercase hex chars.
        try:
            from src.services.langfuse_trace_id import is_valid_langfuse_trace_id

            if trace_id and not is_valid_langfuse_trace_id(trace_id):
                logger.warning(
                    "Invalid Langfuse trace_id provided; ignoring",
                    extra={"trace_id": trace_id},
                )
                trace_id = None
        except ImportError as e:
            # Best-effort: if validation helper isn't importable, don't break tracing.
            logger.debug(
                "Langfuse trace_id validation helper not available; skipping validation",
                extra={"error": str(e)},
            )
        except Exception as e:
            # Best-effort: don't break tracing if validation logic fails unexpectedly.
            logger.warning(
                "Langfuse trace_id validation failed; skipping validation",
                extra={"error": str(e)},
                exc_info=True,
            )

        # Initialize the Langfuse client singleton (reads from env vars)
        # This ensures the client is properly configured before creating handlers
        Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=base_url,
        )
        
        # Create the callback handler - it will inherit the client configuration
        trace_context = {"trace_id": trace_id} if trace_id else None
        handler = LangfuseCallbackHandler(trace_context=trace_context)
        
        logger.info(
            "Langfuse tracing enabled (v3)",
            extra={"base_url": base_url, "trace_id": trace_id},
        )
        return handler

    except ImportError:
        # Fall back to v2 SDK
        try:
            from langfuse.callback import CallbackHandler as LangfuseCallbackHandler

            if base_url:
                handler = LangfuseCallbackHandler(public_key, secret_key, host=base_url)
            else:
                handler = LangfuseCallbackHandler(public_key, secret_key)

            # Best-effort: older handlers may allow setting trace_id as an attribute.
            if trace_id:
                try:
                    handler.trace_id = trace_id
                except AttributeError:
                    # Some older Langfuse v2 handlers do not expose a trace_id attribute.
                    logger.debug("Langfuse v2 handler does not support trace_id attribute")

            logger.info("Langfuse tracing enabled (v2)", extra={"trace_id": trace_id})
            return handler
        except Exception as e:
            logger.warning("Langfuse v2 setup failed", extra={"error": str(e)})
            return None

    except Exception as e:
        logger.warning("Langfuse setup failed", extra={"error": str(e)})
        return None
