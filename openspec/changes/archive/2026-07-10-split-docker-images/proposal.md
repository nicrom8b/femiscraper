# Change: Separar empaquetado en imágenes batch y serve

## Why

Hoy una sola imagen Docker empaqueta todo: scrapers + classifier + dependencias ML (`sentence-transformers` arrastra PyTorch, ~2-3 GB). Los procesos batch (`scrape`, `classify`) nunca generan ni consumen embeddings pero pagan el peso completo en build, pull y arranque. Con el scraping programado en el horizonte (`ingest` 2×/día vía cron — ver changes `add-ingest-command` y `add-ingest-scheduler`), cada corrida levantaría una imagen ~10× más pesada de lo necesario.

Además, el informe del TF necesita una decisión de empaquetado justificada: se evaluó separar RAG y MCP como microservicios y se decidió **monolito modular con deployables separados** (un codebase, dos imágenes). Este change materializa esa decisión y la documenta en un ADR.

## What Changes

- `pyproject.toml`: `sentence-transformers` sale de las dependencias core y pasa a un extra opcional `ml`. El resto queda en core (`scikit-learn` lo usa `classify`, que es batch; `mcp`/`uvicorn` son livianos).
- `Dockerfile` multi-stage con dos targets:
  - `batch`: `uv sync --frozen --no-dev` (sin extras) — corre `scrape`, `classify`, `sample`, `stats`.
  - `serve`: `uv sync --frozen --no-dev --extra ml` — corre `embed`, `search`, `mcp-serve` (y futuro `ingest`).
- `docker-compose.yml`: servicio `app` builds target `batch`; servicio `femiscraper-mcp` builds target `serve`.
- CLI: si se invoca `embed`, `search` o `mcp-serve` en un entorno sin el extra `ml`, el proceso falla con un mensaje accionable (`instalá con: uv sync --extra ml`) en vez de un `ImportError` críptico.
- Documentación: ADR `docs/adr/0001-monolito-modular.md` (contexto, decisión, criterios medibles de extracción futura) + actualización de `ARCHITECTURE.md`.

## Capabilities

### New Capabilities

- `deployment`: contrato de empaquetado — qué subcomandos garantiza cada imagen, qué dependencias incluye cada target, y qué target usa cada servicio de compose.

### Modified Capabilities

- `cli`: los subcomandos que requieren ML fallan con mensaje accionable cuando el extra `ml` no está instalado.

## Impact

- **Modificado**: `pyproject.toml`, `uv.lock`, `Dockerfile`, `docker-compose.yml`, `femiscraper/main.py` (guard de import), `ARCHITECTURE.md`, `README.md`
- **Nuevo**: `docs/adr/0001-monolito-modular.md`
- **Sin migraciones Alembic** — no hay cambios de schema
- **Sin cambios de comportamiento** para quien usa la imagen serve (equivale a la imagen actual)
- **Riesgo principal**: un import module-level accidental de `sentence_transformers` en el camino batch rompería la imagen liviana en runtime. Mitigación: `main.py` ya hace lazy import (`_make_local_embedder`, línea ~51); se agrega verificación de build (task 5.3) que ejecuta `scrape --help` y `classify --dry-run` dentro de la imagen batch.
- **No bloquea ni es bloqueado** por `add-ingest-command`; `add-ingest-scheduler` depende de este change.
