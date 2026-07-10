# Change: Subcomando ingest — orquestador del pipeline scrape → classify → embed

## Why

El pipeline de ingesta completo hoy requiere tres invocaciones manuales encadenadas (`scrape`, `classify`, `embed`). Para automatizarlo con cron (ver `add-ingest-scheduler`) se necesita un orquestador cuya política de fallos viva en código de aplicación testeable — retry con backoff, aborto en cascada, lock anti-solapamiento, resumen estructurado — en lugar de lógica frágil embebida en un crontab (`&&` no reintenta, no loguea resumen, no previene corridas simultáneas).

El orquestador además crea el *seam* para futuros triggers alternativos (tool MCP "actualizar corpus", endpoint HTTP con auth) sin retrabajo: cualquier consumidor invoca la misma función.

## What Changes

- Nuevo módulo `femiscraper/ingest.py`:
  - `IngestStats` (dataclass): counts por stage (scrapeadas/clasificadas/embebidas), duración por stage y total, stage fallido si lo hubo.
  - `IngestPipeline`: ejecuta los 3 stages en secuencia. Cada stage se reintenta hasta `retries` veces con backoff exponencial (`sleep` inyectable para tests). Si un stage agota reintentos, los siguientes NO corren y el pipeline reporta fallo.
  - Advisory lock de Postgres (`pg_try_advisory_lock` session-level, key constante del proyecto): si otra ingesta está corriendo, la nueva loguea y termina exitosamente sin hacer nada. El lock se libera al cerrar la conexión — garantía automática ante crash del proceso.
- Extracción de la lógica batch de `cmd_classify` a una función reutilizable `classify_pending(session, model_path, batch_size) -> dict[str, int]` (el subcomando `classify` y el stage de ingest comparten implementación).
- Nuevo subcomando CLI `ingest` con flags `--retries` (default 1), `--backoff-base` (default 30s), `--model` (embedder, mismo default que `embed`), `--batch-size` (classify, default actual), `--classifier-model` (default `models/classifier.joblib`).
- Exit codes: `0` = pipeline completo OK o lock ocupado (skip limpio); `1` = un stage agotó reintentos.
- Resumen final en stdout: una línea por stage con counts y duración, más línea de total. Formato estable para grep en logs.

## Capabilities

### New Capabilities

- `ingest`: orquestación secuencial del pipeline con política de fallos, lock anti-solapamiento y resumen estructurado.

### Modified Capabilities

- `cli`: agrega subcomando `ingest`.

## Impact

- **Nuevo**: `femiscraper/ingest.py` (~150 líneas), `tests/test_ingest.py` (~250 líneas, stages fake), test de integración del lock con Postgres real (marker `integration`)
- **Modificado**: `femiscraper/main.py` (subcomando + refactor de `cmd_classify` para usar `classify_pending`)
- **Sin migraciones Alembic** — advisory locks no requieren schema
- **Dependencias**: ninguna nueva
- **Relación con otros changes**: NO depende de `split-docker-images` (corre en la imagen actual, que equivale a `serve`). `add-ingest-scheduler` depende de este change.
- **Nota**: el stage embed necesita el extra `ml` → cuando exista el split de imágenes, `ingest` corre en la imagen `serve`.
