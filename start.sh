#!/bin/sh
# One-command on-demand launcher for Maximum Delta v2 (Zero Docker required!)
set -eu
cd "$(dirname "$0")"

mkdir -p data

pick_port() {
  .venv/bin/python - "$1" <<'PY'
import socket, sys
preferred = int(sys.argv[1])
for p in [preferred] + list(range(preferred + 10, preferred + 40)):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", p)) != 0:
            print(p)
            sys.exit(0)
print(preferred)
PY
}

# Use dedicated self-contained local SQLite WAL file by default so Docker is never required
if [ "${USE_POSTGRES:-0}" != "1" ]; then
  export DATABASE_URL="sqlite:///$(pwd)/data/advisor.db"
fi

API_PORT="${API_PORT:-$(pick_port 8000)}"
WEB_PORT="${WEB_PORT:-$(pick_port 3000)}"
export API_ORIGIN="http://127.0.0.1:${API_PORT}"
export WEB_ORIGIN="http://127.0.0.1:${WEB_PORT}"

echo "Starting Maximum Delta v2 Personal AI Investment Advisor..."
echo "  • Local DB: ${DATABASE_URL}"
echo "  • API:      ${API_ORIGIN}"
echo "  • Web App:  ${WEB_ORIGIN}"

.venv/bin/uvicorn apps.api.main:app --host 127.0.0.1 --port "${API_PORT}" &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

cd apps/web
exec ./node_modules/.bin/next dev --webpack --hostname 127.0.0.1 --port "${WEB_PORT}"
