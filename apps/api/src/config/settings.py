"""
Application Settings

All configuration loaded from environment variables.
No code changes needed - just update .env file.
"""

import os
from dotenv import load_dotenv
from typing import List

# Load environment variables
load_dotenv()


class Config:
    """
    Core application configuration.
    All values are loaded from environment variables.
    """
    
    # =========================================================================
    # AI & SANDBOX
    # =========================================================================
    # Which backend to use for Google Gemini models.
    # - gemini: Gemini Developer API (API key)
    # - vertexai: Vertex AI (GCP project/location + service account/ADC)
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    # Optional provider-specific model overrides. If unset, falls back to AI_MODEL_NAME.
    GEMINI_MODEL_NAME: str = os.getenv("GEMINI_MODEL_NAME", "")
    # Vertex AI configuration (used when AI_PROVIDER=vertexai)
    # Credentials can be provided via ADC (recommended) or via VERTEXAI_CREDENTIALS_JSON.
    VERTEXAI_PROJECT: str = os.getenv("VERTEXAI_PROJECT", os.getenv("GOOGLE_CLOUD_PROJECT", ""))
    # Vertex AI is regional. If you don't set it, we default to us-central1.
    # You can override with VERTEXAI_LOCATION or GOOGLE_CLOUD_LOCATION.
    VERTEXAI_LOCATION: str = os.getenv(
        "VERTEXAI_LOCATION",
        os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
    )
    VERTEXAI_MODEL_NAME: str = os.getenv("VERTEXAI_MODEL_NAME", "")
    # One of the following is typically used for auth:
    # - GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json (ADC)
    # - gcloud auth application-default login (ADC)
    VERTEXAI_CREDENTIALS_JSON: str = os.getenv("VERTEXAI_CREDENTIALS_JSON", "")
    VERTEXAI_CREDENTIALS_FILE: str = os.getenv("VERTEXAI_CREDENTIALS_FILE", "")

    # Other providers (optional; used when AI_PROVIDER matches)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL_NAME: str = os.getenv("OPENAI_MODEL_NAME", "")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL_NAME: str = os.getenv("ANTHROPIC_MODEL_NAME", "")
    E2B_API_KEY: str = os.getenv("E2B_API_KEY", "")
    TEMPLATE_NAME: str = os.getenv("E2B_TEMPLATE_NAME", "vibe-next3")
    MODEL_NAME: str = os.getenv("AI_MODEL_NAME", "gemini-2.0-flash")
    
    # =========================================================================
    # DATABASE & CACHE
    # =========================================================================
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    # Prefer this for non-Prisma DB connections (asyncpg/psycopg/etc.).
    # It should be a clean Postgres URL without Prisma/provider-only query params.
    DIRECT_URL: str = os.getenv("DIRECT_URL", "")
    
    # GCP Memorystore Redis
    # Format: redis://host:port or just host:port
    # Required for caching and real-time pub/sub
    REDIS_URL: str = os.getenv("REDIS_URL", "")

    # Redis TTLs (seconds)
    # REDIS_DEFAULT_TTL_SECONDS is used when a call site does not provide `ex=`.
    # REDIS_SHORT_TTL_SECONDS is used for rapidly changing caches (messages/files/etc.).
    REDIS_DEFAULT_TTL_SECONDS: int = int(os.getenv("REDIS_DEFAULT_TTL_SECONDS", "300"))
    REDIS_SHORT_TTL_SECONDS: int = int(os.getenv("REDIS_SHORT_TTL_SECONDS", "30"))
    # REDIS_LONG_TTL_SECONDS is used for relatively stable caches (project lists, etc.).
    REDIS_LONG_TTL_SECONDS: int = int(os.getenv("REDIS_LONG_TTL_SECONDS", "3600"))

    # Auth/session TTLs (seconds)
    # Session token -> userId mapping can be long-lived (immutable during session lifetime).
    REDIS_SESSION_TTL_SECONDS: int = int(os.getenv("REDIS_SESSION_TTL_SECONDS", "3600"))
    # User auth payload is mutable (plan/credits), so keep it shorter + invalidate on billing events.
    REDIS_USER_AUTH_TTL_SECONDS: int = int(os.getenv("REDIS_USER_AUTH_TTL_SECONDS", "300"))
    
    # =========================================================================
    # APPLICATION
    # =========================================================================
    APP_URL: str = os.getenv("APP_URL", "http://localhost:5173")
    API_URL: str = os.getenv("API_URL", "http://localhost:8000")
    
    # CORS - comma-separated origins
    CORS_ORIGINS: List[str] = [
        origin.strip() 
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8000").split(",")
        if origin.strip()
    ]
    
    # =========================================================================
    # SECURITY
    # =========================================================================
    # Rate limiting (requests per minute)
    RATE_LIMIT_GENERATE: int = int(os.getenv("RATE_LIMIT_GENERATE", "10"))
    RATE_LIMIT_BILLING: int = int(os.getenv("RATE_LIMIT_BILLING", "30"))
    RATE_LIMIT_DEFAULT: int = int(os.getenv("RATE_LIMIT_DEFAULT", "60"))
    
    # =========================================================================
    # PAYMENTS (Dodo)
    # =========================================================================
    DODO_API_KEY: str = os.getenv("DODO_API_KEY", "")
    DODO_WEBHOOK_SECRET: str = os.getenv("DODO_WEBHOOK_SECRET", "")
    
    # =========================================================================
    # SANDBOX LIFECYCLE (E2B Preview Management)
    # =========================================================================
    # Time (seconds) before sandbox is killed if user leaves the page
    SANDBOX_IDLE_TIMEOUT: int = int(os.getenv("SANDBOX_IDLE_TIMEOUT", "300"))  # 5 minutes default
    # Maximum time (seconds) a sandbox can live before auto-cleanup
    SANDBOX_MAX_LIFETIME: int = int(os.getenv("SANDBOX_MAX_LIFETIME", "1800"))  # 30 minutes default
    # Interval (seconds) to check for idle sandboxes to cleanup
    SANDBOX_CLEANUP_INTERVAL: int = int(os.getenv("SANDBOX_CLEANUP_INTERVAL", "60"))  # 1 minute default
    DODO_ENVIRONMENT: str = os.getenv("DODO_ENVIRONMENT", "test_mode")  # "test_mode" or "live_mode"
    
    # Dodo Product IDs
    DODO_PRO_PRODUCT_ID: str = os.getenv("DODO_PRO_PRODUCT_ID", "prod_pro_subscription")
    DODO_TOPUP_SMALL_PRODUCT_ID: str = os.getenv("DODO_TOPUP_SMALL_PRODUCT_ID", "prod_topup_small")
    DODO_TOPUP_MEDIUM_PRODUCT_ID: str = os.getenv("DODO_TOPUP_MEDIUM_PRODUCT_ID", "prod_topup_medium")
    DODO_TOPUP_LARGE_PRODUCT_ID: str = os.getenv("DODO_TOPUP_LARGE_PRODUCT_ID", "prod_topup_large")
    
    # =========================================================================
    # OBSERVABILITY
    # =========================================================================
    LANGFUSE_SECRET_KEY: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    LANGFUSE_PUBLIC_KEY: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    LANGFUSE_BASE_URL: str = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")
    
    # =========================================================================
    # GOOGLE CLOUD STORAGE
    # =========================================================================
    # Path to service account JSON or its content
    GCP_CREDENTIALS_JSON: str = os.getenv("GCP_CREDENTIALS_JSON", "")
    # Bucket name
    GCP_STORAGE_BUCKET: str = os.getenv("GCP_STORAGE_BUCKET", "")

    # =========================================================================
    # ADMIN
    # =========================================================================
    # Comma-separated list of admin emails allowed to access admin-only endpoints.
    # Example: "admin@company.com,ops@company.com"
    ADMIN_EMAILS: List[str] = [
        email.strip().lower()
        for email in os.getenv("ADMIN_EMAILS", "").split(",")
        if email.strip()
    ]
    
    # =========================================================================
    # PRICING (Credits System)
    # See pricing.py for full configuration
    # =========================================================================
    # These are loaded directly in pricing.py:
    # FREE_CREDITS, PRO_CREDITS, PRO_PRICE_CENTS
    # FREE_RESET_PERIOD, PRO_RESET_PERIOD
    # TOPUP_SMALL_CREDITS, TOPUP_SMALL_PRICE_CENTS, etc.
    
    @classmethod
    def validate_llm(cls):
        """Validate only the configuration required to create an LLM client.

        This intentionally does NOT validate runtime dependencies like DATABASE_URL/E2B_API_KEY,
        so callers can safely construct an LLM client in isolation (e.g. clone agent, smoke tests).
        """
        errors = []

        if cls.AI_PROVIDER == "gemini":
            if not cls.GEMINI_API_KEY:
                errors.append("GEMINI_API_KEY is required when AI_PROVIDER=gemini")
        elif cls.AI_PROVIDER == "vertexai":
            if not cls.VERTEXAI_PROJECT:
                errors.append("VERTEXAI_PROJECT (or GOOGLE_CLOUD_PROJECT) is required when AI_PROVIDER=vertexai")
        elif cls.AI_PROVIDER == "openai":
            if not cls.OPENAI_API_KEY:
                errors.append("OPENAI_API_KEY is required when AI_PROVIDER=openai")
        elif cls.AI_PROVIDER == "anthropic":
            if not cls.ANTHROPIC_API_KEY:
                errors.append("ANTHROPIC_API_KEY is required when AI_PROVIDER=anthropic")
        else:
            errors.append("AI_PROVIDER must be one of: gemini, vertexai, openai, anthropic")

        if errors:
            raise ValueError(f"Configuration errors: {', '.join(errors)}")

    @classmethod
    def validate(cls):
        """Validate required environment variables are set."""
        errors = []

        # First validate LLM/provider configuration.
        try:
            cls.validate_llm()
        except ValueError as e:
            # Preserve the original error messages.
            msg = str(e)
            if msg.startswith("Configuration errors:"):
                msg = msg[len("Configuration errors:") :].strip()
            errors.extend([x.strip() for x in msg.split(",") if x.strip()])

        if not cls.E2B_API_KEY:
            errors.append("E2B_API_KEY is required")
        if not cls.DATABASE_URL:
            errors.append("DATABASE_URL is required")
        
        # Security: Require webhook secret when payments are enabled
        if cls.DODO_API_KEY and not cls.DODO_WEBHOOK_SECRET:
            errors.append("DODO_WEBHOOK_SECRET is required when DODO_API_KEY is configured")
            
        if errors:
            raise ValueError(f"Configuration errors: {', '.join(errors)}")
    
    @classmethod
    def is_production(cls) -> bool:
        """Check if running in production mode."""
        return os.getenv("ENVIRONMENT", "development").lower() == "production"
    
    @classmethod
    def get_cors_origins(cls) -> List[str]:
        """Get list of allowed CORS origins."""
        return cls.CORS_ORIGINS
