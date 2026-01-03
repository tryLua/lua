"""Agent configuration.

Centralizes model setup and integrates with the app-wide logging configuration.
"""

import logging
import os
from typing import Optional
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


def create_llm(model_id: str = None, model_name: str = None) -> tuple[ChatGoogleGenerativeAI, bool]:
    """
    Create LangChain LLM with appropriate configuration.
    
    Args:
        model_id: Optional model ID from config (e.g., 'gemini-flash-lite', 'gemini-2.5-pro')
        model_name: Optional explicit model name (overrides model_id lookup)
        
    Returns:
        Tuple of (llm_instance, supports_thinking)
    """
    Config.validate()
    
    # Determine model name
    if model_name:
        final_model_name = model_name
        logger.info("Using explicit model", extra={"model": model_name})
    elif model_id:
        from src.config.models import get_model_by_id
        model_config = get_model_by_id(model_id)
        if model_config:
            final_model_name = model_config.model_name
            logger.info(
                "Using model",
                extra={"model_id": model_id, "display_name": model_config.display_name, "model": final_model_name},
            )
        else:
            logger.warning("Model not found; using default", extra={"model_id": model_id})
            final_model_name = Config.MODEL_NAME
    else:
        final_model_name = Config.MODEL_NAME
        logger.info("Using default model", extra={"model": final_model_name})
    
    # Check if model supports thinking (Gemini 2.5+, 3.x, or specific flash variants)
    supports_thinking = any(x in final_model_name.lower() for x in ["2.5", "3-", "3.", "flash-latest"])
    
    # Get configurable parameters from environment
    temperature = float(os.getenv("AI_TEMPERATURE", "0.1"))
    thinking_budget = int(os.getenv("AI_THINKING_BUDGET", "2048"))
    
    # Build LLM with optional thinking support
    llm_kwargs = {
        "model": final_model_name,
        "google_api_key": Config.GEMINI_API_KEY,
        "temperature": temperature,
        # Keep system prompt separate from user messages.
        "convert_system_message_to_human": False,
    }
    
    # Enable thinking for supported models
    if supports_thinking:
        llm_kwargs["include_thoughts"] = True
        llm_kwargs["thinking_budget"] = thinking_budget
        logger.debug(
            "Thinking enabled",
            extra={"model": final_model_name, "thinking_budget": thinking_budget},
        )
    
    llm = ChatGoogleGenerativeAI(**llm_kwargs)
    
    return llm, supports_thinking


def setup_langfuse_tracing():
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

        # Initialize the Langfuse client singleton (reads from env vars)
        # This ensures the client is properly configured before creating handlers
        Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=base_url,
        )
        
        # Create the callback handler - it will inherit the client configuration
        handler = LangfuseCallbackHandler()
        
        logger.info("Langfuse tracing enabled (v3)", extra={"base_url": base_url})
        return handler

    except ImportError:
        # Fall back to v2 SDK
        try:
            from langfuse.callback import CallbackHandler as LangfuseCallbackHandler

            if base_url:
                handler = LangfuseCallbackHandler(public_key, secret_key, host=base_url)
            else:
                handler = LangfuseCallbackHandler(public_key, secret_key)

            logger.info("Langfuse tracing enabled (v2)")
            return handler
        except Exception as e:
            logger.warning("Langfuse v2 setup failed", extra={"error": str(e)})
            return None

    except Exception as e:
        logger.warning("Langfuse setup failed", extra={"error": str(e)})
        return None
