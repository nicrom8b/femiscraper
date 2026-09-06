# femiscraper

Sistema de scraping y almacenamiento de noticias sobre femicidios en medios digitales de Jujuy.

**Trabajo Final** — Lic. en Ingeniería Informática, UNJu
Alumno: Jorge Justino Riera (LU 5575) · Director: Dr. José Federico Medrano · Co-directora: Dra. Carina Elizabeth Gomez
Período: abril–julio 2026

---

## ¿Qué hace este proyecto?

Extrae, normaliza y almacena noticias policiales de 10 medios digitales de Jujuy para construir un corpus de contra-datos sobre femicidios. El corpus alimenta un sistema RAG con interfaz MCP para consulta e investigación.

Basado en la metodología de la tesis doctoral Gómez (2023).

```mermaid
flowchart LR
    MED[10 medios<br/>policiales de Jujuy] --> SCR["scrape (F2)"]
    SCR --> CLF["classify · capa 1<br/>ML binario<br/>relevante / irrelevante"]
    CLF -->|relevante| EMB["embed (F4)<br/>e5-base → pgvector"]
    EMB --> RAG[Índice RAG]
    RAG --> MCP["MCP tools<br/>:8001/mcp"]
    MCP --> AG[Agentes<br/>· chatbot-sv<br/>· OpenCode · Claude]
    CLF -->|"irrelevante — descartada"| X(("✕"))
    RAG -.-> EX["extraer · capa 2 (LLM)<br/>tipo_caso + campos UFEM<br/>paralela, no compuerta"]
```

## Quick Start

```bash
# 1. Configurar entorno (primera vez)
cp .env.example .env   # incluye POSTGRES_PASSWORD y DB_URL — no hardcodear credenciales en docker-compose.yml

# 2. Levantar Postgres
docker compose up -d postgres

# 3. Instalar dependencias
uv sync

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
uv run python -m femiscraper.main mcp-serve --host 127.0.0.1 --port 8001

# 10. Ingesta orquestada: scrape -> classify -> embed -> extraer en una sola invocación (ideal para cron)
uv run python -m femiscraper.main ingest --retries 1

# 11. Capa 2 (enriquecimiento): tipo_caso + campos UFEM vía LLM (requiere extra [llm] + OPENCODE_GO_API_KEY)
uv run python -m femiscraper.main extraer --dry-run         # contar cola de relevantes sin tipo_caso
uv run python -m femiscraper.main extraer --limit 200       # corrida parcial
```

## Docker: imágenes batch y serve

El `Dockerfile` es multi-stage con dos targets — ver [ARCHITECTURE.md § Deployment](ARCHITECTURE.md#deployment) y el [ADR 0001](docs/adr/0001-monolito-modular.md) para la justificación.

> **Credenciales y puertos:** `docker-compose.yml` lee `POSTGRES_PASSWORD` y
> `DB_URL` desde `.env` (no hardcodea credenciales). Los servicios `postgres` y
> `femiscraper-mcp` se publican solo en `127.0.0.1` — no quedan expuestos a la red.

```bash
# Build manual de cada imagen
docker build --target batch -t femiscraper:batch .   # scrape, classify, sample, stats
docker build --target serve -t femiscraper:serve .   # embed, search, mcp-serve, ingest (extras ml + llm)

# Con docker compose (usa los targets declarados en docker-compose.yml)
docker compose build

# Correr un scraper puntual con la imagen batch
docker compose run --rm app python -m femiscraper.main scrape --fuente eltribuno

# Levantar el servidor MCP con la imagen serve
docker compose up -d femiscraper-mcp
curl -f http://localhost:8001/health
```

Para instalar el extra `ml` (`sentence-transformers`) en desarrollo local: `uv sync --extra ml`. Sin el extra, `embed`/`search`/`mcp-serve` fallan con un mensaje accionable en vez de un `ImportError` crudo.

La **capa 2** (`tipo_caso` + campos UFEM) usa un LLM (`DeepSeek V4 Flash` vía OpenCode Go) y requiere el extra `[llm]` + `OPENCODE_GO_API_KEY` en `.env`: `uv sync --extra llm`. No bloquea el RAG: es enriquecimiento sobre las noticias `relevante`. Ver [ARCHITECTURE.md § Capa 2](ARCHITECTURE.md#capa-2--tipo_caso--campos-ufem-vía-llm-2026-08-30).

## Operación: ingesta programada (scheduler)

La ingesta (`scrape → classify → embed → extraer`) puede correr sola dos veces por día (06:00 y 13:00 hora de Jujuy) vía un `scheduler` declarado en `docker-compose.yml` — no requiere crontab del host. La etapa `extraer` (capa 2 LLM) degrada graceful si falta `OPENCODE_GO_API_KEY`.

**Importante:** correr estos comandos siempre parados en la raíz del proyecto. El `scheduler` monta el proyecto en el mismo path absoluto que expande `${PWD}` al momento de levantarlo — si se invoca desde otro directorio (`--project-directory`, un `.service` de systemd sin `WorkingDirectory`, etc.), el mount queda desalineado con el path que `scripts/crontab` usa para el `cd`.

```bash
# Activar el scheduler (no se levanta con `docker compose up -d` por default)
docker compose --profile cron up -d scheduler

# Ver logs — incluye la salida de cada corrida programada (resumen `TOTAL:` de ingest)
docker compose logs -f scheduler

# Correr una ingesta manual fuera de horario (mismo código que ejecuta el cron)
docker compose run --rm ingest-job

# Ajustar los horarios: editar scripts/crontab y reiniciar el scheduler
docker compose --profile cron restart scheduler
```

> [!] Despues de tocar el CLI, las migraciones o las dependencias hay que **rebuildear las
> imagenes** (`docker compose build ingest-job femiscraper-mcp`). Correr el comando a mano en
> el host no actualiza el camino automatizado: la ingesta programada corrio sin la capa 2
> porque la imagen era anterior. Ver [postmortem](docs/postmortem-scheduler-crond.md).

Al deployar en un servidor nuevo, editar el path absoluto inlineado en `scripts/crontab` para que coincida con el path del proyecto en ese host (ver comentario en el archivo). Detalles de diseño y trade-offs en [ADR 0001](docs/adr/0001-monolito-modular.md) y [ARCHITECTURE.md § Ingesta programada](ARCHITECTURE.md#ingesta-programada-scheduler--ingest-job).

## MCP en Claude Code

Este repo incluye `.mcp.json` apuntando al servidor MCP local (`http://localhost:8001/mcp`). Con `docker compose up -d femiscraper-mcp` levantado, Claude Code detecta el servidor `femiscraper` automáticamente (puede requerir reiniciar la sesión) y expone las tools `buscar_noticias`, `consultar_caso`, `estadisticas`, `listar_por_filtros` y `buscar_texto`. `consultar_caso` devuelve además los campos UFEM poblados por la capa 2 (`tipo_caso`, `victimas`, `agresores`, `vinculo`, `modalidad`, …) cuando la noticia fue sub-clasificada.

## Estado actual

- **F2 (scraping):** 10/10 medios implementados, `ScraperRunner` con ejecución paralela
- **F3 (dataset):** `DatasetSampler` con muestreo adaptativo (n=48) y export CSV para etiquetado
- **F4 (embeddings):** completo — pgvector + índice HNSW + `EmbeddingPipeline` + subcomando `embed`
- **F5/F6 (RAG + MCP):** retrieval semántico y servidor MCP HTTP Streamable
- **Capa 2 (`tipo_caso` + UFEM):** vía LLM (`DeepSeek V4 Flash`/OpenCode Go) — subcomando `extraer`; F1 macro 0.908 contra las 73 etiquetas doradas ([detalle](ARCHITECTURE.md#capa-2--tipo_caso--campos-ufem-vía-llm-2026-08-30))
- **Ingesta orquestada:** subcomando `ingest` — `IngestPipeline` con retry/backoff, lock anti-solapamiento y resumen para cron
- **Scheduler:** servicios `ingest-job`/`scheduler` en docker-compose — ingesta automática 2×/día (06:00 y 13:00 hora de Jujuy) sin crontab del host

Changes completados en `openspec/changes/archive/`.

## Arquitectura y decisiones técnicas

Ver [ARCHITECTURE.md](ARCHITECTURE.md).

## Guía de desarrollo

Ver [AGENTS.md](AGENTS.md) y [CLAUDE.md](CLAUDE.md) — convenciones, comandos y workflow OpenSpec.

## No eliminar

| Archivo/Directorio | Por qué |
|---|---|
| `openspec/` | Specs y historial de changes del proyecto |
| `alembic/versions/` | Historial de migraciones de schema |
| `tests/fixtures/html/` | Snapshots HTML para tests unitarios |
| `CLAUDE.md` / `AGENTS.md` | Instrucciones para agentes (Claude Code / OpenSpec) |
