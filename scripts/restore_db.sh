#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Uso: $0 <archivo_backup.dump>}"

if [ ! -f "$BACKUP_FILE" ]; then
    echo "ERROR: archivo no encontrado: $BACKUP_FILE"
    exit 1
fi

docker compose cp "$BACKUP_FILE" postgres:/tmp/femiscraper_restore.dump

docker compose exec -T postgres pg_restore \
    -U femiscraper \
    -d femiscraper \
    --clean \
    --if-exists \
    --no-owner \
    --no-privileges \
    /tmp/femiscraper_restore.dump

docker compose exec -T postgres rm /tmp/femiscraper_restore.dump

echo "Restauración completada desde: $BACKUP_FILE"
