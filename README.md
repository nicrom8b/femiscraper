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

# 5. Validar fuentes (opcional)
uv run python scripts/validate_sources.py
```

## Arquitectura y decisiones técnicas

Ver [ARCHITECTURE.md](ARCHITECTURE.md)

## Guía de desarrollo

Ver [PROJECT.md](PROJECT.md)

## Implementación progresiva

El proyecto sigue 13 changes definidos en [openspec/GUIA-IMPLEMENTACION.md](openspec/GUIA-IMPLEMENTACION.md).

Changes archivados:
- `validate-sources` — validación de 10 fuentes con snapshots HTML
- `add-core-infrastructure` — Noticia model, migrations, repository, config
- `add-eltribuno-scraper` — ElTribunoScraper completo con tests

Changes pendientes: 9 scrapers restantes + pipeline de clasificación + embeddings + interfaz MCP.

## No eliminar

| Archivo/Directorio | Por qué |
|---|---|
| `openspec/` | Specs y historial de changes del proyecto |
| `alembic/versions/` | Historial de migraciones de schema |
| `tests/fixtures/html/` | Snapshots HTML para tests unitarios |
| `CLAUDE.md` | Instrucciones para Claude Code |
