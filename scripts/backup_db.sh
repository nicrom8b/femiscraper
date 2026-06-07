#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/femiscraper_${TIMESTAMP}.sql"

mkdir -p "$BACKUP_DIR"

docker compose exec -T postgres pg_dump \
    -U femiscraper \
    -d femiscraper \
    --format=custom \
    --compress=9 \
    --file=/tmp/femiscraper_backup.dump

docker compose cp postgres:/tmp/femiscraper_backup.dump "$BACKUP_FILE"
docker compose exec -T postgres rm /tmp/femiscraper_backup.dump

echo "Backup creado: $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"
