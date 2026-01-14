"""
FastAPI server for Lua AI Builder
Provides RESTful API endpoints for the AI agent
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import os
import sys
import asyncio

# Force ProactorEventLoop on Windows to support subprocesses (Playwright)
# This must be done before any asyncio loop is potentially created.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import time
import secrets
from src.database.client import connect_db, disconnect_db
from src.middleware import SecurityHeadersMiddleware
from src.routers import health, projects, users, payments, generation, extension, components, admin_scrapes, admin_library
from src.services.pubsub import RedisPubSub
from src.database.redis import redis_client
from src.utils.logging import configure_logging, get_logger, bind_log_context, reset_log_context
from src.config.settings import Config

configure_logging()
logger = get_logger("api")

app = FastAPI(title="Lua AI Builder API", version="1.0.0")


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    request_id = secrets.token_hex(4)
    request.state.request_id = request_id
    tokens = bind_log_context(request_id=request_id)
    # Allow downstream dependencies/routers to extend the same token set
    # (e.g., bind user_id/job_id) so we can reset everything at request end.
    request.state.log_tokens = tokens
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000.0

    # If auth bound user_id in a different task (possible with BaseHTTPMiddleware),
    # re-bind from request.state so the request log line includes the user.
    late_tokens = None
    try:
        state_user_id = getattr(getattr(request, "state", None), "user_id", None)
        if state_user_id:
            late_tokens = bind_log_context(user_id=state_user_id)
    except Exception:
        late_tokens = None

    # Logging policy:
    # - In prod, keep it low-noise by default and log only slow requests
    # - In dev, log every request for deeper debugging
    app_env = os.getenv("APP_ENV", "development").lower().strip()
    is_prod = app_env in {"prod", "production"}
    log_all = os.getenv("LOG_REQUESTS", "1" if not is_prod else "0") == "1"
    slow_ms = float(os.getenv("LOG_SLOW_REQUEST_MS", "250"))

    if log_all or duration_ms >= slow_ms:
        logger.info(
            "request %s %s -> %s in %.1fms",
            request.method,
            request.url.path,
            getattr(response, "status_code", "?"),
            duration_ms,
            extra={"duration_ms": round(duration_ms, 1)},
        )

    # Also expose a header so the browser/network tab can show exact server time.
    try:
        response.headers["X-Process-Time-ms"] = f"{duration_ms:.1f}"
        response.headers["X-Request-Id"] = request_id
    except Exception:
        pass

    # Reset any context vars bound during the request.
    # Never let logging cleanup crash the request.
    try:
        reset_log_context(getattr(request.state, "log_tokens", tokens))
    except Exception:
        pass

    if late_tokens:
        try:
            reset_log_context(late_tokens)
        except Exception:
            pass

    return response

# CORS middleware - use environment variable for allowed origins
ALLOWED_ORIGINS = os.environ.get(
    "CORS_ORIGINS", 
    "http://localhost:5173,http://localhost:8000"
).split(",")

# Allow browser extensions (e.g. chrome-extension://<id>) to call the API.
# This is required for the in-browser extension UI to validate sessions via fetch.
ALLOWED_ORIGIN_REGEX = os.environ.get("CORS_ORIGIN_REGEX", r"chrome-extension://.*")

# Security headers middleware (add first)
app.add_middleware(SecurityHeadersMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=ALLOWED_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

@app.on_event("startup")
async def startup():
    # Log effective AI config (no secrets) so auth issues are diagnosable.
    try:
        logger.info(
            "AI config: provider=%s model=%s vertex_project=%s vertex_location=%s gemini_key_set=%s",
            Config.AI_PROVIDER,
            Config.MODEL_NAME,
            (Config.VERTEXAI_PROJECT or ""),
            (Config.VERTEXAI_LOCATION or ""),
            bool(Config.GEMINI_API_KEY),
        )
    except Exception:
        pass

    await connect_db()
    
    # Reset stuck jobs on server startup
    try:
        from src.database.client import db
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        
        # 1. Generic Jobs
        stuck_jobs = await db.job.find_many(where={"status": {"in": ["PENDING", "RUNNING"]}})
        if stuck_jobs:
            for job in stuck_jobs:
                await db.job.update(where={"id": job.id}, data={"status": "FAILED", "error": "Server restarted", "completedAt": now})
            logger.info(f"Reset {len(stuck_jobs)} stuck jobs to FAILED")

        # 2. Scrape Runs
        stuck_runs = await db.websitetemplatescraperun.find_many(where={"status": {"in": ["PENDING", "RUNNING"]}})
        if stuck_runs:
            for run in stuck_runs:
                await db.websitetemplatescraperun.update(where={"id": run.id}, data={"status": "FAILED", "completedAt": now})
            logger.info(f"Reset {len(stuck_runs)} stuck scrape runs to FAILED")

        # 3. Scrape Tasks
        stuck_tasks = await db.websitetemplatescrapetask.find_many(where={"status": {"in": ["PENDING", "RUNNING"]}})
        if stuck_tasks:
            await db.websitetemplatescrapetask.update_many(
                where={"status": {"in": ["PENDING", "RUNNING"]}},
                data={"status": "FAILED", "completedAt": now}
            )
            logger.info(f"Reset {len(stuck_tasks)} stuck scrape tasks to FAILED")

        # 4. Clone Operations
        stuck_clones = await db.websitetemplate.find_many(where={"cloneStatus": {"in": ["PENDING", "RUNNING"]}})
        if stuck_clones:
            for t in stuck_clones:
                await db.websitetemplate.update(where={"id": t.id}, data={"cloneStatus": "FAILED", "cloneError": "Server restarted"})
            logger.info(f"Reset {len(stuck_clones)} stuck clone operations to FAILED")

    except Exception as e:
        logger.error(f"Failed to reset stuck processes: {e}")

@app.on_event("shutdown")
async def shutdown():
    await disconnect_db()
    await RedisPubSub.close()
    await redis_client.close()

# Include Routers
app.include_router(health.router)
app.include_router(projects.router)
app.include_router(users.router)
app.include_router(payments.router)
app.include_router(generation.router)
app.include_router(extension.router)
app.include_router(components.router)
app.include_router(admin_scrapes.router)
app.include_router(admin_library.router)

def start_server(host: str = "0.0.0.0", port: int = 8000):
    """Start the FastAPI server"""
    import uvicorn
    logger.info("Starting API server on %s:%s", host, port)
    
    # On Windows, we need ProactorEventLoop for Playwright. 
    # Uvicorn's reload=True spawns subprocesses that may reset the loop policy to Selector.
    # We disable reload and pass the app instance directly to ensure our policy sticks.
    use_reload = sys.platform != "win32"
    
    if use_reload:
        uvicorn.run("src.server:app", host=host, port=port, reload=True)
    else:
        logger.warning("Auto-reload disabled on Windows to support Playwright (ProactorEventLoop)")
        # Make sure to import app from this module if passing string, or pass object
        uvicorn.run(app, host=host, port=port, reload=False)

if __name__ == "__main__":
    start_server()
