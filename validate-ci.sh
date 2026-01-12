#!/usr/bin/env bash

# Runs the same checks as .github/workflows/ci.yml locally.
# Usage:
#   ./validate-ci.sh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

step() {
  echo ""
  echo "==> $1"
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

require_cmd node
require_cmd npm
require_cmd python

# ----------------------------------------------------------------------------
# WEB: format + typecheck
# ----------------------------------------------------------------------------
step "Web: Prettier check"
(
  cd "$ROOT_DIR/apps/web"

  # If formatting check fails, auto-fix and re-check.
  if ! npm run -s format:check; then
    echo "Prettier check failed — running auto-fix (npm run -s format)..." >&2
    npm run -s format
    npm run -s format:check
  fi
)

step "Web: Typecheck"
(
  cd "$ROOT_DIR/apps/web"
  npm run -s typecheck
)

# ----------------------------------------------------------------------------
# API (Python): compile + ruff minimal
# ----------------------------------------------------------------------------
step "API: Python syntax check (compileall)"
(
  cd "$ROOT_DIR/apps/api"
  python -m compileall -q src
)

step "API: Ruff (minimal: E9,F63,F7,F82)"
(
  cd "$ROOT_DIR/apps/api"
  if ! command -v ruff >/dev/null 2>&1; then
    echo "ruff not found. Install it with: pip install ruff" >&2
    exit 1
  fi
  ruff check src --select E9,F63,F7,F82
)

# ----------------------------------------------------------------------------
# API (Prisma): prisma validate
# ----------------------------------------------------------------------------
step "API: Prisma validate"
(
  cd "$ROOT_DIR/apps/api"

  # Prisma schema requires these env vars to exist even for `prisma validate`.
  # These are dummy values; validation does not connect to the database.
  export DATABASE_URL='postgresql://postgres:postgres@localhost:5432/postgres?sslmode=disable'
  export DIRECT_URL='postgresql://postgres:postgres@localhost:5432/postgres?sslmode=disable'

  npx prisma validate --schema prisma/schema.prisma
)

echo ""
echo "✅ All CI checks passed locally."