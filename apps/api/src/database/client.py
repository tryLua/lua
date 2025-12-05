from prisma import Prisma
import logging
import os

logger = logging.getLogger(__name__)

db = Prisma()

async def connect_db():
    if not db.is_connected():
        try:
            logger.info("Connecting to database...")
            logger.info(f"DATABASE_URL exists: {bool(os.getenv('DATABASE_URL'))}")
            await db.connect()
            logger.info("Database connected successfully")
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            raise

async def disconnect_db():
    if db.is_connected():
        await db.disconnect()
