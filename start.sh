#!/bin/sh
# One-command on-demand launcher for Maximum Delta v2 (Zero Docker required!)
set -eu
cd "$(dirname "$0")"

mkdir -p data

echo "Starting Maximum Delta v2 Personal AI Investment Advisor..."
echo "  • Local DB: ./data/advisor.db (Zero Docker required)"
echo "  • API:      http://127.0.0.1:8000"
echo "  • Web App:  http://127.0.0.1:3000"

.venv/bin/uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

cd apps/web
npm run dev
