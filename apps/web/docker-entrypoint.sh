#!/bin/sh
set -e

echo "🚀 Starting Lua Web Application..."

echo "🎬 Starting React Router server..."
exec npx react-router-serve ./build/server/index.js
