"""
FastAPI server for Lua AI Builder
Provides RESTful API endpoints for the AI agent
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import os
import logging
import time
import secrets
from src.database.client import connect_db, disconnect_db
from src.middleware import SecurityHeadersMiddleware
from src.routers import health, projects, users, payments, generation, extension, components, admin_scrapes, admin_library
from src.services.pubsub import PostgresPubSub

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)

# Reduce noise from third-party libraries
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("e2b").setLevel(logging.WARNING)
logging.getLogger("watchfiles").setLevel(logging.WARNING)

logger = logging.getLogger("api")

app = FastAPI(title="Lua AI Builder API", version="1.0.0")


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    request_id = secrets.token_hex(4)
    request.state.request_id = request_id
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000.0

    # Keep this low-noise: only log slower requests.
    if duration_ms >= 250:
        logger.info(
            "⏱️  [%s] %s %s -> %s in %.1fms",
            request_id,
            request.method,
            request.url.path,
            getattr(response, "status_code", "?"),
            duration_ms,
        )

    # Also expose a header so the browser/network tab can show exact server time.
    try:
        response.headers["X-Process-Time-ms"] = f"{duration_ms:.1f}"
        response.headers["X-Request-Id"] = request_id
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
    await connect_db()
    
    # Reset stuck jobs on server startup
    try:
        from src.database.client import db
        from datetime import datetime, timezone
        
        # Find jobs stuck in RUNNING or PENDING state
        stuck_jobs = await db.job.find_many(
            where={
                "status": {"in": ["PENDING", "RUNNING"]}
            }
        )
        
        if stuck_jobs:
            # Reset them to FAILED
            for job in stuck_jobs:
                await db.job.update(
                    where={"id": job.id},
                    data={
                        "status": "FAILED",
                        "error": "Server restarted - job was terminated",
                        "completedAt": datetime.now(timezone.utc)
                    }
                )
            logger.info(f"Reset {len(stuck_jobs)} stuck jobs to FAILED")
    except Exception as e:
        logger.error(f"Failed to reset stuck jobs: {e}")

@app.on_event("shutdown")
async def shutdown():
    await disconnect_db()
    await PostgresPubSub.close_pool()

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
    print(f"🚀 Starting Lua AI Builder API server on {host}:{port}")
    print(f"📚 API Documentation: http://{host}:{port}/docs")
    # Use import string for reload support
    uvicorn.run("src.server:app", host=host, port=port, reload=True)

if __name__ == "__main__":
    start_server()
