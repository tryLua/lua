#!/bin/bash
set -e

echo "🚀 Starting Lua API Container..."

# Check if DATABASE_URL is set
if [ -z "$DATABASE_URL" ]; then
    echo "❌ ERROR: DATABASE_URL environment variable is not set"
    exit 1
fi

echo "📊 Checking database connection..."
max_attempts=5
attempt=1

while [ $attempt -le $max_attempts ]; do
    if python -c "from src.database.client import db; import asyncio; asyncio.run(db.connect())" 2>/dev/null; then
        echo "✅ Database connection successful"
        break
    else
        if [ $attempt -eq $max_attempts ]; then
            echo "❌ Failed to connect to database after $max_attempts attempts"
            exit 1
        fi
        echo "⏳ Attempt $attempt/$max_attempts - Retrying in 2 seconds..."
        sleep 2
        attempt=$((attempt + 1))
    fi
done

echo "🔄 Running Prisma migrations..."
npx prisma migrate deploy
echo "✅ Migrations check completed."

echo "🎬 Starting Lua API server..."
exec python -m uvicorn src.server:app --host 0.0.0.0 --port ${PORT:-8080}
