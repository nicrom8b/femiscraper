#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Uso: $0 <archivo_backup.dump>}"

if [ ! -f "$BACKUP_FILE" ]; then
    echo "ERROR: archivo no encontrado: $BACKUP_FILE"
    exit 1
fi

# Verificar que postgres esté corriendo
if ! docker compose ps postgres | grep -q "running\|Up"; then
    echo "Error: el contenedor postgres no está corriendo. Ejecutá: docker compose up -d postgres"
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
    /tmp/femiscraper_restore.dump || {
        echo "ERROR: la restauración falló"
        docker compose exec -T postgres rm -f /tmp/femiscraper_restore.dump
        exit 1
    }

docker compose exec -T postgres rm /tmp/femiscraper_restore.dump

echo "✅ Restauración completada desde: $BACKUP_FILE"
