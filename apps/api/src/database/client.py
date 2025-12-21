from prisma import Prisma
import httpx
import logging
import os

logger = logging.getLogger(__name__)

# Configure longer timeout for database operations (especially with embeddings)
# Default is 10 seconds which is too short for large operations
db = Prisma(
    http={
        'timeout': httpx.Timeout(120.0)  # 120 seconds timeout
    }
)

async def connect_db():
    if not db.is_connected():
        try:
            logger.info("Connecting to database...")
            logger.info(f"DATABASE_URL exists: {bool(os.getenv('DATABASE_URL'))}")
            await db.connect(timeout=60)  # 60 second connection timeout
            logger.info("Database connected successfully")
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            raise

async def disconnect_db():
    if db.is_connected():
        await db.disconnect()

