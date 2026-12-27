#!/bin/sh
set -eu

attempts=0
until python -m maximum_delta.cli migrate >/tmp/migrate.log 2>&1; do
    attempts=$((attempts + 1))
    if [ "$attempts" -ge 30 ]; then
        echo "Database migration failed after $attempts attempts" >&2
        cat /tmp/migrate.log >&2
        exit 1
    fi
    echo "Waiting for database ($attempts/30)..."
    sleep 2
done
cat /tmp/migrate.log

exec uvicorn apps.api.main:app \
    --host 0.0.0.0 \
    --port "${API_PORT:-8000}"
