"""
Agent Configuration

Handles logging setup, model configuration, and environment setup.
"""

import logging
import os
from typing import Optional
from langchain_google_genai import ChatGoogleGenerativeAI
from src.config.settings import Config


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
    logging.basicConfig(
        level=getattr(logging, os.getenv("AGENT_LOG_LEVEL", "INFO")),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)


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
        print(f"🤖 Using explicit model: {model_name}")
    elif model_id:
        from src.config.models import get_model_by_id
        model_config = get_model_by_id(model_id)
        if model_config:
            final_model_name = model_config.model_name
            print(f"🤖 Using model: {model_config.display_name} ({final_model_name})")
        else:
            print(f"⚠️ Model '{model_id}' not found, using default")
            final_model_name = Config.MODEL_NAME
    else:
        final_model_name = Config.MODEL_NAME
        print(f"🤖 Using default model: {final_model_name}")
    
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
        print(f"🧠 Thinking enabled for model: {final_model_name} (budget={thinking_budget})")
    
    llm = ChatGoogleGenerativeAI(**llm_kwargs)
    
    return llm, supports_thinking


def setup_langfuse_tracing():
    """
    Initialize Langfuse tracing if credentials are configured.
    
    Returns:
        CallbackHandler instance or None if setup fails
    """
    import os

    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    base_url = os.getenv("LANGFUSE_BASE_URL")

    # If Langfuse isn't configured, don't attempt initialization.
    if not (public_key and secret_key):
        return None

    # Langfuse has multiple Python SDK major versions in the wild:
    # - v3: `from langfuse.langchain import CallbackHandler` (handler usually takes no keys)
    # - v2: `from langfuse.callback import CallbackHandler` (handler takes public/secret keys)
    try:
        # Prefer the langchain integration when available, but gracefully fall back.
        langchain_available = True
        try:
            import langchain  # noqa: F401
        except Exception:
            langchain_available = False

        if langchain_available:
            try:
                from langfuse.langchain import CallbackHandler as LangfuseCallbackHandler  # type: ignore

                try:
                    handler = LangfuseCallbackHandler()
                except TypeError:
                    # Some installs accept explicit credentials.
                    handler = LangfuseCallbackHandler(
                        public_key=public_key,
                        secret_key=secret_key,
                        host=base_url,
                    )

                print("\033[92m✓ Langfuse tracing enabled (v3)\033[0m")
                return handler
            except Exception:
                # If langfuse.langchain exists but can't import due to missing extras,
                # fall back to the non-langchain callback handler.
                pass

        from langfuse.callback import CallbackHandler as LangfuseCallbackHandler  # type: ignore

        try:
            if base_url:
                handler = LangfuseCallbackHandler(public_key, secret_key, host=base_url)
            else:
                handler = LangfuseCallbackHandler(public_key, secret_key)
        except TypeError:
            # Older handler signatures may not accept host/base_url.
            handler = LangfuseCallbackHandler(public_key, secret_key)

        print("\033[92m✓ Langfuse tracing enabled (v2)\033[0m")
        return handler
    except Exception as e:
        print(f"\033[93m⚠ Langfuse setup failed: {e}\033[0m")
        return None
