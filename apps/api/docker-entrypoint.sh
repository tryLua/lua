#!/bin/bash
set -e

echo "🚀 Starting Lua API Container..."

# Check if DATABASE_URL is set
if [ -z "$DATABASE_URL" ]; then
    echo "❌ ERROR: DATABASE_URL environment variable is not set"
    exit 1
fi

echo "📊 Checking database connection..."
# Wait for Cloud SQL proxy to be ready (adds initial delay)
sleep 3
max_attempts=30
attempt=1
db_ready=false

while [ $attempt -le $max_attempts ]; do
    # Verbose connection attempt with error output
    if python - <<'PY'
import asyncio, traceback
from src.database.client import db

async def main():
    try:
        await db.connect()
        print("CONNECTED")
    except Exception:
        traceback.print_exc()
        raise
    finally:
        if db.is_connected():
            await db.disconnect()

asyncio.run(main())
PY
    then
        echo "✅ Database connection successful"
        db_ready=true
        break
    else
        echo "⏳ Attempt $attempt/$max_attempts - Retrying in 2 seconds..."
        sleep 2
        attempt=$((attempt + 1))
    fi
done

if [ "$db_ready" != true ]; then
    echo "❌ Failed to connect to database after $max_attempts attempts. Aborting startup."
    exit 1
fi

echo "🔄 Running Prisma migrations..."
if ! python -m prisma migrate deploy; then
    echo "❌ Prisma migrations failed. Aborting startup."
    exit 1
fi
echo "✅ Migrations check completed."

echo "🎬 Starting Lua API server..."
exec python -m uvicorn src.server:app --host 0.0.0.0 --port ${PORT:-8080}
