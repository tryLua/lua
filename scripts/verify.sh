#!/bin/bash

# Configuration
API_DIR="apps/api"
WEB_DIR="apps/web"

echo "🔍 Starting Lua Project Verification..."
echo "--------------------------------------"

# 1. Environment Verification
echo "🔐 Checking Environment Variables..."
python3 scripts/check_env.py
ENV_STATUS=$?

if [ $ENV_STATUS -ne 0 ]; then
    echo "❌ Environment Check: FAILED"
else
    echo "✅ Environment Check: PASSED"
fi

# 2. Backend Verification (API)
echo ""
echo "🐍 Checking Backend (API)..."
cd "$API_DIR" || exit

if [ -d ".venv" ]; then
    source .venv/bin/activate
fi

echo "🚀 Running Ruff (Linting & Syntax)..."
ruff check .
RUFF_STATUS=$?

echo "🚀 Validating Prisma Schema..."
npx prisma validate --schema prisma/schema.prisma
PRISMA_API_STATUS=$?

if [ $RUFF_STATUS -eq 0 ] && [ $PRISMA_API_STATUS -eq 0 ]; then
    echo "✅ Backend Checks: PASSED"
else
    echo "❌ Backend Checks: FAILED"
fi

cd - > /dev/null

# 3. Frontend Verification (Web)
echo ""
echo "⚛️ Checking Frontend (Web)..."
cd "$WEB_DIR" || exit

echo "🚀 Running TypeScript Typecheck..."
npm run typecheck
TYPECHECK_STATUS=$?

echo "🚀 Validating Prisma Schema..."
npx prisma validate --schema prisma/schema.prisma
PRISMA_WEB_STATUS=$?

echo "🚀 Running Production Build (Dry-Run)..."
npm run build
BUILD_STATUS=$?

if [ $TYPECHECK_STATUS -eq 0 ] && [ $PRISMA_WEB_STATUS -eq 0 ] && [ $BUILD_STATUS -eq 0 ]; then
    echo "✅ Frontend Checks: PASSED"
else
    echo "❌ Frontend Checks: FAILED"
fi

cd - > /dev/null

echo "--------------------------------------"
if [ $ENV_STATUS -eq 0 ] && [ $RUFF_STATUS -eq 0 ] && [ $PRISMA_API_STATUS -eq 0 ] && [ $TYPECHECK_STATUS -eq 0 ] && [ $PRISMA_WEB_STATUS -eq 0 ] && [ $BUILD_STATUS -eq 0 ]; then
    echo "✨ ALL CHECKS PASSED. Ready to commit/deploy! ✨"
    exit 0
else
    echo "⚠️  SOME CHECKS FAILED. Please fix the issues above before pushing. ⚠️"
    exit 1
fi
