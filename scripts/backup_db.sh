#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/femiscraper_${TIMESTAMP}.dump"

mkdir -p "$BACKUP_DIR"

# Verificar que postgres esté corriendo
if ! docker compose ps postgres | grep -q "running\|Up"; then
    echo "Error: el contenedor postgres no está corriendo. Ejecutá: docker compose up -d postgres"
    exit 1
fi

docker compose exec -T postgres pg_dump \
    -U femiscraper \
    -d femiscraper \
    --format=custom \
    --compress=9 \
    --file=/tmp/femiscraper_backup.dump

docker compose cp postgres:/tmp/femiscraper_backup.dump "$BACKUP_FILE"
docker compose exec -T postgres rm /tmp/femiscraper_backup.dump

# Verificar que el backup se creó
if [[ ! -f "$BACKUP_FILE" ]]; then
    echo "Error: el archivo de backup no se creó"
    exit 1
fi

echo "Backup creado: $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"
