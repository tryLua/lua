from fastapi import APIRouter, HTTPException
from src.config.settings import Config
from src.database.client import db

router = APIRouter()

@router.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "service": "Lua AI Builder API"}

@router.get("/health")
async def health():
    """Detailed health check"""
    try:
        Config.validate()
        return {
            "status": "healthy",
            "model": Config.MODEL_NAME,
            "sandbox_configured": bool(Config.E2B_API_KEY),
            "database_connected": db.is_connected()
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))
