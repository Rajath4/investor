#!/usr/bin/env bash
set -euo pipefail

# Zero-cost local PostgreSQL backup keeping the latest 14 compressed archives.
BACKUP_DIR="${BACKUP_DIR:-./data/backups}"
DB_CONTAINER="${DB_CONTAINER:-database}"
PGUSER="${POSTGRES_USER:-delta}"
PGDB="${POSTGRES_DB:-maximum_delta}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET="${BACKUP_DIR}/maximum_delta_${STAMP}.dump.gz"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

if command -v docker >/dev/null 2>&1 && docker compose ps -q "${DB_CONTAINER}" >/dev/null 2>&1; then
  docker compose exec -T "${DB_CONTAINER}" pg_dump -U "${PGUSER}" -d "${PGDB}" -Fc | gzip -9 > "${TARGET}"
else
  : "${DATABASE_URL:?Set DATABASE_URL when not using Docker Compose}"
  pg_dump "${DATABASE_URL/postgresql+psycopg:/postgresql:}" -Fc | gzip -9 > "${TARGET}"
fi

chmod 600 "${TARGET}"
# Retain the 14 newest snapshots.
ls -1t "${BACKUP_DIR}"/maximum_delta_*.dump.gz 2>/dev/null | tail -n +15 | xargs -r rm -f
echo "Backup written: ${TARGET}"
