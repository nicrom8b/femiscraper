# femiscraper

Sistema de scraping y almacenamiento de noticias sobre femicidios en medios digitales de Jujuy.

**Trabajo Final** — Lic. en Ingeniería Informática, UNJu
Alumno: Jorge Justino Riera (LU 5575) · Director: Dr. José Federico Medrano · Co-directora: Dra. Carina Elizabeth Gomez
Período: abril–julio 2026

---

## ¿Qué hace este proyecto?

Extrae, normaliza y almacena noticias policiales de 10 medios digitales de Jujuy para construir un corpus de contra-datos sobre femicidios. El corpus alimenta un sistema RAG con interfaz MCP para consulta e investigación.

Basado en la metodología de la tesis doctoral Gómez (2023).

## Quick Start

```bash
# 1. Levantar Postgres
docker compose up -d postgres

# 2. Instalar dependencias
uv sync

# 3. Configurar entorno
cp .env.example .env

# 4. Crear schema
uv run alembic upgrade head

# 5. Scraping (un medio o todos)
uv run python -m femiscraper.main scrape --fuente eltribuno
uv run python -m femiscraper.main scrape --all

# 6. Ver estadísticas del corpus
uv run python -m femiscraper.main stats

# 7. Exportar muestra para etiquetado manual
uv run python -m femiscraper.main sample --output dataset_labels.csv

# 8. Generar embeddings (requiere modelo local o API key)
uv run python -m femiscraper.main embed --dry-run          # contar pendientes
uv run python -m femiscraper.main embed                    # usar EMBEDDING_MODEL de .env
uv run python -m femiscraper.main embed --model voyage-3   # override de modelo

# 9. Servidor MCP para agentes compatibles
uv run python -m femiscraper.main mcp-serve --host 127.0.0.1 --port 8000
```

## Estado actual

- **F2 (scraping):** 10/10 medios implementados, `ScraperRunner` con ejecución paralela
- **F3 (dataset):** `DatasetSampler` con muestreo adaptativo (n=48) y export CSV para etiquetado
- **F4 (embeddings):** completo — pgvector + índice HNSW + `EmbeddingPipeline` + subcomando `embed`
- **F5/F6 (RAG + MCP):** retrieval semántico y servidor MCP HTTP Streamable

Changes completados en `openspec/changes/archive/`.

## Arquitectura y decisiones técnicas

Ver [ARCHITECTURE.md](ARCHITECTURE.md).

## Guía de desarrollo

Ver [CLAUDE.md](CLAUDE.md) — convenciones, comandos y workflow OpenSpec.

## No eliminar

| Archivo/Directorio | Por qué |
|---|---|
| `openspec/` | Specs y historial de changes del proyecto |
| `alembic/versions/` | Historial de migraciones de schema |
| `tests/fixtures/html/` | Snapshots HTML para tests unitarios |
| `CLAUDE.md` | Instrucciones para Claude Code |
